"""Step 9: retrieval metrics. Small on purpose: read them until they make sense."""


def recall_at_k(retrieved_ids, relevant_ids, k):
    """1.0 if at least one relevant chunk is in the top k, else 0.0 (hit rate)."""
    return 1.0 if set(retrieved_ids[:k]) & set(relevant_ids) else 0.0


def mrr(retrieved_ids, relevant_ids):
    """1 / rank of the first relevant chunk: 1.0 if first, 0.5 if second, ... 0 if none."""
    for rank, cid in enumerate(retrieved_ids, start=1):
        if cid in relevant_ids:
            return 1.0 / rank
    return 0.0