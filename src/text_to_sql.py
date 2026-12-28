"""Step 13-3: text-to-SQL. The LLM writes one SELECT over the facts tables, the guards
check it, it runs as the read-only user, and the LLM explains the rows.

Try:  python -m src.text_to_sql Which Arizona course has the highest slope rating
"""
import re
import sys
import time
from functools import lru_cache

import psycopg

from src.config import SQL_DATABASE_URL
from src.llm import complete
from src.sql_guard import ALLOWED_TABLES, MAX_ROWS, SQLGuardError, run_sql

SAMPLE_COLUMNS = [("course", "state"), ("course", "course_type"), ("tee_set", "gender"),
                  ("tee_set", "tee_name"), ("climate_norm", "month")]

NOTES = """Notes:
- course_id links all tables. When the answer is about specific courses, include the
  course name (course.name). For one overall number (a total, count or average across
  courses), return just that number in one row.
- Course names: pick the course from the exact list of names above and compare with
  name = '<exact name>'. Users misspell names (hyphens, missing words), so never copy
  the user's spelling.
- state is a 2-letter code: 'AZ', 'CA' or 'NV'.
- course_type is written inconsistently ('Public', 'public', 'Public/Municipal'...):
  match it with ILIKE, e.g. course_type ILIKE '%public%'.
- Units: temperatures in degrees Fahrenheit (avg_high_f, avg_low_f, avg_temp_f),
  precipitation in inches (precip_in), all distances in yards.
- Length: course.yardage = whole course; tee_set.yardage = per tee set; hole.yards = per hole.
  Some values are NULL.
- slope and course_rating belong to a tee set; a course has several tee sets, often one
  row per gender. Return all matching rows (e.g. both genders) unless one is asked for,
  and include the gender column so each value can be told apart.
- Tee names: "the Blue tees" means tee_name ILIKE 'blue' (that exact name, any case),
  not '%blue%'. "Back tees" or "tips" = the tee set with the highest yardage at that
  course; "forward tees" = the lowest yardage.
- Highest / lowest / longest / shortest: exclude NULLs and return ALL tied rows, using
  WHERE x = (SELECT MAX(x) ...) rather than ORDER BY ... LIMIT 1.
- amenities is a text array: use the exact amenity values listed above,
  e.g. 'driving_range' = ANY(amenities). A missing amenity does NOT mean something is
  forbidden. Policies (walking, carts, dress code, fees, rules) are NOT stored in this
  database: never derive them from it.
- See the sample values above for how months, genders and tee names are stored.
- Write exactly ONE PostgreSQL SELECT statement. Never change data."""

SYSTEM_SQL = """You write PostgreSQL queries for a golf course database.
Reply with ONE SELECT statement inside a ```sql code block, and nothing else.
If the question cannot be answered from these tables, reply with exactly: NO_SQL

{card}"""

SYSTEM_EXPLAIN = f"""You are Caddie Desk. Answer the question using ONLY the query result below.
- Copy numbers exactly and give units where they apply (yards, degrees F, inches).
- If the result is empty, say that no matching data was found.
- If the result has {MAX_ROWS} rows, say the list may be incomplete.
- End your answer with [SQL] to show it comes from the database.
- 1 to 3 sentences."""

EMPTY_NOTE = ("the query returned no rows. Check the course name, tee names and amenity "
              "values against the exact lists in the schema, then try again. If no rows "
              "is really the right answer, write the same query again.")

FACTS_ONLY_NOTE = ("\n\nThis question also has a policy part (rules, fees, walking, dress "
                   "code...) that will be answered from documents. Write SQL ONLY for the "
                   "database part: for example, find the courses that match the database "
                   "conditions in the question and return their names. Ignore the policy "
                   "part completely. Do NOT reply NO_SQL if any part of the question can be "
                   "answered from the database.")


