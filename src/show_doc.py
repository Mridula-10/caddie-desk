"""Print one stored document so you can read it.

Usage:
    python -m src.show_doc Acacia booking_policy
    python -m src.show_doc Badlands rate_card
"""
import sys

from src.db import connect

name_part = sys.argv[1] if len(sys.argv) > 1 else ""
doc_type = sys.argv[2] if len(sys.argv) > 2 else "booking_policy"

with connect() as conn:
    row = conn.execute(
        """SELECT c.name, d.doc_type, d.raw_text
           FROM document d JOIN course c USING (course_id)
           WHERE c.name ILIKE %s AND d.doc_type = %s
           LIMIT 1""",
        (f"%{name_part}%", doc_type),
    ).fetchone()

if row is None:
    print(f"No {doc_type} found for a course matching '{name_part}'.")
else:
    print(f"=== {row[0]} | {row[1]} ===\n")
    print(row[2])