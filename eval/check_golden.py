"""Step 8: check that every answer in eval/golden.jsonl really exists in the database.

Run:  python -m eval.check_golden
"""
import json
from collections import Counter
from pathlib import Path

from src.db import connect

GOLDEN = Path("eval/golden.jsonl")


def find_courses(cur, pattern):
    cur.execute("SELECT course_id, name FROM course WHERE name ILIKE %s", (f"%{pattern}%",))
    return cur.fetchall()


def count_chunks(cur, phrase, course_id=None, doc_type=None):
    cur.execute("""SELECT count(*) FROM chunk
                   WHERE text ILIKE %s
                     AND (%s::text IS NULL OR course_id = %s)
                     AND (%s::text IS NULL OR doc_type = %s)""",
                (f"%{phrase}%", course_id, course_id, doc_type, doc_type))
    return cur.fetchone()[0]


def main():
    rows = [json.loads(line) for line in GOLDEN.read_text(encoding="utf-8").splitlines() if line.strip()]
    print("total   ", len(rows))
    print("by route", dict(Counter(r["route"] for r in rows)))
    print("by split", dict(Counter(r["split"] for r in rows)))
    problems = [f"duplicate id {i}" for i, n in Counter(r["id"] for r in rows).items() if n > 1]

    with connect() as conn, conn.cursor() as cur:
        for r in rows:
            rid, route = r["id"], r["route"]
            print(f"\n{rid} [{route}] {r['question']}")

            if route in ("sql", "hybrid"):
                try:
                    cur.execute(r["answer_sql"])
                    ans = cur.fetchall()
                except Exception as e:
                    conn.rollback()
                    problems.append(f"{rid}: answer_sql failed: {e}")
                    continue
                print(f"    answer: {ans[:6]}{' ...' if len(ans) > 6 else ''}")
                if not ans or all(v is None for v in ans[0]):
                    problems.append(f"{rid}: answer_sql returned nothing")
                if route == "hybrid":
                    hits = 0
                    for (name, *_) in ans:
                        cid = find_courses(cur, name)[0][0]
                        hits += count_chunks(cur, r["phrase"], cid, r["doc_type"]) > 0
                    print(f"    {hits}/{len(ans)} of those courses mention '{r['phrase']}' in {r['doc_type']}")

            elif route == "rag":
                for g in r["gold"]:
                    matches = find_courses(cur, g["course"])
                    if len(matches) != 1:
                        problems.append(f"{rid}: '{g['course']}' matches {len(matches)} courses "
                                        f"{[m[1] for m in matches]}")
                        continue
                    n = count_chunks(cur, g["phrase"], matches[0][0], g["doc_type"])
                    print(f"    {'OK' if n else 'MISSING'}: {n} chunk(s) in {matches[0][1]} | "
                          f"{g['doc_type']} contain '{g['phrase']}'")
                    if not n:
                        problems.append(f"{rid}: '{g['phrase']}' not found in {matches[0][1]} {g['doc_type']}")

            elif route == "refuse":
                cid = None
                if r.get("course"):
                    matches = find_courses(cur, r["course"])
                    cid = matches[0][0] if len(matches) == 1 else None
                for term in r["check_terms"]:
                    n = count_chunks(cur, term, cid, r.get("doc_type"))
                    print(f"    '{term}': {n} chunk(s)")
                    if n:
                        problems.append(f"{rid}: '{term}' appears in {n} chunk(s), so it may be answerable")

    print("\n" + "=" * 60)
    if problems:
        print(f"{len(problems)} PROBLEM(S) TO FIX:")
        for p in problems:
            print("  -", p)
    else:
        print("ALL GOOD: every answer is verified in the database.")


if __name__ == "__main__":
    main()