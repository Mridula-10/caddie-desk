"""Step 4: generate 6 synthetic policy documents per course with the LLM.

Usage:
    python -m src.make_policies 2     # do 2 courses (a test)
    python -m src.make_policies       # do all remaining courses

Safe to stop and re-run: courses that already have 6 documents are skipped.
"""
import hashlib
import re
import sys
import time

from openai import RateLimitError

from src.db import connect
from src.llm import complete

DOC_TYPES = ["rate_card", "booking_policy", "cart_policy",
             "dress_code", "pace_of_play", "local_rules"]

DOC_GUIDE = """\
rate_card: weekday and weekend green fees in USD, twilight rate and the time it starts, replay rate, senior and junior rates, cart fee if charged separately.
booking_policy: how many days ahead tee times can be booked, deposit, cancellation window in hours, no-show fee per player, group bookings.
cart_policy: whether a cart is included or extra, whether walking is allowed and when, cart-path-only rules, minimum age to drive a cart.
dress_code: shirts (collared or not), denim, shorts length, shoes and metal spikes, hats.
pace_of_play: expected round time in hours and minutes, marshal policy, ready golf, what happens to slow groups.
local_rules: out of bounds, preferred lies, cart path relief, any course-specific ground rules."""

# Deliberate hard cases for the test set (see data/planted_cases.md).
# Key = lowercase text that appears in the course name.
PLANTS = {
    "badlands golf club": "The rate_card must NOT mention any twilight rate at all.",
    "casablanca resort": "In local_rules, refer to the course once as 'our 9-hole layout'.",
    "coyote run eldorado valley": "In booking_policy, the cancellation window is exactly 24 hours.",
    "desert hawk coyote run": "In booking_policy, the cancellation window is exactly 48 hours.",
    "desert hawk eldorado valley": "In booking_policy, the cancellation window is exactly 72 hours.",
}

SYSTEM = ("You write realistic, specific policy documents for real golf clubs. "
          "Use concrete numbers (prices in USD, times, hours, fees). "
          "Never mention that you are an AI or that the text is generated.")


def get_facts(cur, course_id):
    cur.execute("""SELECT name, city, state, holes, par, course_type, year_built,
                          amenities, web_description, green_fee_note
                   FROM course WHERE course_id = %s""", (course_id,))
    (name, city, state, holes, par, ctype, year, amen, desc, fee) = cur.fetchone()
    cur.execute("""SELECT tee_name, gender, yardage FROM tee_set
                   WHERE course_id = %s ORDER BY yardage DESC NULLS LAST LIMIT 6""", (course_id,))
    tees = ", ".join(f"{t} ({g}, {y} yds)" for t, g, y in cur.fetchall())
    cur.execute("""SELECT month, avg_high_f, avg_low_f FROM climate_norm
                   WHERE course_id = %s AND month IN (1, 7) ORDER BY month""", (course_id,))
    clim = "; ".join(f"{'January' if m == 1 else 'July'}: high {h}F, low {l}F"
                     for m, h, l in cur.fetchall())
    facts = f"""Course: {name}
Location: {city}, {state}
Holes: {holes}, par {par}
Type: {ctype}
Year built: {year}
Tees: {tees}
Climate: {clim}
Amenities: {', '.join(amen) if amen else 'unknown'}
Club's own description: {desc or 'none'}
Green fee note from the club: {fee or 'none'}"""
    return name, facts


def build_prompt(name, facts):
    extra = [rule for key, rule in PLANTS.items() if key in name.lower()]
    extra_text = "\nSpecial requirements:\n- " + "\n- ".join(extra) if extra else ""
    return f"""Write the six policy documents for this golf course, consistent with these facts:

{facts}

The six documents and what each must contain:
{DOC_GUIDE}
{extra_text}

Format rules:
- Start each document with a marker line exactly like: <<<DOC rate_card>>>
- Use the six doc types above, in that order, each exactly once.
- After the marker, write markdown: a '# ' title, then '## ' section headings.
- 250 to 400 words per document. Plain markdown, no code fences."""


def split_docs(text):
    text = re.sub(r"```(?:markdown|md)?", "", text)          # strip code fences
    parts = re.split(r"<<<DOC\s+([a-z_]+)\s*>>>", text)
    docs = {parts[i].strip(): parts[i + 1].strip() for i in range(1, len(parts) - 1, 2)}
    missing = [d for d in DOC_TYPES if len(docs.get(d, "")) < 300]
    return docs, missing


def generate(name, facts):
    """Call the LLM; retry once on a bad format, wait and retry on rate limits."""
    prompt = build_prompt(name, facts)
    for attempt in range(3):
        try:
            text = complete(SYSTEM, prompt, temperature=0.7, max_tokens=8000)
        except RateLimitError:
            print("    rate-limited, waiting 60 s ...")
            time.sleep(60)
            continue
        docs, missing = split_docs(text)
        if not missing:
            return docs
        print(f"    bad format (missing {missing}), retrying ...")
    return None


def save_docs(cur, course_id, name, docs):
    for doc_type in DOC_TYPES:
        raw = docs[doc_type]
        first = raw.splitlines()[0]
        title = first[2:].strip() if first.startswith("# ") else f"{name} - {doc_type}"
        cur.execute("""
            INSERT INTO document (course_id, doc_type, title, source_url, origin,
                                  content_hash, raw_text)
            VALUES (%s, %s, %s, %s, 'synthetic', %s, %s)
            ON CONFLICT (course_id, doc_type, source_url) DO NOTHING
        """, (course_id, doc_type, title, f"synthetic://{course_id}/{doc_type}",
              hashlib.sha256(raw.encode()).hexdigest(), raw))


def main():
    limit = int(sys.argv[1]) if len(sys.argv) > 1 else None
    done = 0
    with connect() as conn, conn.cursor() as cur:
        cur.execute("SELECT course_id FROM course ORDER BY name")
        ids = [r[0] for r in cur.fetchall()]
        for cid in ids:
            if limit is not None and done >= limit:
                break
            cur.execute("SELECT count(*) FROM document WHERE course_id = %s AND origin = 'synthetic'", (cid,))
            if cur.fetchone()[0] >= len(DOC_TYPES):
                continue                                    # already done: skip
            name, facts = get_facts(cur, cid)
            print(f"  generating: {name}")
            docs = generate(name, facts)
            if docs is None:
                print("    FAILED after retries - stopping. Re-run later to resume.")
                break
            save_docs(cur, cid, name, docs)
            conn.commit()                                   # save progress per course
            done += 1
            time.sleep(3)                                   # stay well under 30 requests/min
    print(f"\nGenerated documents for {done} course(s) this run.")


if __name__ == "__main__":
    main()