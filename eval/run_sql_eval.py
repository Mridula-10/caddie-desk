"""Step 13-5: measure the router (all tune questions) and text-to-SQL (F tune questions).

Usage:  python -m eval.run_sql_eval
"""
import json
from collections import Counter, defaultdict
from decimal import Decimal
from pathlib import Path

from src.router import route_question
from src.sql_guard import run_sql
from src.text_to_sql import ask_sql

GOLDEN = Path("eval/golden.jsonl")
ROUTES = ["sql", "rag", "hybrid"]


def norm(v):
    """Numbers -> float, text -> lower-case."""
    if v is None:
        return None
    if isinstance(v, (int, float, Decimal)):
        return float(v)
    return str(v).strip().lower()


def same(a, b):
    """Numbers count as equal if they differ by at most 0.5 (rounding)."""
    if isinstance(a, float) and isinstance(b, float):
        return abs(a - b) <= 0.5
    return a == b


def row_contains(gen_row, gold_row):
    """Every gold value must match a different value in the generated row."""
    pool = [norm(v) for v in gen_row]
    for g in (norm(v) for v in gold_row):
        for i, v in enumerate(pool):
            if same(g, v):
                pool.pop(i)
                break
        else:
            return False
    return True


def rows_match(gold_rows, gen_rows):
    """Every gold row must appear inside some generated row (extra columns are fine),
    and the generated result may not be much longer than the gold one."""
    if not all(any(row_contains(r, g) for r in gen_rows) for g in gold_rows):
        return False
    return len(gen_rows) <= len(gold_rows) + 2


def main():
    rows = [json.loads(l) for l in GOLDEN.read_text(encoding="utf-8").splitlines() if l.strip()]
    tune = [q for q in rows if q["split"] == "tune"]

    # ---------- 1) router ----------
    print("ROUTER (all tune questions)")
    matrix = defaultdict(Counter)
    wrong = []
    for q in tune:
        choice, _ = route_question(q["question"])
        matrix[q["route"]][choice] += 1
        if q["route"] in ROUTES and choice != q["route"]:
            wrong.append((q, choice))
        print(f"  {q['id']:4} label {q['route']:7} router {choice}", flush=True)

    print("\n  label \\ router   " + "".join(f"{r:>8}" for r in ROUTES))
    for label in ROUTES + ["refuse"]:
        if label in matrix:
            print(f"  {label:16}" + "".join(f"{matrix[label][r]:>8}" for r in ROUTES))
    graded = sum(sum(matrix[l].values()) for l in ROUTES)
    correct = sum(matrix[l][l] for l in ROUTES)
    print(f"\n  routing accuracy (sql/rag/hybrid labels): {correct}/{graded}")
    for q, choice in wrong:
        print(f"  WRONG {q['id']}: label {q['route']}, router {choice}: {q['question']}")

    # ---------- 2) text-to-SQL ----------
    print("\nTEXT-TO-SQL (F tune questions)")
    fq = [q for q in tune if q["route"] == "sql"]
    ok, fails, retries = 0, [], 0
    for q in fq:
        _, _, gold_rows = run_sql(q["answer_sql"])
        res = ask_sql(q["question"])
        good = not res["error"] and rows_match(gold_rows, res["rows"])
        ok += good
        retries += res["attempts"] > 1
        print(f"  {q['id']:4} {'OK ' if good else 'BAD'}  attempts {res['attempts']}  "
              f"{q['question'][:60]}", flush=True)
        if not good:
            fails.append((q, gold_rows, res))

    print(f"\n  execution accuracy: {ok}/{len(fq)}   (needed a retry: {retries})")
    for q, gold_rows, res in fails:
        print(f"\n  BAD {q['id']}: {q['question']}")
        print(f"     gold SQL: {q['answer_sql']}")
        print(f"     gold rows: {gold_rows[:3]}")
        print(f"     LLM SQL:  {res['sql']}")
        print(f"     LLM rows: {res['rows'][:3]}   error: {res['error']}")


if __name__ == "__main__":
    main()