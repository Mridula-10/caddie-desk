"""Deployment step 6: build the secrets for Streamlit Community Cloud from .env.

It writes .cache/streamlit_secrets.toml (the .cache folder is ignored by git):
  * DATABASE_URL     <- NEON_DATABASE_URL       (the cloud database)
  * SQL_DATABASE_URL <- NEON_SQL_DATABASE_URL   (the read-only user)
  * CADDIE_DIRECT = "1"                         (chat screen without the API)
  * DAILY_QUESTION_LIMIT = "50"                 (protects the free Groq quota)
  * every other setting from .env (API key, model names, ...) is copied as is,
    except local-only ones (your laptop's database, HF offline mode).

Then: open the file, copy everything into Streamlit Cloud -> Advanced settings ->
Secrets, and DELETE the file. Never commit it.

Run:  python deploy/make_streamlit_secrets.py
"""
import json
from pathlib import Path

from dotenv import dotenv_values

env = dotenv_values(".env")
for need in ("NEON_DATABASE_URL", "NEON_SQL_DATABASE_URL"):
    if not env.get(need):
        raise SystemExit(f"{need} is missing in .env. Do deployment steps 1-4 first.")

SKIP = {"DATABASE_URL", "SQL_DATABASE_URL", "NEON_DATABASE_URL", "NEON_SQL_DATABASE_URL",
        "HF_HUB_OFFLINE", "CADDIE_API", "CADDIE_DIRECT", "DAILY_QUESTION_LIMIT"}

secrets = {
    "DATABASE_URL": env["NEON_DATABASE_URL"],
    "SQL_DATABASE_URL": env["NEON_SQL_DATABASE_URL"],
    "CADDIE_DIRECT": "1",
    "DAILY_QUESTION_LIMIT": "50",
}
for key, value in env.items():
    if key not in SKIP and value:
        secrets[key] = value

out = Path(".cache/streamlit_secrets.toml")
out.parent.mkdir(exist_ok=True)
out.write_text("".join(f"{k} = {json.dumps(v)}\n" for k, v in secrets.items()),
               encoding="utf-8")

print(f"Wrote {out} with {len(secrets)} settings:")
for k in secrets:
    print(f"  {k}")
print("Values are not shown. Copy the file's contents into Streamlit Cloud, then delete it.")
