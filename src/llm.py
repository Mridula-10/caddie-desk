"""The ONLY place in the project that calls an LLM."""
from openai import OpenAI

from src.config import GROQ_API_KEY, LLM_BASE_URL, LLM_MODEL

_client = OpenAI(api_key=GROQ_API_KEY, base_url=LLM_BASE_URL)


def complete(system: str, user: str, temperature: float = 0.0,
             max_tokens: int | None = None) -> str:
    """Send one system + user message to the LLM and return its text reply."""
    resp = _client.chat.completions.create(
        model=LLM_MODEL,
        temperature=temperature,
        max_tokens=max_tokens,
        messages=[
            {"role": "system", "content": system},
            {"role": "user", "content": user},
        ],
    )
    return resp.choices[0].message.content or ""