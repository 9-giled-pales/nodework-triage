import os
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel

app = FastAPI(title="Nodework Workflow Triage API")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["https://nodework.org", "https://nodework.org", "http://localhost:8000"],
    allow_methods=["GET", "POST", "OPTIONS"],
    allow_headers=["*"],
)

class LeadRequest(BaseModel):
    name: str
    email: str
    workflow_goal: str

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
        resp = client.models.generate_content(model="gemini-2.5-flash", contents=prompt)
        return resp.text, "gemini"

    return "Received! We will review your workflow shortly.", "none"

@app.get("/health")
def health():
    return {"status": "ok", "service": "nodework-triage"}

@app.post("/triage")
def submit_lead(lead: LeadRequest):
    proposal, provider = draft_proposal(lead.workflow_goal)
    print(f"[NEW LEAD] {lead.name} ({lead.email}) | Goal: {lead.workflow_goal} | Provider: {provider}")
    return {
        "received": True,
        "lead": lead.name,
        "provider": provider,
        "proposal": proposal
    }
