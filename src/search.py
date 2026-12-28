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
# The tsquery is built in Python (build_tsquery) as 'word1' | 'word2' | ...
TSQ = "%(tsq)s::tsquery"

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

# ---------------- optional: rare words only (Step 10-3b experiment, REJECTED) ----------------
_COMMON = None
NO_MATCH = "'zzznomatchzzz'"


def _common_lexemes(max_share=0.10):
    """Words found in more than 10% of chunks. Used only when rare_only=True.
    Step 10-3b showed that dropping them hurts: the common words carry the topic."""
    global _COMMON
    if _COMMON is None:
        with connect() as conn:
            total = conn.execute("SELECT count(*) FROM chunk").fetchone()[0]
            rows = conn.execute(
                "SELECT word FROM ts_stat('SELECT tsv FROM chunk') WHERE ndoc > %s",
                (total * max_share,)).fetchall()
        _COMMON = {r[0] for r in rows}
    return _COMMON


def build_tsquery(question, rare_only=False):
    """Question -> 'word1' | 'word2' | ... (stemmed by Postgres, OR-ed together)."""
    with connect() as conn:
        rows = conn.execute(
            "SELECT unnest(tsvector_to_array(to_tsvector('english', %s)))",
            (question,)).fetchall()
    words = [r[0] for r in rows]
    if rare_only:
        rare = [w for w in words if w not in _common_lexemes()]
        words = rare or words          # if every word is common, keep them all
    if not words:
        return NO_MATCH
    return " | ".join("'" + w.replace("'", "''") + "'" for w in words)


def _run(sql, params, filtered, exact):
    """Run a search. When filtering to ONE course and exact=True, switch off the
    HNSW index for this query: Postgres then filters first and compares all ~30
    chunks of that course exactly (avoids 'overfiltering')."""
    with connect() as conn, conn.cursor(row_factory=dict_row) as cur:
        if filtered and exact:
            cur.execute("SET LOCAL enable_indexscan = off")
        cur.execute(sql, params)
        return cur.fetchall()


def vector_search(question, k=10, course_id=None, prefix=True, exact=True, **_):
    qvec = embed_query(question, prefix=prefix)
    return _run(VECTOR_SQL, {"qvec": qvec, "k": k, "course_id": course_id},
                course_id is not None, exact)


def keyword_search(question, k=10, course_id=None, rare_only=False, **_):
    params = {"tsq": build_tsquery(question, rare_only), "k": k, "course_id": course_id}
    return _run(KEYWORD_SQL, params, course_id is not None, False)


def hybrid_search(question, k=10, course_id=None, prefix=True, exact=True, n=50,
                  rare_only=False, **_):
    qvec = embed_query(question, prefix=prefix)
    params = {"qvec": qvec, "tsq": build_tsquery(question, rare_only), "k": k, "n": n,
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
        s_key = sum(_present(w, q) for w in key) / len(key)
        s_all = sum(_present(w, q) for w in words) / len(words)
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


def search(question, k=10, mode="hybrid", use_course=True, prefix=True, exact=True,
           rare_only=False):
    """Returns (results, course_info)."""
    course = resolve_course(question) if use_course else None
    cid = course["course_id"] if course else None
    return MODES[mode](question, k=k, course_id=cid, prefix=prefix, exact=exact,
                       rare_only=rare_only), course


# ---------------- reranking (Step 11) ----------------
def rerank_text(r):
    """What the reranker reads: course + doc type, then the chunk (heading is in the text)."""
    return f"{r['course']} - {r['doc_type'].replace('_', ' ')}\n{r['text']}"


def search_reranked(question, k=5, pool=20, mode="hybrid", use_course=True, prefix=True,
                    exact=True, rare_only=False):
    """Search for `pool` candidates, let the reranker reorder them, keep the best k.
    'score' becomes the reranker score (0..1); the old score is kept in 'search_score'."""
    from src.rerank import rerank
    rows, course = search(question, k=pool, mode=mode, use_course=use_course,
                          prefix=prefix, exact=exact, rare_only=rare_only)
    out = []
    for r, s in rerank(question, rows, get_text=rerank_text, top=k):
        r = dict(r)
        r["search_score"] = r["score"]
        r["score"] = s
        out.append(r)
    return out, course


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--mode", default="vector", choices=list(MODES))
    ap.add_argument("--no-course", action="store_true")
    ap.add_argument("--rare-only", action="store_true",
                    help="keyword: drop common words (Step 10-3b experiment)")
    ap.add_argument("--rerank", action="store_true",
                    help="Step 11: rerank the top 50 and show the best 5")
    ap.add_argument("question", nargs="+")
    args = ap.parse_args()
    question = " ".join(args.question)

    embed_query("warm up")
    if args.rerank:
        from src.rerank import score
        score("warm up", ["warm up"])
    print("keyword query:", build_tsquery(question, args.rare_only))
    t0 = time.perf_counter()
    if args.rerank:
        rows, course = search_reranked(question, k=5, mode=args.mode,
                                       use_course=not args.no_course,
                                       rare_only=args.rare_only)
    else:
        rows, course = search(question, mode=args.mode, use_course=not args.no_course,
                              rare_only=args.rare_only)
    ms = (time.perf_counter() - t0) * 1000
    print(f"\nQ: {question}   [mode={args.mode}{' + rerank' if args.rerank else ''}]")
    print(f"course: {course}\n")
    for r in rows:
        text = r["text"].replace("\n", " ")[:70]
        print(f"{float(r['score']):.3f}  {r['course'][:28]:28}  {r['doc_type']:14}  "
              f"{(r['heading_path'] or '')[:24]:24}  {text}")
    print(f"\n{ms:.0f} ms")