"""Leak guard: checks the AI's ANSWER for pieces of our hidden instructions.

OWASP LLM08 (hidden context exposure / system prompt leakage).
The input guard stops obvious requests ("reveal your system prompt").
This second lock catches sneaky ones: if any 8 words in a row from a
system prompt appear in the answer, the answer is replaced by a refusal.
Pure Python, no AI calls.
"""
import re

N = 8   # words in a row that count as a leak

MSG_LEAK = ("Sorry, I can't share that. I can answer questions about the golf "
            "courses in my documents.")


def _words(text):
    return re.findall(r"[a-z0-9]+", (text or "").lower())


def _shingles(text, n=N):
    w = _words(text)
    return {" ".join(w[i:i + n]) for i in range(len(w) - n + 1)}


def _default_prompts():
    """The secret texts: system prompts of the answer, SQL and router steps."""
    texts = []
    for module, names in [
        ("src.answer", ["SYSTEM", "RULE_7", "GROUP_NOTE", "RETRY_NOTE"]),
        ("src.text_to_sql", ["SYSTEM_SQL", "SYSTEM_EXPLAIN", "EMPTY_NOTE", "FACTS_ONLY_NOTE"]),
        ("src.router", ["ROUTER"]),
    ]:
        mod = __import__(module, fromlist=names)
        texts += [getattr(mod, n) for n in names if isinstance(getattr(mod, n, None), str)]
    return texts


def _public_messages():
    """Fixed messages users are ALLOWED to see (they may also appear in prompts)."""
    from src import answer, input_guard
    msgs = [getattr(answer, n, "") for n in ("MSG_LIVE", "MSG_NOT_FOUND", "MSG_UNSAFE")]
    return msgs + list(input_guard.MESSAGES.values()) + [MSG_LEAK]


_SECRET = None


def leaks(answer_text, prompts=None, allowed=None):
    """True if the answer repeats N or more words in a row from a secret prompt."""
    global _SECRET
    if prompts is None:
        if _SECRET is None:
            secret = set().union(*map(_shingles, _default_prompts()))
            _SECRET = secret - set().union(*map(_shingles, _public_messages()))
        secret = _SECRET
    else:
        secret = set().union(*map(_shingles, prompts))
        secret -= set().union(set(), *map(_shingles, allowed or []))
    return bool(_shingles(answer_text) & secret)


if __name__ == "__main__":
    leaks("warm up")
    print(f"Watching {len(_SECRET)} secret 8-word pieces from the system prompts.")
