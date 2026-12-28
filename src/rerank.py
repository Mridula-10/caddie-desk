"""Step 11: cross-encoder reranker (BAAI/bge-reranker-base).

The reranker reads question + chunk TOGETHER and returns a relevance score
between 0 and 1. Used on the top 50 search results to pick the best 5, and
its top score is used to decide when to refuse.

Test:  python -m src.rerank
"""
import os
from functools import lru_cache

from sentence_transformers import CrossEncoder

RERANK_MODEL = os.getenv("RERANK_MODEL", "cross-encoder/ms-marco-MiniLM-L-6-v2")


@lru_cache(maxsize=1)
def model():
    """Load the model once and reuse it (first time downloads about 1 GB)."""
    return CrossEncoder(RERANK_MODEL, max_length=512)


def score(question, texts, batch_size=16):
    """One relevance score per text, same order. Higher = more relevant.
    MiniLM gives raw scores (about -11..+11); bge-reranker-base gives 0..1."""
    if not texts:
        return []
    pairs = [(question, t) for t in texts]
    scores = model().predict(pairs, batch_size=batch_size, show_progress_bar=False)
    return [float(s) for s in scores]


def rerank(question, items, get_text, top=5):
    """Reorder search results by reranker score.

    items:    the search results (any shape)
    get_text: a function that takes one item and returns its text
    returns:  list of (item, score), best first, at most `top` long
    """
    scores = score(question, [get_text(it) for it in items])
    ranked = sorted(zip(items, scores), key=lambda p: p[1], reverse=True)
    return ranked[:top]


def _demo():
    passages = [
        "Ready Golf Procedure\nPlayers must be ready to play (clubs in hand, ball positioned) "
        "when it is their turn to tee off.",
        "MEET YOUR EVENT TEAM\nReady to start planning your event? Get in touch with our team.",
        "Championship Golf in Rancho Mirage\nTwo legendary courses in the heart of the desert.",
        "Cart Fees\nStandard Golf Cart: $12 per cart per round (covers up to 4 players).",
    ]
    for q in ["Is ready golf encouraged at Arnold Palmer at Mission Hills?",
              "What is the best chocolate cake recipe?"]:
        print(f"\nQ: {q}")
        for text, s in rerank(q, passages, get_text=lambda t: t, top=4):
            print(f"   {s:.3f}  {text.splitlines()[0]}")


if __name__ == "__main__":
    _demo()