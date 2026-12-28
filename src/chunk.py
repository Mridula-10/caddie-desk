"""Step 5: split each document into chunks of about CHUNK_TOKENS tokens.

Usage:
    python -m src.chunk             # chunk documents that have no chunks yet
    python -m src.chunk --rebuild   # delete ALL chunks and redo (for experiments)
"""
import re
import sys

from transformers import AutoTokenizer

from src.config import CHUNK_OVERLAP, CHUNK_TOKENS, EMBED_MODEL
from src.db import connect

MIN_TOKENS = 40
_tok = AutoTokenizer.from_pretrained(EMBED_MODEL)   # the embedding model's own tokenizer

# LLM text often contains typographic hyphens, dashes and spaces that LOOK normal
# but are different characters. Turn them into plain ASCII so keyword search works.
_CLEAN = {
    **dict.fromkeys(map(ord, "\u2010\u2011\u2012\u2013\u2014\u2015\u2212"), "-"),
    **dict.fromkeys(map(ord, "\u00a0\u202f\u2009\u2007"), " "),
}


def normalize(text):
    return text.translate(_CLEAN)


def count_tokens(text):
    return len(_tok.encode(text, add_special_tokens=False))


def split_sections(markdown):
    """Split at # / ## / ### headings. Returns [(heading_path, body_text)]."""
    sections, path, body = [], {}, []

    def flush():
        text = "\n".join(body).strip()
        if text:
            inner = [path[k] for k in sorted(path) if k > 1]      # skip the '# Title'
            heading = " > ".join(inner) or path.get(1, "Document")
            sections.append((heading, text))
        body.clear()

    for line in markdown.splitlines():
        m = re.match(r"^(#{1,3})\s+(.*)", line)
        if m:
            flush()
            level = len(m.group(1))
            path = {k: v for k, v in path.items() if k < level}
            path[level] = m.group(2).strip().strip("*")
        else:
            body.append(line)
    flush()
    return sections


def split_sentences(text):
    """One piece per sentence; list items and table rows stay whole."""
    pieces = []
    for line in text.splitlines():
        line = line.strip()
        if line:
            pieces.extend(s for s in re.split(r"(?<=[.!?])\s+", line) if s)
    return pieces


def pack(sentences):
    """Add sentences until CHUNK_TOKENS; start the next chunk with ~CHUNK_OVERLAP tokens of overlap."""
    chunks, cur, cur_tok = [], [], 0
    for s in sentences:
        n = count_tokens(s)
        if cur and cur_tok + n > CHUNK_TOKENS:
            chunks.append(cur)
            carry, t = [], 0
            for prev in reversed(cur):
                pt = count_tokens(prev)
                if t + pt > CHUNK_OVERLAP:
                    break
                carry.insert(0, prev)
                t += pt
            cur, cur_tok = carry, t
        cur.append(s)
        cur_tok += n
    if cur:
        chunks.append(cur)
    return ["\n".join(c) for c in chunks]


def chunk_document(raw):
    raw = normalize(raw)
    chunks = []
    for heading, body in split_sections(raw):
        for text in pack(split_sentences(body)):
            # the heading goes INTO the text, so keyword search can see it
            chunks.append([heading, f"{heading}\n{text}"])

        # merge tiny chunks into the previous one, KEEPING both headings (v3)
    merged = []
    for heading, text in chunks:
        if merged and count_tokens(text) < MIN_TOKENS:
            prev = merged[-1]
            if heading not in prev[0]:
                prev[0] = f"{prev[0]} + {heading}"
            prev[1] += "\n" + text
        else:
            merged.append([heading, text])
    # a tiny FIRST chunk has no previous one: merge it into the next
    if len(merged) > 1 and count_tokens(merged[0][1]) < MIN_TOKENS:
        first = merged.pop(0)
        if first[0] not in merged[0][0]:
            merged[0][0] = f"{first[0]} + {merged[0][0]}"
        merged[0][1] = first[1] + "\n" + merged[0][1]
    return [(h, t, count_tokens(t)) for h, t in merged]


def main():
    global CHUNK_TOKENS, CHUNK_OVERLAP
    args = sys.argv[1:]
    rebuild = "--rebuild" in args
    if "--size" in args:
        CHUNK_TOKENS = int(args[args.index("--size") + 1])
    if "--overlap" in args:
        CHUNK_OVERLAP = int(args[args.index("--overlap") + 1])
    with connect() as conn, conn.cursor() as cur:
        if rebuild:
            cur.execute("DELETE FROM chunk")
        cur.execute("""SELECT d.doc_id, d.course_id, c.name, d.doc_type, d.raw_text
                       FROM document d JOIN course c USING (course_id)
                       WHERE NOT EXISTS (SELECT 1 FROM chunk ch WHERE ch.doc_id = d.doc_id)
                       ORDER BY d.doc_id""")
        docs = cur.fetchall()
        total = 0
        for doc_id, course_id, course_name, doc_type, raw in docs:
            for ord_, (heading, text, n) in enumerate(chunk_document(raw)):
                cur.execute("""INSERT INTO chunk (doc_id, course_id, course_name, doc_type, ord,
                                                  heading_path, text, token_count)
                               VALUES (%s,%s,%s,%s,%s,%s,%s,%s)""",
                            (doc_id, course_id, course_name, doc_type, ord_,
                             normalize(heading), text, n))
                total += 1
        conn.commit()
    print(f"chunked {len(docs)} documents into {total} chunks "
          f"(size {CHUNK_TOKENS}, overlap {CHUNK_OVERLAP})")

if __name__ == "__main__":
    main()
