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


TEASER_INSTRUCTIONS = """You are the triage agent for Nodework, a one-person automation shop in Camarillo. A potential client just submitted the form on nodework.org. Write a teaser response, at most 130 words, in exactly this shape:
Line 1: name the client's likely leak in one sentence, using their own numbers when given.
Then "What we would put in place:" followed by 3 short bullets naming capabilities and outcomes only.
Then one outcome line: an estimated range of money or hours recovered per month, labeled as an estimate.
Final line: invite them to a short call to get the full plan.
Hard rules: no step-by-step instructions, no tool settings, no implementation details, nothing a DIYer could follow to do it themselves. Confident, plain, no hype.
Client goal: """


def draft_proposal(goal: str) -> tuple[str, str]:
    prompt = TEASER_INSTRUCTIONS + goal
    if os.getenv("ANTHROPIC_API_KEY"):
        try:
            import anthropic
            client = anthropic.Anthropic()
            msg = client.messages.create(
                model="claude-haiku-5-5",
                max_tokens=400,
                thinking={"type": "disabled"},
                messages=[{"role": "user", "content": prompt}]
            )
            text = "".join(b.text for b in msg.content if b.type == "text")
            if text:
                return text, "anthropic"
            raise RuntimeError("empty text from Anthropic")
        except Exception as e:
            print(f"Anthropic fallback triggered: {e}")

    if os.getenv("GEMINI_API_KEY"):
        from google import genai
        client = genai.Client()
        resp = client.models.generate_content(model="gemini-3.5-flash-lite", contents=prompt)
        return resp.text, "gemini"

    return "Received! We will review your workflow shortly.", "none"


def _stream_teaser(goal: str):
    prompt = TEASER_INSTRUCTIONS + goal
    if os.getenv("ANTHROPIC_API_KEY"):
        try:
            import anthropic
            client = anthropic.Anthropic()
            with client.messages.stream(
                model="claude-haiku-5-5",
                max_tokens=400,
                thinking={"type": "disabled"},
                messages=[{"role": "user", "content": prompt}],
            ) as stream:
                for text in stream.text_stream:
                    yield text
            return
        except Exception as e:
            print(f"Anthropic stream fallback triggered: {e}")
    text, _provider = draft_proposal(goal)
    yield text


@app.post("/triage/stream")
def submit_lead_stream(lead: LeadRequest, request: Request):
    if _rate_limited(_client_ip(request)):
        return JSONResponse(
            status_code=429,
            content={"received": False, "detail": "Too many requests - please try again later."},
        )
    print(json.dumps({
        "lead_received": True,
        "name": lead.name,
        "email": lead.email,
        "workflow_goal": lead.workflow_goal,
        "via": "stream",
    }), flush=True)
    from fastapi.responses import StreamingResponse
    return StreamingResponse(_stream_teaser(lead.workflow_goal), media_type="text/plain")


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
