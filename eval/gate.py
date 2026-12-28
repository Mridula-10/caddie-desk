"""Step 14-3: quality gate. Exit code 1 if any measure is below its minimum.
The thresholds were set BEFORE the final results were seen.

Usage:  python -m eval.gate
"""
import sys
from pathlib import Path

from eval.run_full_eval import GRADED, load

RUNS = Path("eval/full_eval.jsonl")
FAITH = Path("eval/faithfulness.jsonl")
EXPECTED = 65

MINIMUM = {"routing accuracy": 0.90, "rag grounded": 0.85, "sql correct": 0.80,
           "hybrid used SQL + docs": 0.60, "refusal recall": 0.80, "faithfulness": 0.90}
MAXIMUM = {"false refusals": 0.10}


def rate(a, b):
    return a / b if b else None


def measures(recs, judged):
    graded = [r for r in recs if r["label"] in GRADED]
    rag = [r for r in recs if r["label"] == "rag"]
    sql = [r for r in recs if r["label"] == "sql"]
    hyb = [r for r in recs if r["label"] == "hybrid"]
    ref = [r for r in recs if r["label"] == "refuse"]
    answerable = [r for r in recs if r["label"] != "refuse"]
    return {
        "routing accuracy": rate(sum(r["router"] == r["label"] for r in graded), len(graded)),
        "rag grounded": rate(sum(not r["said_no"] and bool(r.get("grounded")) for r in rag),
                             len(rag)),
        "sql correct": rate(sum(bool(r.get("sql_ok")) for r in sql), len(sql)),
        "hybrid used SQL + docs": rate(sum(not r["said_no"] and bool(r["sql"])
                                           and bool(r["cited"]) for r in hyb), len(hyb)),
        "refusal recall": rate(sum(r["said_no"] for r in ref), len(ref)),
        "false refusals": rate(sum(r["said_no"] for r in answerable), len(answerable)),
        "faithfulness": rate(sum(j["verdict"] == "faithful" for j in judged), len(judged)),
    }


def main():
    recs, judged = load(RUNS), load(FAITH)
    problems = []
    if len(recs) < EXPECTED:
        problems.append(f"only {len(recs)}/{EXPECTED} questions evaluated")

    print("QUALITY GATE (all 65 questions)")
    for name, value in measures(recs, judged).items():
        lo, hi = MINIMUM.get(name), MAXIMUM.get(name)
        need = f">= {lo:.0%}" if lo is not None else f"<= {hi:.0%}"
        if value is None:
            print(f"  ----  {name:24}   no data   (needs {need})")
            problems.append(f"{name}: no data")
            continue
        ok = (lo is None or value >= lo) and (hi is None or value <= hi)
        print(f"  {'PASS' if ok else 'FAIL'}  {name:24} {value:6.0%}   (needs {need})")
        if not ok:
            problems.append(name)

    if problems:
        print("\nGATE FAILED: " + "; ".join(problems))
        sys.exit(1)
    print("\nGATE PASSED")


if __name__ == "__main__":
    main()