@lru_cache(maxsize=1)
def schema_card():
    """Tables, columns, sample values, exact course names and amenity values - read live."""
    lines = ["Tables (PostgreSQL):"]
    with psycopg.connect(SQL_DATABASE_URL) as conn:
        for table in sorted(ALLOWED_TABLES):
            cols = conn.execute("""SELECT column_name, data_type FROM information_schema.columns
                                   WHERE table_schema = 'public' AND table_name = %s
                                   ORDER BY ordinal_position""", (table,)).fetchall()
            lines.append(f"  {table}(" + ", ".join(f"{c} {t}" for c, t in cols) + ")")
        lines.append("")
        for table, col in SAMPLE_COLUMNS:
            vals = conn.execute(f"SELECT DISTINCT {col} FROM {table} WHERE {col} IS NOT NULL "
                                f"ORDER BY 1 LIMIT 8").fetchall()
            lines.append(f"  sample values of {table}.{col}: "
                         + ", ".join(repr(v[0]) for v in vals))
        amen = conn.execute("SELECT DISTINCT unnest(amenities) FROM course ORDER BY 1").fetchall()
        lines.append("  all amenity values: " + ", ".join(repr(a[0]) for a in amen))
        names = conn.execute("SELECT name FROM course ORDER BY name").fetchall()
        lines.append("  exact course names: " + "; ".join(n[0] for n in names))
    return "\n".join(lines) + "\n\n" + NOTES


def extract_sql(text):
    """Pull the SQL out of the LLM reply. None means the LLM said NO_SQL."""
    text = (text or "").strip()
    if text.upper().startswith("NO_SQL"):
        return None
    m = re.search(r"```(?:sql)?\s*(.*?)```", text, re.DOTALL | re.IGNORECASE)
    sql = (m.group(1) if m else text).strip()
    return sql.rstrip(";").strip()


def ask_sql(question, facts_only=False):
    """LLM writes SQL -> guards -> run. One retry on an error OR an empty result.
    facts_only=True (hybrid questions): write SQL only for the database part."""
    out = {"question": question, "sql": None, "columns": [], "rows": [],
           "error": None, "attempts": 0}
    system = SYSTEM_SQL.format(card=schema_card())
    if facts_only:
        system = system.replace(
            "If the question cannot be answered from these tables, reply with exactly: NO_SQL",
            "The question also needs documents; your job is ONLY its database part, "
            "so always write a query (never reply NO_SQL).")
    previous = error = None
    for attempt in (1, 2):
        out["attempts"] = attempt
        user = f"Question: {question}"
        if facts_only:
            user += FACTS_ONLY_NOTE
        if error:
            user += (f"\n\nYour previous query:\n{previous}\nproblem: {error}\n"
                     "Write a corrected query.")
        sql = extract_sql(complete(system, user))
        if sql is None:
            out["error"] = "NO_SQL"
            return out
        try:
            safe, cols, rows = run_sql(sql)
        except SQLGuardError as e:
            previous, error = sql, f"blocked by guard: {e}"
            out.update(sql=sql, error=error)
            continue
        except psycopg.Error as e:
            previous, error = sql, f"{type(e).__name__}: {str(e).splitlines()[0]}"
            out.update(sql=sql, error=error)
            continue
        out.update(sql=safe, columns=cols, rows=rows, error=None)
        if rows or attempt == 2:
            return out
        previous, error = safe, EMPTY_NOTE           # empty result: one more try
    return out


def format_rows(columns, rows):
    lines = [" | ".join(columns)]
    lines += [" | ".join("" if v is None else str(v) for v in r) for r in rows]
    return "\n".join(lines)


def answer_sql(question):
    """Full SQL route: returns a dict with answer, sql, rows, refused, reason, ms."""
    t0 = time.perf_counter()
    res = ask_sql(question)
    out = {**res, "answer": None, "refused": False, "reason": None}
    if res["error"]:
        out.update(refused=True, reason=res["error"],
                   answer="I couldn't get that from the course database, so I won't guess.")
    else:
        user = (f"Question: {question}\n\nQuery:\n{res['sql']}\n\n"
                f"Result ({len(res['rows'])} rows):\n{format_rows(res['columns'], res['rows'])}")
        out["answer"] = (complete(SYSTEM_EXPLAIN, user) or "").strip()
    out["ms"] = round((time.perf_counter() - t0) * 1000)
    return out


if __name__ == "__main__":
    q = " ".join(sys.argv[1:])
    r = answer_sql(q)
    print(f"\nQ: {q}")
    print(f"attempts: {r['attempts']}   error: {r['error']}")
    print(f"\nSQL:\n{r['sql']}\n")
    if r["rows"]:
        print(format_rows(r["columns"], r["rows"][:10]))
        if len(r["rows"]) > 10:
            print(f"... ({len(r['rows'])} rows)")
    print(f"\n{r['answer']}\n\n{r['ms']} ms")