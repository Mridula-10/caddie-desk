"""Step 13-4: the front door. Route each question to SQL, documents (RAG) or both.

Security: every question first passes the input guard (OWASP LLM01/LLM06/LLM08),
and every answer passes the leak guard (OWASP LLM08) before it is returned.

Usage:  python -m src.ask Which Arizona course has the highest slope rating
"""
import sys
import time

from src import budget
from src.answer import LIVE, answer
from src.input_guard import MESSAGES, check_input
from src.leak_guard import MSG_LEAK, leaks
from src.router import route_question
from src.runlog import log_run
from src.text_to_sql import SYSTEM_EXPLAIN, SYSTEM_SQL, answer_sql, ask_sql


def blocked(question, reason, t0, log=True, layer="input", message=None):
    """Answer for a question stopped by a guard before any AI call is made."""
    ms = round((time.perf_counter() - t0) * 1000)
    r = {"question": question, "route": "blocked", "sql": None,
         "columns": [], "rows": [], "answer": message or MESSAGES[reason],
         "refused": True, "layer": layer, "reason": reason, "course": None,
         "top_score": None, "sources": [], "retrieved": [], "dropped": [],
         "ms": {"total": ms, "all": ms}, "router_choice": "blocked"}
    if log:
        try:
            r["run_id"] = log_run(r, "input_guard")
        except Exception as e:
            print(f"(warning: could not write run_log: {e})")
    return r


def ask(question, log=True):
    t0 = time.perf_counter()

    question, reason = check_input(question)        # layer 0: the input guard
    if reason:
        return blocked(question, reason, t0, log=log)

    if LIVE.search(question):
        return answer(question, log=log)            # refused by the live layer (and logged)

    if not budget.take():                           # daily budget (OWASP LLM06)
        return blocked(question, "daily limit reached", t0, log=log,
                       layer="budget", message=budget.MSG_BUDGET)

    route, route_ms = route_question(question)

    if route == "hybrid":
        r = answer(question, log=log, sql_result=ask_sql(question, facts_only=True),
                   route="hybrid")
    elif route == "sql":
        s = answer_sql(question)
        if s["refused"]:                            # e.g. NO_SQL: router was wrong -> documents
            r = answer(question, log=log, route="sql->rag")
        else:
            r = {"question": question, "route": "sql", "sql": s["sql"],
                 "columns": s["columns"], "rows": s["rows"], "answer": s["answer"],
                 "refused": False, "layer": None, "reason": None, "course": None,
                 "top_score": None, "sources": [], "retrieved": [], "dropped": [],
                 "ms": {"total": s["ms"]}}
            if log:
                try:
                    r["run_id"] = log_run(r, SYSTEM_SQL + SYSTEM_EXPLAIN)
                except Exception as e:
                    print(f"(warning: could not write run_log: {e})")
    else:
        r = answer(question, log=log)

    if leaks(r["answer"]):                          # last layer: the leak guard
        r.update(answer=MSG_LEAK, refused=True, layer="leak", sources=[],
                 reason="answer repeated hidden instructions", leak_blocked=True)

    r["router_choice"] = route
    r["ms"]["router"] = route_ms
    r["ms"]["all"] = round((time.perf_counter() - t0) * 1000)
    return r


if __name__ == "__main__":
    q = " ".join(sys.argv[1:])
    r = ask(q)
    print(f"\nQ: {q}")
    print(f"router: {r.get('router_choice', '-')}   final route: {r['route']}   "
          f"refused: {r['refused']}" + (f" ({r['layer']})" if r["layer"] else ""))
    print(f"\n{r['answer']}\n")
    if r.get("sql"):
        print(f"  [SQL] {r['sql']}")
    for s in r["sources"]:
        where = s["url"] if s["origin"] == "web" else "policy document"
        print(f"  [{s['n']}] {s['course']} | {s['doc_type']} | {s['heading']} | {where}")
    print(f"\ntimings (ms): {r['ms']}")
