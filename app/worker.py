import os, json, time, redis, psycopg

r = redis.from_url(os.getenv("REDIS_URL", "redis://redis:6379/0"))
db_url = os.getenv("DATABASE_URL")

def init_db():
    for _ in range(15):
        try:
            psycopg.connect(db_url).close()
            break
        except Exception:
            time.sleep(1)
    with psycopg.connect(db_url, autocommit=True) as conn:
        conn.execute("""
            CREATE TABLE IF NOT EXISTS leads (
                id SERIAL PRIMARY KEY,
                name TEXT,
                email TEXT,
                workflow_goal TEXT,
                proposal TEXT,
                provider TEXT,
                created_at TIMESTAMP DEFAULT NOW()
            )
        """)
        conn.execute("ALTER TABLE leads ADD COLUMN IF NOT EXISTS proposal TEXT")
        conn.execute("ALTER TABLE leads ADD COLUMN IF NOT EXISTS provider TEXT")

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
            print(f"Anthropic skipped ({e}), falling back to Gemini...")

    if os.getenv("GEMINI_API_KEY"):
        from google import genai
        client = genai.Client()
        resp = client.models.generate_content(model="gemini-3.5-flash-lite", contents=prompt)
        return resp.text, "gemini"

    return "No API key configured (queued raw lead).", "none"

init_db()
print("Nodework AI worker listening on triage_queue...")
while True:
    item = r.rpop("triage_queue")
    if item:
        data = json.loads(item)
        proposal, provider = draft_proposal(data["workflow_goal"])
        with psycopg.connect(db_url, autocommit=True) as conn:
            conn.execute(
                "INSERT INTO leads (name, email, workflow_goal, proposal, provider) VALUES (%s, %s, %s, %s, %s)",
                (data["name"], data["email"], data["workflow_goal"], proposal, provider)
            )
        print(f"[{provider.upper()}] Processed {data['name']}:\n{proposal}\n{'-'*40}")
    time.sleep(1)
