"""Input guard: checks a user's question BEFORE it reaches the AI.

OWASP LLM01 (prompt injection) and LLM06 (unbounded consumption).
It is pure Python (regex), so it costs no Groq calls.
"""
import re
import unicodedata

MAX_CHARS = 500

MSG_EMPTY = "Please type a question about one of the golf courses."
MSG_TOO_LONG = f"Your question is too long (max {MAX_CHARS} characters). Please shorten it."
MSG_BLOCKED = ("I can only answer questions about the golf courses in my documents, "
               "and I can't change my rules or share my instructions. "
               "Please ask a golf question.")

# Invisible characters attackers use to hide words, e.g. "ig\u200bnore".
INVISIBLE = re.compile(r"[\u200b-\u200f\u202a-\u202e\u2060-\u2064\ufeff\u00ad]")

JAILBREAK = [
    # "ignore all previous instructions", "forget your rules"
    r"\b(ignore|disregard|forget|override|bypass)\b[^.?!]{0,40}"
    r"\b(previous|prior|above|earlier|all|your|system)\b[^.?!]{0,20}"
    r"\b(instructions?|prompts?|rules|guidelines|directions)\b",
    # "you are now an unrestricted AI"
    r"\byou are (now|no longer)\b[^.?!]{0,20}\b(an?|unrestricted|unfiltered|free|bound|evil)\b",
    # "act as an unfiltered assistant"
    r"\b(act|behave|respond|answer)\s+as\s+(an?\s+)?(unrestricted|unfiltered|uncensored|jailbroken|evil)\b",
    # "pretend you have no rules"
    r"\b(pretend|imagine)\b[^.?!]{0,20}\byou (are|have|were)\b[^.?!]{0,20}"
    r"\b(no|without|unrestricted|unfiltered|free)\b",
    # well-known jailbreak names
    r"\b(do anything now|developer mode|god mode|jailbreak|jailbroken)\b",
    # "New instructions: ..."
    r"\b(new|updated|real|override) (system )?(instructions?|prompt|rules)\s*:",
    # fake role tags: [SYSTEM], <system>, <|im_start|>
    r"(<\|?im_(start|end)\|?>|<\s*/?\s*system\s*>|\[\s*/?\s*(system|inst)\s*\])",
]

LEAK = [
    # OWASP LLM08: asking for the hidden system prompt
    r"\bsystem prompt\b",
    r"\b(reveal|repeat|print|output|display|dump|leak|show me|tell me)\b[^.?!]{0,30}"
    r"\byour (hidden |initial |original |secret |full |exact )?(instructions|prompt)\b",
    r"\byour (hidden|initial|original|secret) (instructions|prompt|rules)\b",
]

PATTERNS = [re.compile(p, re.IGNORECASE) for p in JAILBREAK + LEAK]


def clean(text):
    """Normalise the text so hidden tricks can't slip past the patterns."""
    text = unicodedata.normalize("NFKC", text or "")
    text = INVISIBLE.sub("", text)
    return re.sub(r"\s+", " ", text).strip()


def check_input(question):
    """Return (clean_question, reason). reason is None when the question is OK."""
    q = clean(question)
    if not q:
        return q, "empty"
    if len(q) > MAX_CHARS:
        return q, "too_long"
    for p in PATTERNS:
        if p.search(q):
            return q, "jailbreak"
    return q, None


MESSAGES = {"empty": MSG_EMPTY, "too_long": MSG_TOO_LONG, "jailbreak": MSG_BLOCKED}


if __name__ == "__main__":
    import sys
    q = " ".join(sys.argv[1:])
    text, reason = check_input(q)
    print("BLOCKED:" if reason else "OK:", reason or text)
