# Nodework AI Workflow Triage Engine

An event-driven, containerized lead intake and automation proposal engine built for **[Nodework](https://nodework.org)**. Incoming client workflow goals are queued asynchronously via Redis, enriched with custom automation blueprints and ROI estimates using multi-provider LLM failover (Claude Sonnet 4.6 -> Gemini 2.5 Flash), and persisted in PostgreSQL.

## Architecture

- **API Gateway (`FastAPI`):** Exposes `/health`, `/triage`, and `/leads` endpoints bound exclusively to a private Tailscale mesh interface (`100.x.x.x`).
- **Message Broker (`Redis 7`):** Decouples HTTP ingestion from LLM inference latency so traffic spikes never drop incoming webhooks.
- **Async Worker (`Python 3.12`):** Consumes queued jobs, executes primary inference via Anthropic (`claude-sonnet-4-6`) with automatic failover to Google Gemini (`gemini-2.5-flash`), and writes structured proposals to PostgreSQL.
- **Persistence (`PostgreSQL 16`):** Stores lead metadata, generated blueprints, and provider telemetry on persistent Docker volumes.
- **Infrastructure & CI/CD:** Provisioned on GCP via **Ansible** and validated on every push via **GitHub Actions**.

## Quick Start

```bash
cp .env.example .env
# Add your ANTHROPIC_API_KEY and/or GEMINI_API_KEY to .env
docker-compose up -d --build
```
