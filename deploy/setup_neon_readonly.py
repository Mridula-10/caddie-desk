"""Deployment step 4A: create the read-only database user (caddie_ro) in Neon.

What it does, automatically:
  1. makes a strong random password
  2. creates (or updates) the user caddie_ro in Neon: it may only READ the
     4 facts tables, every transaction is read-only, max 3 seconds per query
  3. saves NEON_SQL_DATABASE_URL in .env (the password is never printed)
  4. tests it: reading works, writing is blocked

Run:  python deploy/setup_neon_readonly.py
"""
import secrets
from pathlib import Path
from urllib.parse import urlsplit, urlunsplit

import psycopg
from dotenv import dotenv_values
from psycopg import sql

ENV = Path(".env")
KEY = "NEON_SQL_DATABASE_URL"

owner_url = dotenv_values(ENV).get("NEON_DATABASE_URL")
if not owner_url:
    raise SystemExit("NEON_DATABASE_URL is missing in .env. Add it first.")

password = secrets.token_urlsafe(24)

with psycopg.connect(owner_url, autocommit=True) as conn:
    exists = conn.execute("SELECT 1 FROM pg_roles WHERE rolname = 'caddie_ro'").fetchone()
    verb = "ALTER" if exists else "CREATE"
    conn.execute(sql.SQL(verb + " ROLE caddie_ro LOGIN PASSWORD {}").format(sql.Literal(password)))
    db = conn.execute("SELECT current_database()").fetchone()[0]
    conn.execute(sql.SQL("GRANT CONNECT ON DATABASE {} TO caddie_ro").format(sql.Identifier(db)))
    conn.execute("GRANT USAGE ON SCHEMA public TO caddie_ro")
    conn.execute("GRANT SELECT ON course, tee_set, hole, climate_norm TO caddie_ro")
    conn.execute("ALTER ROLE caddie_ro SET default_transaction_read_only = on")
    conn.execute("ALTER ROLE caddie_ro SET statement_timeout = '3s'")

u = urlsplit(owner_url)
host = u.hostname + (f":{u.port}" if u.port else "")
ro_url = urlunsplit((u.scheme, f"caddie_ro:{password}@{host}", u.path, u.query, ""))

# test the new user: reading must work, writing must fail
with psycopg.connect(ro_url) as conn:
    courses = conn.execute("SELECT count(*) FROM course").fetchone()[0]
    try:
        conn.execute("CREATE TABLE should_fail (i int)")
        write_blocked = False
    except psycopg.Error:
        write_blocked = True

# save to .env (replace an old line if there is one)
lines = [l for l in ENV.read_text(encoding="utf-8").splitlines() if not l.startswith(KEY + "=")]
lines.append(f"{KEY}={ro_url}")
ENV.write_text("\n".join(lines) + "\n", encoding="utf-8")

print(f"Read-only user caddie_ro is ready in Neon.")
print(f"  can read courses: {courses}")
print(f"  writing blocked:  {write_blocked}")
print(f"  saved {KEY} in .env (password not shown)")
