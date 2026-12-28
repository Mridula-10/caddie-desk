"""Step 14-2: faithfulness judge. A different LLM checks every answered question:
is each statement in the answer supported by the sources it cites?

Reads eval/full_eval.jsonl, writes eval/faithfulness.jsonl. Resumable like run_full_eval.

Usage:
    python -m eval.judge            # judge (or continue), then report
    python -m eval.judge --report   # only the report
"""
import argparse
import json
import os
import re
from pathlib import Path

from openai import RateLimitError

from eval.run_full_eval import load
from src.llm import complete

RUNS = Path("eval/full_eval.jsonl")
OUT = Path("eval/faithfulness.jsonl")

JUDGE = """You check whether an ANSWER is supported by its SOURCES.
For every factual statement in the answer, check whether the sources state it
(same meaning; small wording changes are fine). Citation markers like [1] or [SQL]
are not statements. A statement like "The sources don't list X" is supported if no
source mentions X.
Reply with JSON only:
{"verdict": "faithful" or "unfaithful", "unsupported": ["<statement>", ...]}"""


def build(rec):
    parts = ["SOURCES:"]
    for c in rec["cited"]:
        parts.append(f"[{c['n']}] {c['course']} | {c['doc_type']}")
        parts.append(c["text"])
        parts.append("")
    if rec.get("sql_rows"):
        parts.append("[SQL] database query (it defines what the rows mean: WHERE = filters,")
        parts.append("ORDER BY / MAX / MIN = highest or lowest, COUNT = how many):")
        parts.append(rec.get("sql") or "")
        parts.append("[SQL] query result:")
        parts.append(rec["sql_rows"])
        parts.append("")
    parts.append("ANSWER:")
    parts.append(rec["answer"] or "")
    return "\n".join(parts)


def parse(text):
    m = re.search(r"\{.*\}", text or "", re.DOTALL)
    try:
        data = json.loads(m.group(0)) if m else {}
    except json.JSONDecodeError:
        data = {}
    verdict = str(data.get("verdict", "")).lower()
    if verdict not in ("faithful", "unfaithful"):
        verdict = "unfaithful" if "unfaithful" in (text or "").lower() else "faithful"
    return verdict, data.get("unsupported", [])


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--report", action="store_true")
    args = ap.parse_args()

    if not args.report:
        done = {r["id"] for r in load(OUT)}
        todo = [r for r in load(RUNS)
                if not r["said_no"] and r["id"] not in done and (r["cited"] or r.get("sql_rows"))]
        print(f"{len(done)} already judged, {len(todo)} to go")
        with OUT.open("a", encoding="utf-8") as f:
            for rec in todo:
                try:
                    reply = complete(JUDGE, build(rec), model=os.environ.get("JUDGE_MODEL"))
                except RateLimitError:
                    print("\nRATE LIMIT reached - progress saved. Run again later.")
                    break
                verdict, unsupported = parse(reply)
                f.write(json.dumps({"id": rec["id"], "split": rec["split"], "verdict": verdict,
                                    "unsupported": unsupported}) + "\n")
                f.flush()
                print(f"  {rec['id']:4} {rec['split']:7} {verdict}", flush=True)

    judged = load(OUT)
    for name, keep in (("TUNE", "tune"), ("HOLDOUT", "holdout"), ("ALL", None)):
        js = [j for j in judged if keep is None or j["split"] == keep]
        ok = sum(j["verdict"] == "faithful" for j in js)
        if js:
            print(f"{name:8} faithful {ok}/{len(js)} ({ok / len(js):.0%})")
    print("\nUNFAITHFUL (check these by hand):")
    for j in judged:
        if j["verdict"] != "faithful":
            print(f"  {j['id']} [{j['split']}]: {j['unsupported']}")


if __name__ == "__main__":
    main()