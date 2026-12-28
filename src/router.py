"""Step 13-4: decide where a question should go: sql, rag or hybrid."""
import re
import time

from src.llm import complete

ROUTER = """Classify a golf helpdesk question. Reply with exactly one word: sql, rag or hybrid.

sql    = answered from the course FACTS database: par, holes, hole lengths, yardage,
         slope, course rating, tee sets, city/state, year built, monthly climate averages;
         also counting, ranking or comparing courses by those facts.
rag    = answered from POLICY text: green fees and rates, discounts, booking and
         cancellation, carts and walking rules, dress code, pace of play, course rules,
         facilities and services.
hybrid = needs BOTH a policy fact and a database fact.

Examples (made-up course):
"How long is the 3rd hole at Pine Ridge?" -> sql
"Which Pine Ridge tee set has the lowest course rating?" -> sql
"Can I bring my dog to Pine Ridge?" -> rag
"What is the senior rate at Pine Ridge?" -> rag
"What is the par at Pine Ridge and do they allow walking?" -> hybrid"""


def route_question(question):
    """Returns (route, milliseconds)."""
    t = time.perf_counter()
    text = (complete(ROUTER, f"Question: {question}") or "").lower()
    m = re.search(r"\b(hybrid|sql|rag)\b", text)
    return (m.group(1) if m else "rag"), round((time.perf_counter() - t) * 1000)