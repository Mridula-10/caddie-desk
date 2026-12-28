"""Look up chunks that contain a word, for writing golden questions.

Usage:
    python -m src.find Badlands cancel
    python -m src.find "Desert Hawk Coyote" hours
"""
import sys

from src.db import connect

course_part, word = sys.argv[1], sys.argv[2]

with connect() as conn:
    rows = conn.execute(
        """SELECT c.name, ch.doc_type, ch.heading_path, ch.text
           FROM chunk ch JOIN course c USING (course_id)
           WHERE c.name ILIKE %s AND ch.text ILIKE %s
           ORDER BY ch.doc_type, ch.ord""",
        (f"%{course_part}%", f"%{word}%"),
    ).fetchall()

for name, doc_type, heading, text in rows:
    print(f"\n=== {name} | {doc_type} | {heading}")
    print(text[:400])
print(f"\n{len(rows)} chunk(s) found")