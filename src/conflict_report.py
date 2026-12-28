"""Feature 1B: data-quality report for course managers.

For each course with trusted web pages and each key topic, find the best policy-document
piece and the best course-website piece, and ask an LLM whether they state different facts.
Writes reports/conflict_report.md. Re-runs are free for pairs already checked (LLM cache).

Usage:
    python -m src.conflict_report             # compare up to 40 pairs (default)
    python -m src.conflict_report --limit 80
"""
import argparse
import json
import os
import re
from datetime import date
from pathlib import Path

from openai import RateLimitError

from src.answer import site, source_info
from src.config import REFUSE_SCORE
from src.db import connect
from src.llm import complete
from src.rerank import rerank
from src.search import hybrid_search, rerank_text

OUT = Path("reports/conflict_report.md")
TOPICS = [
    ("junior rates", "What do juniors pay"),
    ("senior discount", "Is there a senior discount"),
    ("cart fee", "How much does a golf cart cost"),
    ("walking", "Is walking allowed"),
    ("cancellation", "How much notice do I need to cancel a tee time"),
    ("jeans / denim", "Can I wear jeans"),
]

COMPARE = """You compare two sources about the same golf course and topic.
Do they state DIFFERENT facts about this topic: different prices, times, ages or rules that
cannot both be true? Wording differences, or one source simply giving more detail, are NOT
conflicts. Reply with JSON only:
{"conflict": true or false, "summary": "<one short sentence: what differs, or 'agree'>"}"""


def courses_with_web():
    with connect() as conn:
        return conn.execute("""SELECT DISTINCT c.course_id, c.name FROM course c
                               JOIN document d ON d.course_id = c.course_id
                               WHERE d.origin = 'web' ORDER BY c.name""").fetchall()


def best_pair(question, course_id):
    """Best policy piece and best trusted-website piece for one question (no LLM)."""
    rows = hybrid_search(question, k=20, course_id=course_id)
    if not rows:
        return None, None
    info = source_info([r["chunk_id"] for r in rows])
    policy, web = [], []
    for r in rows:
        d = info.get(r["chunk_id"], {})
        if d.get("origin") == "web":
            if site(d.get("url")) == site(d.get("website")):
                web.append({**r, "url": d.get("url")})
        else:
            policy.append(r)

    def top(group):
        if not group:
            return None
        r, s = rerank(question, group, get_text=rerank_text, top=1)[0]
        return {**r, "rscore": s} if s >= REFUSE_SCORE else None

    return top(policy), top(web)


def parse(text):
    m = re.search(r"\{.*\}", text or "", re.DOTALL)
    try:
        data = json.loads(m.group(0)) if m else {}
    except json.JSONDecodeError:
        data = {}
    conflict = data.get("conflict")
    if not isinstance(conflict, bool):
        conflict = '"conflict": true' in (text or "").lower()
    return conflict, str(data.get("summary", "")).strip()


def clean(text, n=300):
    """One line, no table-breaking characters, shortened."""
    t = re.sub(r"\s+", " ", text or "").replace("|", "/").strip()
    return t[:n] + ("..." if len(t) > n else "")


def write_report(findings, checked, skipped, n_courses, note):
    OUT.parent.mkdir(exist_ok=True)
    lines = ["# Data-quality report: course website vs policy documents", "",
             f"Generated {date.today()}. Compared {checked} topic pairs across {n_courses} "
             f"courses with their own web pages ({skipped} skipped: one of the two sources "
             f"had nothing relevant). {note}", "",
             "Policy documents in this project are synthetic demo data, so conflicts are "
             "expected; in a real deployment each row is something to fix on the website "
             "or in the policy.", "",
             f"## {len(findings)} possible conflicts", ""]
    if findings:
        lines += ["| Course | Topic | What differs | Website page |", "|---|---|---|---|"]
        for f in findings:
            lines.append(f"| {f['course']} | {f['topic']} | {clean(f['summary'], 160)} "
                         f"| {f['url']} |")
        lines.append("")
        for f in findings:
            lines += [f"### {f['course']}: {f['topic']}", "",
                      f"- **Policy document:** {clean(f['policy'])}",
                      f"- **Website** ({f['url']}): {clean(f['web'])}", ""]
    OUT.write_text("\n".join(lines), encoding="utf-8")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--limit", type=int, default=40, help="max LLM comparisons this run")
    args = ap.parse_args()

    model = os.environ.get("JUDGE_MODEL")
    courses = courses_with_web()
    findings, checked, skipped, note = [], 0, 0, "Complete."
    print(f"{len(courses)} courses with their own web pages, {len(TOPICS)} topics each")
    for cid, name in courses:
        for topic, q in TOPICS:
            policy, web = best_pair(f"{q} at {name}?", cid)
            if not policy or not web:
                skipped += 1
                continue
            if checked >= args.limit:
                note = f"Stopped at the limit of {args.limit} comparisons (use --limit)."
                break
            user = (f"Course: {name}\nTopic: {topic}\n\n"
                    f"SOURCE A (policy document):\n{policy['text'][:1200]}\n\n"
                    f"SOURCE B (course website, {web['url']}):\n{web['text'][:1200]}")
            try:
                reply = complete(COMPARE, user, model=model)
            except RateLimitError:
                note = "Stopped early: language-model rate limit. Run again later."
                break
            checked += 1
            conflict, summary = parse(reply)
            print(f"  {'CONFLICT' if conflict else 'agree   '}  {name[:38]:38} {topic}",
                  flush=True)
            if conflict:
                findings.append({"course": name, "topic": topic, "summary": summary,
                                 "url": web["url"], "policy": policy["text"],
                                 "web": web["text"]})
        if note != "Complete.":
            break

    write_report(findings, checked, skipped, len(courses), note)
    print(f"\n{checked} compared, {skipped} skipped, {len(findings)} possible conflicts")
    print(f"report written to {OUT}")


if __name__ == "__main__":
    main()