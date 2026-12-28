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


## Retrieval, Step 10 (search modes)

| Config | recall@5 | recall@10 | MRR | p95 ms | chunks | n |
|---|---|---|---|---|---|---|
| vector only (step 10 rerun) | 0.94 | 0.94 | 0.85 | 93 | 1641 | 17 |
| keyword only | 0.12 | 0.18 | 0.09 | 107 | 1641 | 17 |
| RRF hybrid | 0.41 | 0.53 | 0.29 | 111 | 1641 | 17 |
| vector + course filter | 0.94 | 1.00 | 0.90 | 149 | 1641 | 17 |
| RRF hybrid + course filter | 0.94 | 1.00 | 0.88 | 159 | 1641 | 17 |
| RRF hybrid (+course name in index) | 0.82 | 1.00 | 0.68 | 149 | 1641 | 17 |
| RRF hybrid + course filter (+course name in index) | 0.94 | 1.00 | 0.88 | 151 | 1641 | 17 |
| vector + course filter (chunker v3) | 1.00 | 1.00 | 0.91 | 190 | 1641 | 17 |
| RRF hybrid + course filter (chunker v3) | 1.00 | 1.00 | 0.93 | 162 | 1641 | 17 |
| RRF hybrid (chunker v3) | 0.88 | 1.00 | 0.69 | 137 | 1641 | 17 |
| keyword only (+course name in index, v3) | 0.53 | 0.71 | 0.31 | 73 | 1641 | 17 |

Step 10 conclusions:
- Course filter is the biggest win: recall@10 0.94 -> 1.00, MRR 0.85 -> 0.90 (vector).
- Keyword-only was poor (0.12): chunk text had no course name, and all 50 courses'
  policies use near-identical words, so keyword search could not tell courses apart.
- Plain RRF hybrid HURT (0.41): fusing a weak retriever with equal weight drags the
  good one down. The PDF expected hybrid > both; not true on this corpus.
- Adding the course name to the keyword index doubled unfiltered hybrid
  (0.41 -> 0.82 recall@5): index the context, not just the text.
- With the course filter, hybrid ~ vector: tune questions are mostly paraphrases.
- Chunker v3 (merged tiny sections keep both headings) fixed P06: Carson Valley's
  walking chunk is now "Cart Availability & Charges + Walking Policy";
  vector + course filter 0.94 -> 1.00 recall@5, hybrid + course filter MRR 0.88 -> 0.93.
- The tune set is now saturated (1.00) and we have tuned against it, so the holdout
  (Step 14) is the honest test.

## Retrieval, Step 10-3 (+5 exact-string questions, 22 tune questions)

| Config | recall@5 | recall@10 | MRR |
|---|---|---|---|
| vector only | 0.73 | 0.77 | 0.67 |
| keyword only | 0.59 | 0.77 | 0.38 |
| RRF hybrid | 0.82 | 0.95 | 0.65 |
| vector + course filter | 0.77 | 0.82 | 0.71 |
| RRF hybrid + course filter | 0.91 | 0.95 | 0.84 |

Step 10-3 conclusions:
- With exact-string questions in the set, hybrid beats both single retrievers
  (the PDF's claim, invisible on paraphrase-only questions). Vector missed all 5.
- Keyword failures (E04 clockwise, P01 Badlands) come from ts_rank_cd having no IDF:
  rare, decisive words count the same as common ones like "course" or "cart".
- E01: keyword found the $150 chunk but vector did not; equal-weight RRF prefers
  chunks both retrievers rank medium over a chunk only one ranks high.

## Step 10-3b: rare words only (a crude stand-in for IDF) - REJECTED

| Config | all words | rare words only |
|---|---|---|
| keyword only | 0.59 / 0.77 / 0.38 | 0.59 / 0.68 / 0.42 |
| RRF hybrid | 0.82 / 0.95 / 0.65 | 0.73 / 0.91 / 0.61 |
| RRF hybrid + course filter | 0.91 / 0.95 / 0.84 | 0.86 / 0.95 / 0.71 |

- Dropping words found in >10% of chunks fixed E04 ("clockwise") but broke others.
- P07 "How long should a round take at Canyon Gate?": "long", "round", "take" were
  dropped, leaving only the course name, so keyword returned random Canyon Gate chunks.
  The common words carried the topic.
- Real IDF/BM25 lowers the weight of common words instead of removing them.
  Kept "all words" (default); the experiment stays available via --rare-only.

## Step 10-4: overfiltering

| Test (HNSW forced, ef_search = 20, filter = 1 course ~ 2% of rows) | Results (asked 10) |
|---|---|
| pgvector 1.0 defaults (hnsw.iterative_scan = strict_order) | 10 |
| hnsw.iterative_scan = off (pgvector 0.8 default behaviour) | 0 |

- Could not reproduce the PDF's trap at first: (1) on 1,641 rows the planner avoids
  HNSW for filtered queries (fetches the course's ~33 chunks and sorts exactly);
  (2) pgvector 1.0 ships with iterative scanning ON by default.
- Forcing HNSW and switching iterative scanning off reproduces it: 0 of 10 results,
  no error, no warning - the silent production bug the PDF describes.
- Safeguard kept: search.py filters first and compares exactly when a course filter
  is used, so results don't depend on planner choices or extension defaults.