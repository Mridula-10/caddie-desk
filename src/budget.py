"""Daily budget: stop answering after N questions per day.

OWASP LLM06 (unbounded consumption). Protects the Groq quota (and, with a
paid API, your money) if someone floods the assistant with questions.
The count is kept in .cache/budget.json and starts again every day.

Set the limit in .env:   DAILY_QUESTION_LIMIT=80     (0 = no limit, e.g. for evaluations)
"""
import json
import os
from datetime import date
from pathlib import Path

FILE = Path(".cache/budget.json")

MSG_BUDGET = ("Caddie Desk has reached its daily question limit. "
              "Please try again tomorrow.")


def limit():
    return int(os.environ.get("DAILY_QUESTION_LIMIT", "80"))


def _read(path):
    try:
        return json.loads(path.read_text())
    except (OSError, ValueError):
        return {}


def take(path=FILE, max_per_day=None, today=None):
    """Use one question from today's budget. Returns False when the budget is used up."""
    max_per_day = limit() if max_per_day is None else max_per_day
    if max_per_day <= 0:
        return True                                  # 0 = no limit
    today = today or date.today().isoformat()
    data = _read(path)
    used = data.get("used", 0) if data.get("day") == today else 0
    if used >= max_per_day:
        return False
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps({"day": today, "used": used + 1}))
    return True


def status(path=FILE):
    data = _read(path)
    used = data.get("used", 0) if data.get("day") == date.today().isoformat() else 0
    return used, limit()


if __name__ == "__main__":
    used, cap = status()
    print(f"Questions used today: {used} / {cap if cap > 0 else 'no limit'}")
