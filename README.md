# Nodework AI Workflow Triage Engine

Lead intake and automation proposal engine for **[Nodework](https://nodework.org)**. A visitor's workflow goal is turned into a concise automation blueprint with an estimated weekly-hours-saved figure, using multi-provider LLM failover (Claude Sonnet 4.6 -> Gemini 2.5 Flash).

## What is actually deployed (Cloud Run)

- **Service:** `nodework-triage` on Google Cloud Run (project `project-website-518604`, us-west1), built from `app/` (`main.py` + `Dockerfile`).
- **Endpoints:** `GET /health`, `POST /triage` (`{"name", "email", "workflow_goal"}`). There is no `/leads` endpoint.
- **Behavior:** synchronous — the API calls the LLM inline and returns the blueprint in the response. It does **not** queue via Redis and does **not** write to PostgreSQL.
- **Lead record:** leads are currently only emitted as a structured JSON log line (`event: new_lead`) in Cloud Run logs. They are not persisted or emailed yet.
- **Abuse controls:** per-IP limit (5 requests / 10 min) and a global cap (100 requests / hour), enforced in memory per instance; input is validated (real email format, `workflow_goal` 10–1500 chars, `name` ≤ 100 chars).

## Reference architecture (docker-compose, not the live deployment)

`docker-compose.yml` + `app/worker.py` describe the fuller local design: Redis queue, async worker, PostgreSQL persistence. It is **not wired up yet** — `main.py` never enqueues jobs, so the worker has nothing to consume. Secrets come from a local `.env` (see `.env.example`); no credentials are committed.

## Quick Start (local reference stack)

```bash
cp .env.example .env
# Add your ANTHROPIC_API_KEY and/or GEMINI_API_KEY, and a POSTGRES_PASSWORD, to .env
docker compose up -d --build
```
