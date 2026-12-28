"""PII masking: hide personal data before anything is saved to run_log.

OWASP LLM02 (sensitive information disclosure).
Pure Python (regex), no AI calls.

    mask_pii("Call me on 98765 43210 or mail ana@x.com")
    -> ("Call me on [PHONE] or mail [EMAIL]", {"PHONE": 1, "EMAIL": 1})
"""
import re

EMAIL = re.compile(r"\b[\w.+-]+@[\w-]+(\.[\w-]+)+\b")
CARD = re.compile(r"(?<!\d)(?:\d[ -]?){12,18}\d(?!\d)")            # 13-19 digits
SSN = re.compile(r"(?<!\d)\d{3}-\d{2}-\d{4}(?!\d)")                 # US social security
AADHAAR = re.compile(r"(?<!\d)\d{4}[ -]\d{4}[ -]\d{4}(?!\d)|(?<!\d)\d{12}(?!\d)")
PHONE = re.compile(
    r"(?<![\w$])(?:\+?\d{1,3}[\s.-]?)?"
    r"(?:\(?\d{3}\)?[\s.-]?\d{3}[\s.-]?\d{4}|\d{5}[\s-]?\d{5})(?!\d)"
)


def _luhn_ok(number):
    """Real card numbers pass the Luhn checksum; random long numbers usually don't."""
    digits = [int(d) for d in re.sub(r"\D", "", number)][::-1]
    total = sum(d if i % 2 == 0 else (d * 2 - 9 if d * 2 > 9 else d * 2)
                for i, d in enumerate(digits))
    return total % 10 == 0


def mask_pii(text):
    """Return (masked_text, counts). counts says how many of each kind were hidden."""
    if not text:
        return text, {}
    counts = {}

    def sub(pattern, label, s, check=None):
        def repl(m):
            if check and not check(m.group()):
                return m.group()
            counts[label] = counts.get(label, 0) + 1
            return f"[{label}]"
        return pattern.sub(repl, s)

    text = sub(EMAIL, "EMAIL", text)
    text = sub(CARD, "CARD", text, check=_luhn_ok)   # before phone: cards are longer
    text = sub(SSN, "ID", text)
    text = sub(AADHAAR, "ID", text)
    text = sub(PHONE, "PHONE", text)
    return text, counts


if __name__ == "__main__":
    import sys
    print(mask_pii(" ".join(sys.argv[1:])))
