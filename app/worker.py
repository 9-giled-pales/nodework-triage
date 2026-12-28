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
    prompt = (
        "You are the triage agent for Nodework, a one-person automation shop in Camarillo. "
        "Write a teaser response, at most 130 words: one line naming the client's likely leak "
        "in their own numbers; then 'What we would put in place:' with 3 short bullets naming "
        "capabilities and outcomes only; then one estimated outcome line (a monthly range, "
        "labeled an estimate); final line invites a short call for the full plan. No step-by-step "
        "instructions, no tool settings, no implementation details. Client goal: " + goal
    )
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
            return "".join(b.text for b in msg.content if b.type == "text"), "anthropic"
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
