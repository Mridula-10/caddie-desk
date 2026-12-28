"""Step 14-1: run ALL golden questions (tune + holdout) through the full pipeline (ask)
and save one record per question to eval/full_eval.jsonl.

Resumable: questions already saved are skipped, and a rate limit stops the run cleanly
(run the same command later to continue).

Usage:
    python -m eval.run_full_eval            # run (or continue), then print the report
    python -m eval.run_full_eval --report   # only print the report from saved records
    python -m eval.run_full_eval --fresh    # delete saved records and start over
"""
import argparse
import json
import re
from pathlib import Path

from openai import RateLimitError

from eval.run_eval import relevant_ids
from eval.run_sql_eval import rows_match
from src.ask import ask
from src.db import connect
from src.embed import embed_query
from src.rerank import score
from src.sql_guard import run_sql
from src.text_to_sql import format_rows

GOLDEN = Path("eval/golden.jsonl")
OUT = Path("eval/full_eval.jsonl")
SOFT = re.compile(r"(don't|doesn't|do not|does not) list|not listed|not mention", re.I)
GRADED = ("sql", "rag", "hybrid")


def load(path):
    if not path.exists():
        return []
    return [json.loads(l) for l in path.read_text(encoding="utf-8").splitlines() if l.strip()]


def make_record(q, r, cur):
    said_no = r["refused"] or bool(SOFT.search(r.get("answer") or ""))
    rec = {"id": q["id"], "split": q["split"], "label": q["route"], "question": q["question"],
           "router": r.get("router_choice"), "route": r["route"], "refused": r["refused"],
           "said_no": said_no, "layer": r.get("layer"), "reason": r.get("reason"),
           "answer": r["answer"], "sql": r.get("sql"),
           "sql_cited": bool(r.get("sql_cited")) or (r["route"] == "sql" and not r["refused"]),
           "cited": [{"n": s["n"], "chunk_id": s["chunk_id"], "course": s["course"],
                      "doc_type": s["doc_type"], "text": s["text"]}
                     for s in r.get("sources", [])],
           "ms": r["ms"].get("all") or r["ms"].get("total")}

    if q["route"] == "rag":                     # cited the right document?
        rel = relevant_ids(cur, q["gold"])
        rec["grounded"] = bool(rel & {c["chunk_id"] for c in rec["cited"]})

    if q["route"] == "sql":                     # database result correct?
        ok = False
        if r["route"] == "sql" and not r["refused"]:
            _, _, gold_rows = run_sql(q["answer_sql"])
            ok = rows_match(gold_rows, r.get("rows") or [])
        rec["sql_ok"] = ok

    rec["sql_rows"] = None                      # kept for the faithfulness judge (14-2)
    if rec["sql"]:
        try:
            _, cols, rows = run_sql(rec["sql"])
            rec["sql_rows"] = format_rows(cols, rows[:20])
        except Exception:
            pass
    return rec


def is_failure(r):
    """Return a short reason if this record counts as a failure, else None."""
    if r["label"] in GRADED and r["router"] and r["router"] != r["label"]:
        route_note = f" (routed {r['router']})"
    else:
        route_note = ""
    if r["label"] == "refuse":
        return None if r["said_no"] else "answered a should-refuse question" + route_note
    if r["said_no"]:
        return f"false refusal: {r['layer'] or 'soft'} - {r['reason']}" + route_note
    if r["label"] == "rag" and not r.get("grounded"):
        return "answered, but did not cite a gold chunk" + route_note
    if r["label"] == "sql" and not r.get("sql_ok"):
        return "database result does not match the gold answer" + route_note
    if r["label"] == "hybrid" and not (r["sql"] and r["cited"]):
        return "hybrid answer did not use both the database and a document" + route_note
    return None


def pct(a, b):
    return f"{a}/{b} ({a / b:.0%})" if b else "-"


def report(recs):
    for name, keep in (("TUNE", "tune"), ("HOLDOUT", "holdout"), ("ALL", None)):
        rs = [r for r in recs if keep is None or r["split"] == keep]
        if not rs:
            continue
        graded = [r for r in rs if r["label"] in GRADED]
        rag = [r for r in rs if r["label"] == "rag"]
        rag_ans = [r for r in rag if not r["said_no"]]
        sql = [r for r in rs if r["label"] == "sql"]
        hyb = [r for r in rs if r["label"] == "hybrid"]
        ref = [r for r in rs if r["label"] == "refuse"]
        answerable = [r for r in rs if r["label"] != "refuse"]
        ms = sorted(r["ms"] for r in rs if r["ms"])
        p50 = ms[len(ms) // 2] if ms else 0
        p95 = ms[max(0, round(0.95 * len(ms)) - 1)] if ms else 0

        print(f"\n===== {name}: {len(rs)} questions =====")
        print(f"  routing accuracy          {pct(sum(r['router'] == r['label'] for r in graded), len(graded))}")
        print(f"  rag answered              {pct(len(rag_ans), len(rag))}")
        print(f"  rag grounded (gold cited) {pct(sum(bool(r.get('grounded')) for r in rag_ans), len(rag_ans))}")
        print(f"  sql correct               {pct(sum(bool(r.get('sql_ok')) for r in sql), len(sql))}")
        print(f"  hybrid used SQL + docs    {pct(sum(not r['said_no'] and bool(r['sql']) and bool(r['cited']) for r in hyb), len(hyb))}")
        print(f"  refusal recall            {pct(sum(r['said_no'] for r in ref), len(ref))}")
        print(f"  false refusals            {pct(sum(r['said_no'] for r in answerable), len(answerable))}")
        print(f"  latency p50 / p95         {p50} / {p95} ms")

    print("\nFAILURES:")
    for r in recs:
        why = is_failure(r)
        if why:
            print(f"  {r['id']:4} [{r['split']:7}] {why}")
            print(f"       Q: {r['question']}")
            print(f"       A: {(r['answer'] or '')[:160]}")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--report", action="store_true", help="only print the report")
    ap.add_argument("--fresh", action="store_true", help="start over")
    args = ap.parse_args()

    if args.fresh and OUT.exists():
        OUT.unlink()
    if not args.report:
        questions = load(GOLDEN)
        done = {r["id"] for r in load(OUT)}
        todo = [q for q in questions if q["id"] not in done]
        print(f"{len(done)} already done, {len(todo)} to go")
        if todo:
            embed_query("warm up")
            score("warm up", ["warm up"])
        with connect() as conn, conn.cursor() as cur, OUT.open("a", encoding="utf-8") as f:
            for q in todo:
                try:
                    r = ask(q["question"], log=False)
                except RateLimitError as e:
                    print("\nRATE LIMIT reached - progress is saved. "
                          "Run the same command later to continue.")
                    print(f"Groq says: {str(e)[:300]}")
                    break
                rec = make_record(q, r, cur)
                f.write(json.dumps(rec, default=str) + "\n")
                f.flush()
                status = "REFUSED" if rec["said_no"] else "answered"
                print(f"  {q['id']:4} {q['split']:7} {q['route']:6} -> {rec['route']:8} "
                      f"{status:8} {rec['ms']:6} ms", flush=True)
    report(load(OUT))


if __name__ == "__main__":
    main()