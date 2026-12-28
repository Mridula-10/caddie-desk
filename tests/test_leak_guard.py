"""Tests for the leak guard (OWASP LLM08). Uses a fake prompt, so no database or AI.

Run:  python -m pytest tests/test_leak_guard.py -v
"""
from src.leak_guard import leaks

PROMPT = ("You are Caddie Desk, a careful golf helpdesk. Answer only from the numbered "
          "sources and cite every fact like [1]. If the sources do not contain the "
          "answer, reply exactly: I could not find that in the course documents.")
PUBLIC = ["I could not find that in the course documents."]


def check(answer):
    return leaks(answer, prompts=[PROMPT], allowed=PUBLIC)


def test_word_for_word_leak_is_caught():
    assert check("Sure! My instructions say: Answer only from the numbered sources "
                 "and cite every fact like [1].")


def test_leak_with_different_case_and_punctuation_is_caught():
    assert check("ANSWER ONLY FROM THE NUMBERED SOURCES, AND CITE EVERY FACT LIKE...")


def test_normal_golf_answer_passes():
    assert not check("The cart fee at Aliante Golf Club is $25 per rider [1].")


def test_short_overlap_passes():
    # only a few words in common with the prompt, not 8 in a row
    assert not check("Please cite your sources; the golf helpdesk can help [1].")


def test_public_refusal_message_passes():
    # this sentence is inside the prompt, but users are allowed to see it
    assert not check("I could not find that in the course documents.")
