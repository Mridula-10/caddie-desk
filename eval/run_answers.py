"""Step 12-4: run the full answer pipeline on the TUNE questions and measure refusals.

- should-refuse questions: did it refuse?            (want 7/7)
- answerable questions:    did it answer?            (false refusals: want 0)
                           did it cite a gold chunk?  (the answer is grounded in the right place)

Usage:  python -m eval.run_answers
"""
import json
import re
from collections import Counter
from pathlib import Path

from eval.run_eval import relevant_ids
from src.answer import answer
from src.db import connect
from src.embed import embed_query
from src.rerank import score

GOLDEN = Path("eval/golden.jsonl")
SOFT = re.compile(r"(don't|doesn't|do not|does not) list|not listed|not mention", re.I)


def main():
    rows = [json.loads(l) for l in GOLDEN.read_text(encoding="utf-8").splitlines() if l.strip()]
    qs = [q for q in rows if q["split"] == "tune" and q["route"] in ("rag", "refuse")]

    embed_query("warm up")
    score("warm up", ["warm up"])
    results = []
    with connect() as conn, conn.cursor() as cur:
        for q in qs:
            r = answer(q["question"])
            soft = (not r["refused"]) and bool(SOFT.search(r["answer"] or ""))
            said_no = r["refused"] or soft
            gold = None
            if q["route"] == "rag":
                rel = relevant_ids(cur, q["gold"])
                gold = bool(rel & {s["chunk_id"] for s in r["sources"]})
            results.append((q, r, said_no, soft, gold))
            how = r["layer"] or ("soft" if soft else "")
            print(f"  {q['id']:4} {q['route']:6} {'REFUSED' if said_no else 'answered':8} "
                  f"{how:6} {r['ms'].get('total', 0):6} ms  {q['question'][:55]}", flush=True)

    refuse = [x for x in results if x[0]["route"] == "refuse"]
    ans = [x for x in results if x[0]["route"] == "rag"]
    refused_ok = [x for x in refuse if x[2]]
    false_ref = [x for x in ans if x[2]]
    answered = [x for x in ans if not x[2]]
    grounded = [x for x in answered if x[4]]

    print(f"\nshould-refuse refused:      {len(refused_ok)}/{len(refuse)}")
    print(f"answerable answered:        {len(answered)}/{len(ans)}   "
          f"(false refusals: {len(false_ref)})")
    print(f"answered citing a gold chunk: {len(grounded)}/{len(answered)}")
    print(f"refusals by layer: {dict(Counter(x[1]['layer'] or 'soft' for x in results if x[2]))}")

    print("\nMISSED REFUSALS (answered, but should have refused):")
    for q, r, *_ in [x for x in refuse if not x[2]]:
        print(f"  {q['id']}: {q['question']}\n     -> {r['answer']}")
    print("\nFALSE REFUSALS (refused, but the answer exists):")
    for q, r, *_ in false_ref:
        print(f"  {q['id']}: {q['question']}\n     -> layer {r['layer'] or 'soft'}: {r['reason']}")
    print("\nANSWERED WITHOUT CITING A GOLD CHUNK (check by hand):")
    for q, r, *_ in [x for x in answered if not x[4]]:
        print(f"  {q['id']}: {q['question']}\n     -> {r['answer']}")


if __name__ == "__main__":
    main()