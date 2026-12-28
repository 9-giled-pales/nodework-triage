import os, json, redis, psycopg
from fastapi import FastAPI
from pydantic import BaseModel

app = FastAPI(title="Nodework Workflow Triage API")
r = redis.from_url(os.getenv("REDIS_URL", "redis://redis:6379/0"))

class LeadRequest(BaseModel):
    name: str
    email: str
    workflow_goal: str

@app.get("/health")
def health():
    return {"status": "ok", "service": "nodework-triage"}

@app.post("/triage")
def submit_lead(lead: LeadRequest):
    r.lpush("triage_queue", json.dumps(lead.model_dump()))
    return {"queued": True, "lead": lead.name}

@app.get("/leads")
def list_leads():
    with psycopg.connect(os.getenv("DATABASE_URL")) as conn:
        rows = conn.execute("SELECT id, name, workflow_goal, provider, proposal, created_at FROM leads ORDER BY id DESC LIMIT 20").fetchall()
    return [{"id": r[0], "name": r[1], "goal": r[2], "provider": r[3], "proposal": r[4], "created_at": str(r[5])} for r in rows]
