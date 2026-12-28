"""Steps 9-11: measure retrieval on the TUNE split's policy questions.

Every run appends one row to eval/runs.md (an automatic log; never edit it by hand).
Copy the rows you want into eval/results.md (your write-up).

Usage:
    python -m eval.run_eval --mode vector --no-course --label "vector only"
    python -m eval.run_eval --mode hybrid --label "RRF hybrid + course filter"
    python -m eval.run_eval --mode hybrid --rerank --label "hybrid + course + rerank"
"""
import argparse
import json
import time
from pathlib import Path
from statistics import mean

from eval.metrics import mrr, recall_at_k
from src.db import connect
from src.embed import embed_query
from src.search import MODES, search, search_reranked

GOLDEN = Path("eval/golden.jsonl")
RESULTS = Path("eval/runs.md")
TABLE_HEADER = ("# Run log (written by eval/run_eval.py - do not edit)\n\n"
                "| Config | recall@5 | recall@10 | MRR | p95 ms | chunks | n |\n"
                "|---|---|---|---|---|---|---|\n")


def relevant_ids(cur, gold):
    """All chunk ids that count as a correct answer (course + doc_type + phrase)."""
    ids = set()
    for g in gold:
        cur.execute("""SELECT ch.chunk_id FROM chunk ch JOIN course c USING (course_id)
                       WHERE c.name ILIKE %s AND ch.doc_type = %s AND ch.text ILIKE %s""",
                    (f"%{g['course']}%", g["doc_type"], f"%{g['phrase']}%"))
        ids |= {row[0] for row in cur.fetchall()}
    return ids


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--label", required=True)
    ap.add_argument("--mode", default="vector", choices=list(MODES))
    ap.add_argument("--no-course", action="store_true", help="do not filter by course")
    ap.add_argument("--no-prefix", action="store_true")
    ap.add_argument("--hnsw-filter", action="store_true",
                    help="filter by course but keep using the HNSW index (shows overfiltering)")
    ap.add_argument("--split", default="tune")
    ap.add_argument("--rare-only", action="store_true",
                    help="keyword: drop common words (Step 10-3b experiment)")
    ap.add_argument("--rerank", action="store_true",
                    help="Step 11: rerank a pool of candidates with the cross-encoder")
    ap.add_argument("--pool", type=int, default=20, help="candidates given to the reranker")
    args = ap.parse_args()

    rows = [json.loads(l) for l in GOLDEN.read_text(encoding="utf-8").splitlines() if l.strip()]
    qs = [q for q in rows if q["route"] == "rag" and q["split"] == args.split]

    embed_query("warm up")                       # load the models before timing
    if args.rerank:
        from src.rerank import score
        score("warm up", ["warm up"])

    opts = dict(mode=args.mode, use_course=not args.no_course, prefix=not args.no_prefix,
                exact=not args.hnsw_filter, rare_only=args.rare_only)
    r5, r10, rr, lat, failures, short = [], [], [], [], [], 0
    with connect() as conn, conn.cursor() as cur:
        cur.execute("SELECT count(*) FROM chunk")
        n_chunks = cur.fetchone()[0]
        for q in qs:
            rel = relevant_ids(cur, q["gold"])
            t0 = time.perf_counter()
            if args.rerank:
                hits, course = search_reranked(q["question"], k=10, pool=args.pool, **opts)
            else:
                hits, course = search(q["question"], k=10, **opts)
            lat.append((time.perf_counter() - t0) * 1000)
            short += len(hits) < 10
            ids = [h["chunk_id"] for h in hits]
            r5.append(recall_at_k(ids, rel, 5))
            r10.append(recall_at_k(ids, rel, 10))
            rr.append(mrr(ids, rel))
            if r5[-1] == 0:
                failures.append((q, course, hits[:3]))

    p95 = sorted(lat)[max(0, round(0.95 * len(lat)) - 1)]
    print(f"\n{args.label}  ({len(qs)} questions, {n_chunks} chunks)")
    print(f"  recall@5  {mean(r5):.2f}")
    print(f"  recall@10 {mean(r10):.2f}")
    print(f"  MRR       {mean(rr):.2f}")
    print(f"  p95       {p95:.0f} ms")
    print(f"  questions that got fewer than 10 results: {short}")

    print(f"\nFAILURES (correct chunk not in top 5): {len(failures)}")
    for q, course, top in failures:
        print(f"\n  {q['id']}: {q['question']}")
        print(f"     expected: {q['gold']}")
        print(f"     course resolved: {course['name'] if course else '(no filter)'}")
        for h in top:
            print(f"     got: {float(h['score']):.3f}  {h['course'][:30]} | {h['doc_type']} | "
                  f"{(h['heading_path'] or '')[:40]}")

    text = RESULTS.read_text(encoding="utf-8") if RESULTS.exists() else TABLE_HEADER
    if not text.endswith("\n"):
        text += "\n"
    text += (f"| {args.label} | {mean(r5):.2f} | {mean(r10):.2f} | {mean(rr):.2f} "
             f"| {p95:.0f} | {n_chunks} | {len(qs)} |\n")
    RESULTS.write_text(text, encoding="utf-8")
    print(f"\nrow appended to {RESULTS}")


if __name__ == "__main__":
    main()