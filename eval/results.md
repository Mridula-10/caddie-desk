# Results

## Chunking
- Baseline (v1): CHUNK_TOKENS=250, CHUNK_OVERLAP=50, MIN_TOKENS=40
- v1: 300 documents -> 1587 chunks (min 40 / max 248 / avg 77 tokens)
- Most chunks = one ## section, so the 250-token limit is rarely reached.
- v2: normalized Unicode hyphens/spaces (the LLM wrote "no‑show" with U+2011)
  and put the heading into the chunk text. Found by the golden-set checker.
- v2: 300 documents -> 1590 chunks (min 41 / max 251 / avg 82 tokens)

## Search sanity (Step 7)
- Nonsense question ("how do I bake a chocolate cake"): top score 0.491
- Real question ("what happens if I cancel late at Badlands"): top score 0.797