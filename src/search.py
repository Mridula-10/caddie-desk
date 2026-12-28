"""Step 7: vector search over the chunks.

Try it:
    python -m src.search what happens if I cancel late at Badlands
"""
import sys
import time

from psycopg.rows import dict_row

from src.db import connect
from src.embed import embed_query

VECTOR_SQL = """
SELECT r.chunk_id, c.name AS course, r.doc_type, r.heading_path, r.text,
       1 - r.dist AS score
FROM (
    SELECT chunk_id, course_id, doc_type, heading_path, text,
           embedding <=> %(qvec)s AS dist
    FROM chunk
    WHERE (%(course_id)s::text IS NULL OR course_id = %(course_id)s)
    ORDER BY embedding <=> %(qvec)s
    LIMIT %(k)s
) r
JOIN course c USING (course_id)
ORDER BY r.dist, r.chunk_id
"""


def vector_search(question, k=10, course_id=None, prefix=True):
    """Return the k chunks whose meaning is closest to the question."""
    qvec = embed_query(question, prefix=prefix)
    with connect() as conn, conn.cursor(row_factory=dict_row) as cur:
        cur.execute(VECTOR_SQL, {"qvec": qvec, "k": k, "course_id": course_id})
        return cur.fetchall()


if __name__ == "__main__":
    question = " ".join(sys.argv[1:]) or "what happens if I cancel late"
    embed_query("warm up")                 # load the model before timing
    t0 = time.perf_counter()
    rows = vector_search(question)
    ms = (time.perf_counter() - t0) * 1000
    print(f"\nQ: {question}\n")
    for r in rows:
        text = r["text"].replace("\n", " ")[:70]
        print(f"{r['score']:.3f}  {r['course'][:28]:28}  {r['doc_type']:14}  "
              f"{(r['heading_path'] or '')[:24]:24}  {text}")
    print(f"\n{ms:.0f} ms (embedding the question + database search)")