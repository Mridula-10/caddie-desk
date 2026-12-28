"""Steps 7 + 10: vector, keyword and hybrid search over the chunks.

Try it:
    python -m src.search what happens if I cancel late at Badlands
    python -m src.search --mode keyword 150 dollar group administration fee
    python -m src.search --mode hybrid is walking allowed at Carson Valley
"""
import argparse
import re
import time
from difflib import SequenceMatcher

from psycopg.rows import dict_row

from src.config import RRF_K
from src.db import connect
from src.embed import embed_query

# ---------------- vector search (Step 7) ----------------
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

# ---------------- keyword search (Step 10) ----------------
# plainto_tsquery joins the words with AND (&). We swap that for OR (|), so a chunk
# matching SOME of the words still counts; ts_rank_cd ranks chunks matching more words higher.
TSQ = "replace(plainto_tsquery('english', %(q)s)::text, '&', '|')::tsquery"

KEYWORD_SQL = f"""
SELECT r.chunk_id, c.name AS course, r.doc_type, r.heading_path, r.text, r.score
FROM (
    SELECT chunk_id, course_id, doc_type, heading_path, text,
           ts_rank_cd(tsv, {TSQ}) AS score
    FROM chunk
    WHERE tsv @@ {TSQ}
      AND (%(course_id)s::text IS NULL OR course_id = %(course_id)s)
    ORDER BY score DESC, chunk_id
    LIMIT %(k)s
) r
JOIN course c USING (course_id)
ORDER BY r.score DESC, r.chunk_id
"""

# ---------------- hybrid = vector + keyword, fused with RRF (Step 10) ----------------
HYBRID_SQL = f"""
WITH vec AS (
    SELECT chunk_id, ROW_NUMBER() OVER (ORDER BY dist, chunk_id) AS rnk
    FROM (SELECT chunk_id, embedding <=> %(qvec)s AS dist
          FROM chunk
          WHERE (%(course_id)s::text IS NULL OR course_id = %(course_id)s)
          ORDER BY embedding <=> %(qvec)s
          LIMIT %(n)s) v
),
kw AS (
    SELECT chunk_id, ROW_NUMBER() OVER (ORDER BY score DESC, chunk_id) AS rnk
    FROM (SELECT chunk_id, ts_rank_cd(tsv, {TSQ}) AS score
          FROM chunk
          WHERE tsv @@ {TSQ}
            AND (%(course_id)s::text IS NULL OR course_id = %(course_id)s)
          ORDER BY score DESC, chunk_id
          LIMIT %(n)s) k
)
SELECT ch.chunk_id, c.name AS course, ch.doc_type, ch.heading_path, ch.text,
       COALESCE(1.0 / (%(rrf_k)s + vec.rnk), 0)
     + COALESCE(1.0 / (%(rrf_k)s + kw.rnk), 0) AS score
FROM chunk ch
JOIN course c USING (course_id)
LEFT JOIN vec ON vec.chunk_id = ch.chunk_id
LEFT JOIN kw  ON kw.chunk_id  = ch.chunk_id
WHERE vec.chunk_id IS NOT NULL OR kw.chunk_id IS NOT NULL
ORDER BY score DESC, ch.chunk_id
LIMIT %(k)s
"""


def _run(sql, params, filtered, exact):
    """Run a search. When filtering to ONE course and exact=True, switch off the
    HNSW index for this query: Postgres then filters first and compares all ~30
    chunks of that course exactly (avoids 'overfiltering')."""
    with connect() as conn, conn.cursor(row_factory=dict_row) as cur:
        if filtered and exact:
            cur.execute("SET LOCAL enable_indexscan = off")
        cur.execute(sql, params)
        return cur.fetchall()


def vector_search(question, k=10, course_id=None, prefix=True, exact=True):
    qvec = embed_query(question, prefix=prefix)
    return _run(VECTOR_SQL, {"qvec": qvec, "k": k, "course_id": course_id},
                course_id is not None, exact)


def keyword_search(question, k=10, course_id=None, **_):
    return _run(KEYWORD_SQL, {"q": question, "k": k, "course_id": course_id},
                course_id is not None, False)


def hybrid_search(question, k=10, course_id=None, prefix=True, exact=True, n=50):
    qvec = embed_query(question, prefix=prefix)
    params = {"qvec": qvec, "q": question, "k": k, "n": n,
              "course_id": course_id, "rrf_k": RRF_K}
    return _run(HYBRID_SQL, params, course_id is not None, exact)


# ---------------- which course is the question about? (Step 10) ----------------
GENERIC = {"golf", "club", "course", "country", "resort", "casino", "public",
           "the", "at", "and", "of", "gc", "cc", "links"}
_COURSES = None


def _words(text):
    return re.findall(r"[a-z0-9]+", text.lower())


def _courses():
    global _COURSES
    if _COURSES is None:
        with connect() as conn:
            _COURSES = conn.execute("SELECT course_id, name FROM course").fetchall()
    return _COURSES


def _present(word, qwords):
    """Is this name-word in the question? Tolerates small typos for longer words."""
    return any(w == word or (len(word) > 3 and SequenceMatcher(None, w, word).ratio() >= 0.8)
               for w in qwords)


def resolve_course(question, threshold=0.6):
    """Return {'course_id', 'name', 'score', 'candidates'}; course_id is None if
    no course is clearly named (or two are equally likely)."""
    q = _words(question)
    scored = []
    for cid, name in _courses():
        words = _words(name)
        key = [w for w in words if w not in GENERIC] or words
        s_key = sum(_present(w, q) for w in key) / len(key)     # distinctive words found
        s_all = sum(_present(w, q) for w in words) / len(words)  # tie-breaker
        scored.append((s_key, s_all, cid, name))
    scored.sort(reverse=True)
    best, second = scored[0], scored[1]
    if best[0] < threshold:
        return {"course_id": None, "name": None, "score": round(best[0], 2), "candidates": []}
    if best[:2] == second[:2]:
        return {"course_id": None, "name": None, "score": round(best[0], 2),
                "candidates": [best[3], second[3]]}
    return {"course_id": best[2], "name": best[3], "score": round(best[0], 2), "candidates": []}


# ---------------- one entry point ----------------
MODES = {"vector": vector_search, "keyword": keyword_search, "hybrid": hybrid_search}


def search(question, k=10, mode="hybrid", use_course=True, prefix=True, exact=True):
    """Returns (results, course_info)."""
    course = resolve_course(question) if use_course else None
    cid = course["course_id"] if course else None
    return MODES[mode](question, k=k, course_id=cid, prefix=prefix, exact=exact), course


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--mode", default="vector", choices=list(MODES))
    ap.add_argument("--no-course", action="store_true")
    ap.add_argument("question", nargs="+")
    args = ap.parse_args()
    question = " ".join(args.question)

    embed_query("warm up")
    t0 = time.perf_counter()
    rows, course = search(question, mode=args.mode, use_course=not args.no_course)
    ms = (time.perf_counter() - t0) * 1000
    print(f"\nQ: {question}   [mode={args.mode}]")
    print(f"course: {course}\n")
    for r in rows:
        text = r["text"].replace("\n", " ")[:70]
        print(f"{float(r['score']):.3f}  {r['course'][:28]:28}  {r['doc_type']:14}  "
              f"{(r['heading_path'] or '')[:24]:24}  {text}")
    print(f"\n{ms:.0f} ms")