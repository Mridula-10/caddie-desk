"""Tests for PII masking (OWASP LLM02). No database or AI needed.

Run:  python -m pytest tests/test_pii.py -v
"""
import pytest

from src.pii import mask_pii

PII = [
    ("Email me at ana.lopez+golf@gmail.com please", "EMAIL"),
    ("My number is 98765 43210", "PHONE"),
    ("Call +91 9876543210 for the booking", "PHONE"),
    ("US phone (702) 555-1234", "PHONE"),
    ("or 702-555-1234 after 5pm", "PHONE"),
    ("Card 4111 1111 1111 1111 exp 09/28", "CARD"),
    ("card 5500-0000-0000-0004", "CARD"),
    ("SSN 123-45-6789", "ID"),
    ("Aadhaar 2345 6789 0123", "ID"),
]

GOLF = [
    "What is the cart fee at Aliante Golf Club? Is it $25?",
    "How long is the back tee, 6,512 yards or 7,048 yards?",
    "Is the slope rating 131 and course rating 72.4 at Apple Valley?",
    "Tee times from 7:00 AM to 3:30 PM on 12/27/2026?",
    "Which courses opened between 1995 and 2005?",
    "Is there a 10% military discount at Ancala?",
    "Par 72, 18 holes, 4 tee boxes: which course is this?",
]


@pytest.mark.parametrize("text,label", PII)
def test_pii_is_masked(text, label):
    masked, counts = mask_pii(text)
    assert f"[{label}]" in masked, masked
    assert counts.get(label) == 1


@pytest.mark.parametrize("text", GOLF)
def test_golf_numbers_are_kept(text):
    masked, counts = mask_pii(text)
    assert masked == text and counts == {}, masked


def test_random_long_number_is_not_a_card():
    # 16 digits that fail the Luhn checksum are left alone (not a real card)
    masked, counts = mask_pii("Order 1234 5678 9012 3456")
    assert "CARD" not in counts


def test_several_kinds_at_once():
    masked, counts = mask_pii("I'm ana@x.com, phone 98765 43210, card 4111111111111111")
    assert masked == "I'm [EMAIL], phone [PHONE], card [CARD]"
    assert counts == {"EMAIL": 1, "PHONE": 1, "CARD": 1}
