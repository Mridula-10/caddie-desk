# Results

## Chunking
- Baseline: CHUNK_TOKENS=250, CHUNK_OVERLAP=50, MIN_TOKENS=40
- 300 documents -> 1587 chunks (min 40 / max 248 / avg 77 tokens)
- Most chunks = one ## section, so the 250-token limit is rarely reached.