# Results

## Chunking
- Baseline (v1): CHUNK_TOKENS=250, CHUNK_OVERLAP=50, MIN_TOKENS=40
- v1: 300 documents -> 1587 chunks (min 40 / max 248 / avg 77 tokens)
- Most chunks = one ## section, so the 250-token limit is rarely reached.
- v2: normalized Unicode hyphens/spaces (the LLM wrote "no‑show" with U+2011)
  and put the heading into the chunk text. Found by the golden-set checker.
- v2: 300 documents -> 1641 chunks (min 40 / max 255 / avg 78 tokens)

## Search sanity (Step 7)
- Nonsense question ("how do I bake a chocolate cake"): top score 0.491
- Real question ("what happens if I cancel late at Badlands"): top score 0.797
## Retrieval (tune split, policy questions)

| Config | recall@5 | recall@10 | MRR | p95 ms | chunks | n |
|---|---|---|---|---|---|---|
| vector only, 250/50, prefix | 0.94 | 0.94 | 0.85 | 92 | 1641 | 17 |
| vector only, 250/50, NO prefix | 0.94 | 0.94 | 0.89 | 68 | 1641 | 17 |
| chunks 128/24 | 0.94 | 0.94 | 0.85 | 112 | 1705 | 17 |
| chunks 400/80 | 0.94 | 0.94 | 0.85 | 73 | 1638 | 17 |
| chunks 512/0 | 0.94 | 0.94 | 0.85 | 362 | 1638 | 17 |
| chunks 250/50 (repeat) | 0.94 | 0.94 | 0.85 | 287 | 1641 | 17 |


Chunk-size conclusion:
- All sizes tied (recall@5 0.94 / MRR 0.85). Chunk size is not the bottleneck here.
- Why: we split at ## headings first and sections average ~78 tokens, so the size
  limit rarely applies (128 -> 1705 chunks, 400/512 -> 1638, 250 -> 1641).
  The only failure (P06) is a course-name confusion (Apple Valley vs Carson Valley),
  which chunking cannot fix. The tune set is near its ceiling (16/17), so small
  differences cannot show. Keep 250/50.

Prefix conclusion:
- recall@5 equal; MRR 0.85 with prefix vs 0.89 without: about one question moving
  from rank 2 to rank 1, within noise for n=17. Keep the prefix (the model's documented usage).

Reproducibility: the 250/50 repeat matched the baseline exactly (0.94 / 0.94 / 0.85).| vector only (step 10 rerun) | 0.94 | 0.94 | 0.85 | 93 | 1641 | 17 |
| keyword only | 0.12 | 0.18 | 0.09 | 107 | 1641 | 17 |
| RRF hybrid | 0.41 | 0.53 | 0.29 | 111 | 1641 | 17 |
| vector + course filter | 0.94 | 1.00 | 0.90 | 149 | 1641 | 17 |
| RRF hybrid + course filter | 0.94 | 1.00 | 0.88 | 159 | 1641 | 17 |
