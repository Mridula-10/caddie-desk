"""Look inside group mode for one hybrid question.
No new LLM calls: the SQL reply comes from the cache; search + reranker run locally.

Usage:  python -m eval.debug_group Can you wear jeans at our public courses in Arizona?
"""
import sys

from src.answer import group_courses, search_per_course
from src.config import REFUSE_SCORE
from src.text_to_sql import ask_sql

q = " ".join(sys.argv[1:])
r = ask_sql(q, facts_only=True)
print("SQL error:", r["error"])
print("SQL:", r["sql"])
print("rows:", r["rows"][:15])
ids = group_courses(r)
print(f"\ncourses found in the rows: {len(ids)}   (threshold {REFUSE_SCORE})\n")
for h in search_per_course(q, ids):
    keep = "KEEP" if h["score"] >= REFUSE_SCORE else "drop"
    print(f"  {keep}  {h['score']:6.2f}  {h['course'][:35]:35} {h['doc_type']:14} "
          f"{(h['heading_path'] or '')[:35]}")