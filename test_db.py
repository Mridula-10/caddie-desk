import os, psycopg
from dotenv import load_dotenv

load_dotenv()
with psycopg.connect(os.environ["DATABASE_URL"]) as conn:
    print(conn.execute("SELECT version();").fetchone()[0])
    print("pgvector:", conn.execute(
        "SELECT extversion FROM pg_extension WHERE extname='vector';").fetchone()[0])
    