# Results

## Retrieval (tune split, policy questions)

| Config | recall@5 | recall@10 | MRR | p95 ms | chunks | n |
|---|---|---|---|---|---|---|
| keyword only (+course name in index, v3) | 0.53 | 0.71 | 0.31 | 73 | 1641 | 17 |
| keyword only (+course name in index, v3) | 0.53 | 0.71 | 0.31 | 64 | 1641 | 17 |
| vector only (+exact Qs) | 0.73 | 0.77 | 0.67 | 248 | 1641 | 22 |
| keyword only (+exact Qs) | 0.59 | 0.77 | 0.38 | 64 | 1641 | 22 |
| RRF hybrid (+exact Qs) | 0.82 | 0.95 | 0.65 | 177 | 1641 | 22 |
| vector + course filter (+exact Qs) | 0.77 | 0.82 | 0.71 | 155 | 1641 | 22 |
| RRF hybrid + course filter (+exact Qs) | 0.91 | 0.95 | 0.84 | 165 | 1641 | 22 |
| keyword, rare words only | 0.59 | 0.68 | 0.42 | 151 | 1641 | 22 |
| RRF hybrid, rare words only | 0.73 | 0.91 | 0.61 | 300 | 1641 | 22 |
| RRF hybrid + course filter, rare words only | 0.86 | 0.95 | 0.71 | 198 | 1641 | 22 |
| RRF hybrid + course filter (all words, final step 10) | 0.91 | 0.95 | 0.84 | 256 | 1641 | 22 |
| vector + course filter, HNSW index (overfiltering) | 0.77 | 0.82 | 0.71 | 355 | 1641 | 22 |
| vector + course filter, exact (fix) | 0.77 | 0.82 | 0.71 | 164 | 1641 | 22 |
| 10B +web: vector | 0.68 | 0.73 | 0.64 | 109 | 1940 | 22 |
| 10B +web: keyword | 0.41 | 0.50 | 0.17 | 258 | 1940 | 22 |
| 10B +web: hybrid | 0.64 | 0.77 | 0.51 | 155 | 1940 | 22 |
| 10B +web: vector+course | 0.68 | 0.73 | 0.67 | 655 | 1940 | 22 |
| 10B +web: hybrid+course | 0.77 | 0.95 | 0.66 | 581 | 1940 | 22 |
| 11 rerank: hybrid | 1.00 | 1.00 | 0.90 | 41646 | 1940 | 22 |
| 11 rerank MiniLM: hybrid | 1.00 | 1.00 | 0.95 | 8681 | 1940 | 22 |
| 11 rerank MiniLM: hybrid, pool 20 | 1.00 | 1.00 | 0.95 | 1962 | 1940 | 22 |
| 11 rerank MiniLM: hybrid+course | 1.00 | 1.00 | 0.95 | 3496 | 1940 | 22 |
| 11 rerank MiniLM: hybrid+course, pool 20 | 1.00 | 1.00 | 0.95 | 2773 | 1940 | 22 |
