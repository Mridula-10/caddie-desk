"""Step 13-1: guards for LLM-written SQL, and a safe way to run it.

Locks (each one alone should be enough; together = defence in depth):
  1. parse the SQL properly (sqlglot): exactly ONE statement, and it must be a SELECT
  2. nothing inside it may change data (no INSERT/UPDATE/DELETE/DROP..., even inside a WITH)
  3. only the 4 facts tables; no other schemas, no pg_* / system functions
  4. a LIMIT is added if missing, and at most MAX_ROWS rows are fetched
  5. run as the read-only user caddie_ro, in a READ ONLY transaction, 3 s timeout

Try:
    python -m src.sql_guard "SELECT name, par FROM course WHERE state = 'NV' ORDER BY name"
    python -m src.sql_guard "DELETE FROM course"
"""
import re
import sys

import psycopg
import sqlglot
from sqlglot import exp

from src.config import SQL_DATABASE_URL

ALLOWED_TABLES = {"course", "tee_set", "hole", "climate_norm"}
MAX_ROWS = 50
TIMEOUT = "3s"
FORBIDDEN_NODES = {"Insert", "Update", "Delete", "Merge", "Drop", "Create", "Alter",
                   "AlterTable", "TruncateTable", "Command", "Copy", "Grant", "Revoke",
                   "Set", "Transaction", "Commit", "Rollback", "Into", "Lock"}
FORBIDDEN_FUNCS = re.compile(r"\b(pg_\w+|lo_\w+|dblink\w*|set_config|current_setting"
                             r"|query_to_xml\w*|xpath\w*|txid_\w+)\s*\(", re.IGNORECASE)
ROOTS = tuple(getattr(exp, n) for n in ("Select", "Union", "Intersect", "Except")
              if hasattr(exp, n))


class SQLGuardError(ValueError):
    """The SQL was rejected; the message says why."""


def check_sql(sql):
    """Return a safe version of the SQL, or raise SQLGuardError."""
    if not sql or not sql.strip():
        raise SQLGuardError("empty query")
    if FORBIDDEN_FUNCS.search(sql):
        raise SQLGuardError("forbidden function")
    try:
        statements = [s for s in sqlglot.parse(sql, read="postgres") if s is not None]
    except sqlglot.errors.ParseError as e:
        raise SQLGuardError(f"could not parse: {str(e).splitlines()[0]}")
    if len(statements) != 1:
        raise SQLGuardError(f"expected exactly 1 statement, got {len(statements)}")
    tree = statements[0]
    if not isinstance(tree, ROOTS):
        raise SQLGuardError(f"only SELECT is allowed, got {type(tree).__name__}")
    for node in tree.find_all(exp.Expression):
        if type(node).__name__ in FORBIDDEN_NODES:
            raise SQLGuardError(f"forbidden operation: {type(node).__name__}")

    ctes = {c.alias.lower() for c in tree.find_all(exp.CTE)}
    for t in tree.find_all(exp.Table):
        name, schema = t.name.lower(), (t.db or "").lower()
        if schema and schema != "public":
            raise SQLGuardError(f"schema not allowed: {schema}")
        if name in ctes:
            continue
        if name not in ALLOWED_TABLES:
            raise SQLGuardError(f"table not allowed: {name or '(function)'}")

    if not tree.args.get("limit"):
        try:
            tree = tree.limit(MAX_ROWS)
        except AttributeError:
            return f"SELECT * FROM ({tree.sql(dialect='postgres')}) AS q LIMIT {MAX_ROWS}"
    return tree.sql(dialect="postgres")


def run_sql(sql):
    """Check the SQL, run it as the read-only user. Returns (safe_sql, columns, rows)."""
    safe = check_sql(sql)
    with psycopg.connect(SQL_DATABASE_URL) as conn:
        conn.read_only = True
        with conn.cursor() as cur:
            cur.execute(f"SET LOCAL statement_timeout = '{TIMEOUT}'")
            cur.execute(safe)
            cols = [d.name for d in cur.description]
            rows = cur.fetchmany(MAX_ROWS)
        conn.rollback()
    return safe, cols, rows


if __name__ == "__main__":
    sql = " ".join(sys.argv[1:])
    try:
        safe, cols, rows = run_sql(sql)
    except SQLGuardError as e:
        print(f"BLOCKED by guard: {e}")
        sys.exit(1)
    except psycopg.Error as e:
        print(f"BLOCKED by database: {type(e).__name__}: {str(e).splitlines()[0]}")
        sys.exit(1)
    print(f"ran: {safe}\n")
    print(" | ".join(cols))
    for r in rows:
        print(" | ".join(str(v) for v in r))
    print(f"\n{len(rows)} row(s)")