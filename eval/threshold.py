"""Step 11-3: choose the refusal threshold from reranker scores.

For every TUNE question we run search + rerank and keep the TOP reranker score.
Answerable (rag) questions should score high, refuse questions low.
The threshold goes in the gap between them.

Usage:  python -m eval.threshold
"""
import json
from pathlib import Path

from src.rerank import score
from src.search import search_reranked

GOLDEN = Path("eval/golden.jsonl")
CANDIDATES = [0, 1, 1.5, 1.8, 2, 2.5, 3, 4, 5]


def top_score(question):
    hits, _ = search_reranked(question, k=1)
    return (hits[0]["score"], hits[0]) if hits else (0.0, None)


def main():
    rows = [json.loads(l) for l in GOLDEN.read_text(encoding="utf-8").splitlines() if l.strip()]
    tune = [q for q in rows if q["split"] == "tune"]
    answer = [q for q in tune if q["route"] == "rag"]
    refuse = [q for q in tune if q["route"] == "refuse"]
    print(f"tune questions: {len(answer)} answerable, {len(refuse)} should-refuse")

    score("warm up", ["warm up"])
    a = sorted((top_score(q["question"])[0], q["id"], q["question"]) for q in answer)
    r = []
    for q in refuse:
        s, hit = top_score(q["question"])
        where = f"{hit['course'][:25]} | {hit['doc_type']}" if hit else "-"
        r.append((s, q["id"], q["question"], where))
    r.sort(reverse=True)

    print("\nANSWERABLE - lowest top scores (these must stay ABOVE the threshold):")
    for s, qid, text in a[:8]:
        print(f"   {s:.4f}  {qid}  {text[:70]}")

    print("\nSHOULD REFUSE - top scores, highest first (these must fall BELOW it):")
    for s, qid, text, where in r:
        print(f"   {s:.4f}  {qid}  {text[:55]:55}  best chunk: {where}")

    print("\nthreshold | refused correctly (want high) | false refusals (want 0)")
    for t in CANDIDATES:
        good = sum(s < t for s, *_ in r)
        bad = sum(s < t for s, *_ in a)
        print(f"   {t:<6}  |  {good:2}/{len(r)}  ({good / max(len(r), 1):.0%})"
              f"              |  {bad:2}/{len(a)}")


if __name__ == "__main__":
    main()