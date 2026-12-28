import json
import os
import threading
import time
from collections import defaultdict, deque

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from pydantic import BaseModel, EmailStr, Field

app = FastAPI(title="Nodework Workflow Triage API")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["https://nodework.org", "http://localhost:8000"],
    allow_methods=["GET", "POST", "OPTIONS"],
    allow_headers=["*"],
)

# --- Basic abuse controls -------------------------------------------------
# This endpoint is public and every accepted request can spend paid LLM
# credit, so bound both per-visitor and total volume. In-memory only: on
# Cloud Run each instance keeps its own counters, which makes the limits
# approximate across instances but still caps runaway abuse per instance.
PER_IP_LIMIT = 5            # requests
PER_IP_WINDOW = 600         # seconds (10 minutes)
GLOBAL_LIMIT = 100          # requests
GLOBAL_WINDOW = 3600        # seconds (1 hour)

_lock = threading.Lock()
_per_ip: dict[str, deque] = defaultdict(deque)
_global: deque = deque()


def _rate_limited(ip: str) -> bool:
    now = time.time()
    with _lock:
        while _global and _global[0] < now - GLOBAL_WINDOW:
            _global.popleft()
        if len(_global) >= GLOBAL_LIMIT:
            return True
        hits = _per_ip[ip]
        while hits and hits[0] < now - PER_IP_WINDOW:
            hits.popleft()
        if len(hits) >= PER_IP_LIMIT:
            return True
        hits.append(now)
        _global.append(now)
        return False


def _client_ip(request: Request) -> str:
    fwd = request.headers.get("x-forwarded-for", "")
    if fwd:
        return fwd.split(",")[0].strip()
    return request.client.host if request.client else "unknown"


class LeadRequest(BaseModel):
    name: str = Field(min_length=1, max_length=100)
    email: EmailStr
    workflow_goal: str = Field(min_length=10, max_length=1500)


def draft_proposal(goal: str) -> tuple[str, str]:
    prompt = f"You are an automation architect at Nodework (nodework.org). Write a concise 3-bullet automation blueprint and estimated weekly hours saved for this client goal: {goal}"
    if os.getenv("ANTHROPIC_API_KEY"):
        try:
            import anthropic
            client = anthropic.Anthropic()
            msg = client.messages.create(
                model="claude-sonnet-4-6",
                max_tokens=300,
                messages=[{"role": "user", "content": prompt}]
            )
            return msg.content[0].text, "anthropic"
        except Exception as e:
            print(f"Anthropic fallback triggered: {e}")

    if os.getenv("GEMINI_API_KEY"):
        from google import genai
        client = genai.Client()
        resp = client.models.generate_content(model="gemini-3.5-flash-lite", contents=prompt)
        return resp.text, "gemini"

    return "Received! We will review your workflow shortly.", "none"


@app.get("/health")
def health():
    return {"status": "ok", "service": "nodework-triage"}


@app.post("/triage")
def submit_lead(lead: LeadRequest, request: Request):
    if _rate_limited(_client_ip(request)):
        return JSONResponse(
            status_code=429,
            content={"received": False, "detail": "Too many requests - please try again later."},
        )
    proposal, provider = draft_proposal(lead.workflow_goal)
    # NOTE: leads are not persisted or emailed yet - this structured log
    # line in Cloud Run logs is currently the only record of a lead.
    print(json.dumps({
        "event": "new_lead",
        "name": lead.name,
        "email": lead.email,
        "workflow_goal": lead.workflow_goal,
        "provider": provider,
    }), flush=True)
    return {
        "received": True,
        "lead": lead.name,
        "provider": provider,
        "proposal": proposal
    }
