"""Step 12-2 / 13-4 / feature 1A: save every question and answer in run_log.

Security: personal data (emails, phones, cards, ID numbers) is masked before
saving (OWASP LLM02), e.g. "my number is 98765 43210" -> "my number is [PHONE]".
"""
import hashlib
import json
import os

from src.config import REFUSE_SCORE
from src.db import connect
from src.pii import mask_pii
from src.rerank import RERANK_MODEL


def config_hash(system_prompt):
    """A short fingerprint of the settings, so runs with different settings can be told apart."""
    cfg = {"llm": os.environ.get("LLM_MODEL"), "embed": os.environ.get("EMBED_MODEL"),
           "rerank": RERANK_MODEL, "refuse_score": REFUSE_SCORE, "prompt": system_prompt}
    return hashlib.sha256(json.dumps(cfg, sort_keys=True).encode()).hexdigest()[:12]


def log_run(r, system_prompt):
    """Insert one answer into run_log (with personal data masked). Returns the new run_id."""
    question, _ = mask_pii(r["question"])
    answer, _ = mask_pii(r["answer"])
    with connect() as conn:
        row = conn.execute("""
            INSERT INTO run_log (question, route, sql_text, chunk_ids, cited_chunk_ids, answer,
                                 refused, refusal_layer, refusal_reason, top_score, latency_ms,
                                 model, config_hash, conflict)
            VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
            RETURNING run_id
        """, (question, r.get("route", "rag"), r.get("sql"),
              [s["chunk_id"] for s in r.get("retrieved", [])],
              [s["chunk_id"] for s in r.get("sources", [])],
              answer, r["refused"], r.get("layer"), r.get("reason"), r.get("top_score"),
              r["ms"].get("total"), os.environ.get("LLM_MODEL"),
              config_hash(system_prompt), bool(r.get("conflict")))).fetchone()
    return row[0]