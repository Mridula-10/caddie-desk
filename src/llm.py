"""LLM calls through Groq (OpenAI-compatible API), with a disk cache.

Cache: the same (model, system, user, temperature, max_tokens) returns the saved reply
instead of calling the API again. That saves the daily request quota and makes
evaluation runs repeatable. Turn it off with LLM_CACHE=0 in .env.
"""
import hashlib
import json
import os
from pathlib import Path

from openai import OpenAI

from src import config  # noqa: F401  (loads .env)

CACHE_DIR = Path(".cache/llm")            # .cache/ is in .gitignore
USE_CACHE = os.environ.get("LLM_CACHE", "1") != "0"
DEFAULT_MODEL = os.environ["LLM_MODEL"]

_client = OpenAI(api_key=os.environ["GROQ_API_KEY"], base_url=os.environ["LLM_BASE_URL"],
                 timeout=180, max_retries=3)


def complete(system, user, temperature=0.0, max_tokens=None, model=None):
    """One chat call. Returns the reply text ('' if empty)."""
    model = model or DEFAULT_MODEL
    key = hashlib.sha256(json.dumps([model, system, user, temperature, max_tokens])
                         .encode()).hexdigest()
    path = CACHE_DIR / f"{key}.json"
    if USE_CACHE and path.exists():
        return json.loads(path.read_text(encoding="utf-8"))["reply"]

    kwargs = {"max_tokens": max_tokens} if max_tokens else {}
    resp = _client.chat.completions.create(
        model=model,
        temperature=temperature,
        messages=[{"role": "system", "content": system},
                  {"role": "user", "content": user}],
        **kwargs,
    )
    reply = resp.choices[0].message.content or ""
    if USE_CACHE and reply:
        CACHE_DIR.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps({"model": model, "reply": reply}), encoding="utf-8")
    return reply