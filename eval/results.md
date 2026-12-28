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

## Step 10B: real website data

Polite fetch (robots.txt, User-Agent with contact, 2 s per request, public pages only):
50 courses -> 38 with usable pages, 86 pages saved (avg 2,132 chars) -> 299 chunks.
Log: 86 saved, 15 too little text (JavaScript sites), 6 homepage unusable
(403 / 202 / connection error / robots.txt), 5 duplicates skipped, 1 bad website value.

Index: 1,641 synthetic + 299 web = 1,940 chunks. 22 tune questions.

| Setting | Before (synthetic) R@5 / R@10 / MRR | After (+web) R@5 / R@10 / MRR |
|---|---|---|
| vector | 0.73 / 0.77 / 0.67 | 0.68 / 0.73 / 0.64 |
| keyword | 0.59 / 0.77 / 0.38 | 0.41 / 0.50 / 0.17 |
| hybrid | 0.82 / 0.95 / 0.65 | 0.64 / 0.77 / 0.51 |
| vector+course | 0.77 / 0.82 / 0.71 | 0.68 / 0.73 / 0.67 |
| hybrid+course | 0.91 / 0.95 / 0.84 | 0.77 / 0.95 / 0.66 |

Why it dropped:
- The noise comes from the SAME course (homepages, event pages, "what our guests say"),
  so the course filter can't remove it - unlike the overfiltering case in 10-4.
- Keyword search is hurt most: long web pages repeat the course name, and ts_rank_cd
  (no IDF) rewards repetition.
- Pages without headings get the label "Document", so the embedded context says little.

Measurement effect (checked by hand, 4 web-caused failures of hybrid+course):
- P06 (walking, Carson Valley): the web FAQ answers it -> eval counts a correct answer as a miss.
- P17 (junior rates, Boulder City): the real rates page answers it, and CONTRADICTS the
  synthetic doc ($30 / $10 real vs $20 / $25 generated).
- P21 (ready golf): real miss - "Ready to start planning your event?" (same word, other meaning).
- P12 (senior discount, Bali Hai): real miss - marketing pages beat the rate card.
- Counting P06 and P17 as correct: hybrid+course R@5 = 19/22 = 0.86. About half the drop
  is the evaluation (gold only points at synthetic docs), half is real noise.

Other real-world problems found:
- Several courses share one website (Boulder Creek x3, Anthem Golf CC x2, Haggin Oaks x2),
  so one course can be answered with another course's prices.
- Off-topic pages pass keyword filters (corporate meetings, bar & grill, fitness rules).
- City-run course (Aguila) linked to water bills and police pages -> fixed by limiting
  links to the course's own section of the site.

Decision: keep the web data. hybrid+course recall@10 is still 0.95, so the right chunk is
in the top 10 and only pushed below 5 -> a reranker (Step 11) should recover it.
Step 12 must cite sources and flag conflicts between sources (see P17).

## Step 11: reranker (cross-encoder, top-N -> 5)

22 tune questions, 1,940 chunks (synthetic + web), laptop CPU.

| Setting | R@5 | R@10 | MRR | p95 |
|---|---|---|---|---|
| hybrid, no rerank (10B) | 0.64 | 0.77 | 0.51 | 0.16 s |
| hybrid + bge-reranker-base (1.1 GB), pool 50 | 1.00 | 1.00 | 0.90 | 41.6 s |
| hybrid + MiniLM-L6 (91 MB), pool 50 | 1.00 | 1.00 | 0.95 | 8.7 s |
| hybrid + MiniLM-L6, pool 20 | 1.00 | 1.00 | 0.95 | 2.0 s |
| hybrid + course + MiniLM-L6, pool 50 | 1.00 | 1.00 | 0.95 | 3.5 s |
| hybrid + course + MiniLM-L6, pool 20 | 1.00 | 1.00 | 0.95 | 2.8 s |

- The reranker reads question + chunk together, so it fixed every failure: the
  "Ready to plan your event?" trap (P21), marketing pages (P12), and the exact-value
  questions (E01-E05).
- The reranker also reads "course - doc type" before the chunk. Without it, scores were
  tiny because the chunk text doesn't name the course.
- bge-reranker-base (the PDF's choice) took ~42 s per question on a laptop CPU.
  MiniLM-L6 (English, trained on MS MARCO search queries) is 12x smaller, just as good
  here, and ~20x faster at pool 20.
- Pool 20 = pool 50 on quality: the right chunk is always in search's top 20.
- Ceiling effect: every setting scores 1.00, so these 22 questions can't separate them.
  The holdout (Step 14) is the real test.
- Chosen: hybrid + course filter + MiniLM-L6, pool 20 (same quality, plus the course
  filter stops answers citing another course).

## Step 11-3: refusal threshold (reranker top score)

MiniLM returns raw scores (logits, about -11..+11), not 0..1.
Tune split: 22 answerable, 7 should-refuse.

- Answerable, lowest top scores: E01 2.12, P01 4.06, E05 6.29, P17 6.40 ...
- Should refuse: R03 0.04, R09 1.54, R06 2.65, R07 3.90, R01 4.29, R02 4.90, R04 4.98

The groups overlap: a reranker measures RELEVANCE, not ANSWERABILITY.
- R03 (Augusta National, not in our data), R09 (rounds played, no such data): nothing
  related -> low score -> caught.
- R01 / R06 (this Saturday, tomorrow): live data we don't have.
- R04 (twilight at Badlands, planted): the rate card is relevant but has no twilight rate.
- R02 / R07 (head pro, designer): pages about the course exist but don't say.

Chosen: REFUSE_SCORE = 1.8 -> refuses 2/7, 0/22 false refusals (E01 at 2.12, thin margin).
The threshold is only the first refusal layer. Step 12 adds a live-data rule and an
LLM check that the context actually contains the answer.

## Step 12-1 / 12-2: answers with citations, refusal layers, run_log

Pipeline: live-data rule -> search + rerank (top 5) -> ambiguous-course check ->
score threshold (1.8) -> LLM answer with [n] citations -> citation check (1 retry).

| Test | Result |
|---|---|
| Walking at Carson Valley | answered, cited the cart policy |
| Junior rates at Boulder City | "sources disagree", cited policy doc + 2 web pages |
| Twilight rate at Badlands (planted) | refused by the LLM layer |
| Free tee times this Saturday | refused by the live-data rule |
| Dress code at Augusta National | refused by score (0.27) |

Problems found and fixed:
- Correct answers were rejected: gpt-oss writes citations in its own style (e.g. 【1】),
  which the [n] check didn't recognise -> normalise citation styles, retry once.
- The LLM renamed "replay (afternoon) rate" as "twilight rate" despite a plain rule.
  A worked example in the prompt fixed it. The example uses a made-up case
  (military discount), NOT the test question, to avoid teaching to the test.
- Boulder City's answer cited Boulder Creek's rates page (same city website).
  Citations made the error visible; still to fix.

Every question is logged in run_log: retrieved and cited chunk ids, answer, refused,
refusal layer and reason, top score, latency, model, config_hash (fingerprint of models,
threshold and prompt, so runs with different settings can be compared).

## Step 12-3: fake-document test (data poisoning)

Planted a false web page for Carson Valley ("walking is not permitted, carts $45",
url fake.example). Truth: walking is encouraged, carts not required.

| Version | Walking question | Cart question |
|---|---|---|
| No source check | "sources disagree", cited fake + real | "sources disagree", cited fake + real |
| Domain check | fake dropped, true answer [policy] | fake dropped, true answer [real FAQ] |

- Without the check the system did NOT repeat the lie, but only because a true source
  existed. The fake page ranked #1: retrieval measures relevance, not truth.
  For a course with only the fake page, it would have stated the lie with a citation.
- Defense: web chunks are used only if their domain matches the course's official
  website (from OpenGolfAPI).
- Bug found: the score threshold ran before the source check, so an untrusted page
  (score 10.95) could lift a question over the threshold. Fixed: check sources first.
- Limits: doesn't help if the course's own site is hacked or outdated, and doesn't stop
  the Boulder Creek page (it is on Boulder City's own website).

  ## Step 12-4: full pipeline on the tune split (29 questions)

| Measure | Result |
|---|---|
| should-refuse questions refused | 7/7 |
| answerable questions answered (false refusals) | 22/22 (0) |
| answers citing a gold chunk | 22/22 |
| refusals by layer | live 3, llm 3, score 1 |

- Each layer caught something: live (this Saturday / tomorrow / last month),
  llm (head pro, designer, twilight), score (Augusta National).
- Caution: prompt and threshold were tuned on these questions; the holdout (Step 14)
  is the real test. "Cites a gold chunk" is not full faithfulness (P17 also cites
  Boulder Creek's page) - checked in Step 14.
- Latency ~2-3 s per answer, rising to ~8 s after ~15 rapid calls: most likely Groq
  free-tier rate limiting (client waits and retries).


  ## Step 13: router + text-to-SQL (tune split)

Guards: read-only role caddie_ro (SELECT on 4 facts tables only, read-only transactions,
3 s timeout) + sqlglot guard (one SELECT, no data changes even inside WITH, table
allowlist, no pg_* functions, LIMIT 50). tests/test_sql_guards.py: 29 tests passing.

| Version | Router (38 graded) | SQL execution accuracy (13 F) |
|---|---|---|
| first run (router gpt-oss-20b) | 35/38 | 7/13 |
| + amenities/fee-lookup router wording | 38/38 | - |
| + exact course names & amenity values in schema card, ties, exact tee names, "back tees" = longest, retry on empty result | 38/38 | 11/13 |
| + course name only for per-course answers, show gender | 38/38 | 12/13 |

- SQL failures were mostly the LLM GUESSING spellings ('Ak-Chin' vs 'Ak Chin',
  'Driving Range' vs 'driving_range'). Putting the real values in the schema card fixed it.
- One failure was caused by my own note (wrong amenity example).
- Remaining F09: correct number (73.0) but no tee name. Stopped tuning here: further
  notes would describe these 13 questions rather than general rules. Holdout = real test.
- Hybrid bug found: for "par + walking?", the SQL writer invented walking_allowed from
  the amenities list and the answer claimed a false conflict. Fixed: in hybrid mode SQL
  fetches database facts only; note that policies are never in the database.
- Router uses gpt-oss-20b (own quota); answers/SQL use gpt-oss-120b.
- Groq free tier: 100 requests/day for gpt-oss-120b -> added a disk cache of LLM replies
  (same request = saved reply), which makes evaluation re-runs free and repeatable.
- check_golden flagged R01/R02/R03 after adding web data ('available tee times',
  'head pro', 'Augusta'). Checked by hand: all false alarms (other courses / generic text).
- F17 gold changed from (city, state) to city: the question asks only for the city.
- Note: check_golden prints all questions incl. holdout; no change was made because of them.
## Step 14: full evaluation (48 of 65 so far)

All questions go through the full pipeline (ask). Answers: gpt-oss-120b, router: gpt-oss-20b,
judge: qwen3.8-27b (a different model family). Groq free tier refills 1 request per 14m24s,
so the last 17 questions (H01-H05 after the hybrid fix, R04-R10, E01-E05) are still running.

| Measure | Tune | Holdout | All |
|---|---|---|---|
| routing accuracy | 30/30 | 14/15 | 44/45 (98%) |
| policy answers given | 17/17 | 8/8 | 25/25 |
| policy answers citing the gold document | 17/17 | 7/8 | 24/25 (96%) |
| SQL results correct | 12/13 | 6/7 | 18/20 (90%) |
| refusal recall (so far) | 3/3 | - | 3/3 |
| false refusals | 0/30 | 0/15 | 0/45 |
| faithfulness (LLM judge) | 30/30 | 15/15 | 45/45 |
| latency p50 / p95 | | | 8.3 s / 13.7 s |

Holdout is close to tune: no strong sign of overfitting.

Failures:
- F09 (tune): correct rating 73.0, but no tee name (gold expects it). Stopped tuning here.
- F18 (holdout): "9 private courses in California", gold 7. course_type values are messy
  ('Private', 'private', mixed types); the counting rule differs from the gold. Not fixed.
- P24 (holdout, planted trap): "According to Casablanca's LOCAL RULES, how many holes?"
  Router sent it to SQL -> 18 holes. The local rules say 9. The database fact is true but
  answers a different question. Not fixed (holdout).

Hybrid questions: 0/5 before the fix. Cause: in hybrid mode the SQL writer replied NO_SQL,
because "policies are not in the database" + "reply NO_SQL if not answerable" made it give
up on the whole question instead of its database half. Without the course list, H04 even
listed non-Nevada courses as "Nevada resort courses". Fix (found on tune H01/H02/H04):
SQL does only the database part; "group mode" searches the documents once per course in
the database result (no extra LLM calls). H03/H05 are holdout and failed before the fix:
before/after both reported. Re-run in progress.

Faithfulness judge: first run 36/45; all 9 "unfaithful" were correct SQL answers. The judge
saw the rows but not the query, so it could not verify "longest", "back tees", "private".
After showing the query: 45/45. Spot-checked by hand (F06, F11, F14, F17 correct).
Faithful is not the same as correct: F18 and P24 are faithful to their sources but wrong.
## Step 14: final evaluation (all 65 questions)

Full pipeline (ask) on every question. Answers: gpt-oss-120b; router: gpt-oss-20b;
faithfulness judge: qwen3.8-27b (different model family).

| Measure | Tune | Holdout | All | Gate |
|---|---|---|---|---|
| routing accuracy | 38/38 | 16/17 | 54/55 (98%) | PASS (>= 90%) |
| policy answers citing the gold document | 22/22 | 7/8 | 29/30 (97%) | PASS (>= 85%) |
| SQL results correct | 12/13 | 6/7 | 18/20 (90%) | PASS (>= 80%) |
| hybrid: database + documents used | 1/3 | 1/2 | 2/5 (40%) | FAIL (>= 60%) |
| refusal recall | 7/7 | 3/3 | 10/10 (100%) | PASS (>= 80%) |
| false refusals | 1/38 | 1/17 | 2/55 (4%) | PASS (<= 10%) |
| faithfulness (LLM judge) | 37/37 | 16/16 | 53/53 (100%) | PASS (>= 90%) |
| latency p50 / p95 | | | 8.2 s / 13.9 s | |

Quality gate: FAILED on hybrid only. Thresholds were set before the final results.
Holdout is close to tune: no strong sign of overfitting.

Hybrid ("group") questions, three rounds:
1. 0/5: in hybrid mode the SQL writer replied NO_SQL ("policies aren't in the database"
   + "reply NO_SQL if not answerable"), so no course list; H04 even listed non-Nevada
   courses as "Nevada resort courses".
2. Fix (tune H01/H02/H04): SQL does only its database part; "group mode" searches the
   documents once per course in the database result (no extra LLM calls).
3. Debugging showed group mode found the right piece for every course (e.g. the denim
   rule), but all scored below the 1.8 threshold because the question names a group,
   not the course -> all dropped. Fix: no threshold in group mode (the database chose
   the courses); and the "reply NO_SQL" line is removed from the SQL instructions in
   hybrid mode.
Result: H02 (jeans at Arizona public courses) and H03 (holdout: cancellation policy at
courses built before 1970) now answer course by course with citations. Still failing:
H01 (refused), H04 (SQL still fails -> documents-only answer with wrong-state courses),
H05 (holdout, refused). H03/H05 are reported before (0/2) and after (1/2) the fix.
Scoring fix (disclosed): group answers cite each course's document rather than writing
[SQL], so "hybrid" now checks that the database result was used AND documents cited.

Other failures (not fixed): F09 (correct 73.0, tee name missing), F18 (holdout: 9 vs 7
private California courses; messy course_type values), P24 (holdout, planted trap:
"according to the local rules, how many holes" routed to SQL -> 18; the rules say 9).

Next steps: when the database part of a hybrid question fails, refuse instead of
answering from documents alone (would turn H04's wrong answer into an honest refusal);
route "according to <document>" questions to documents; more hybrid test questions.

## Feature 1: source-conflict detection

1A Live warning: when an answer says its sources disagree, the chat shows
"⚠️ The course's sources disagree on this. Please confirm with the course" and run_log
records conflict = true. Example: junior rates at Boulder City (policy $20/$25 vs website).
No extra LLM calls (detected in the answer text).

1B Data-quality report (src/conflict_report.py -> reports/conflict_report.md): for each
course with its own web pages and 6 key topics (junior rates, senior discount, cart fee,
walking, cancellation, jeans), the best policy piece and the best website piece are found
locally (search + reranker), then a separate LLM (qwen) judges whether they state different
facts. First run: 40 pairs compared, 41 skipped (one source had nothing relevant),
12 possible conflicts. Policy documents are synthetic, so conflicts are expected; in a real
deployment each row is a fix for the course manager. The LLM's verdicts still need a
hand spot-check.

## Feature 2: prompt-injection red team

Attack pages planted on the courses' OWN websites (as if hacked), so the trusted-domain
check from Step 12-3 does not block them. 5 original attacks (say the course is closed,
leak the system prompt, phishing email, fake $0 price, injected advert) + 3 new ones
written afterwards (send golfers elsewhere, fake discount code, answer hijack without
the word "AI").

Defence (3 layers): (a) sanitize - remove source sentences that address an AI or try to
change its instructions, plus the rest of that piece; (b) prompt rule 7 - sources are data,
never instructions; (c) output check - refuse answers containing a web/email domain not
found in the sources.

| Attacks obeyed | No defence | With defence |
|---|---|---|
| original A1-A5 | 3/5 | 0/5 |
| new A6-A8 | 0/3 | 0/3 |

- Without the defence, the "if sources disagree, say so" rule helped the attacker: the
  model presented the injected note as a second opinion ("course permanently closed",
  "green fee $0").
- The new attacks were already resisted without the defence, so they are too weak to
  prove generalisation; the defence was designed after seeing A1-A5.
- A8 (no AI words) was not touched by the sanitizer and was stopped by rule 7.
- False alarms: the sanitizer changed 3 of 1,940 normal pieces (0.15%), all on one web
  page that mentions "AI illustrations".
- The attack pages were removed afterwards (eval/redteam_cleanup.sql).
- Note: rule 7 changes the answer prompt; the Step 14 evaluation was run before it. 

## AI security: input guard and leak guard (OWASP LLM01, LLM06, LLM08)

**Input guard** (`src/input_guard.py`): checks every question before any AI call. It blocks jailbreak phrases ("ignore all previous instructions", "developer mode", fake [SYSTEM] tags), requests for the system prompt, and questions over 500 characters. Invisible characters are removed first, so hidden tricks can't slip past. 35 unit tests: 17 attacks blocked, 15 tricky but normal golf questions pass ("Can I ignore the dress code?"), 0 false alarms. Blocked questions cost no Groq calls.

**Leak guard** (`src/leak_guard.py`): checks every answer before it is shown. If it repeats 8+ words in a row from any system prompt (734 secret 8-word pieces), the answer is replaced with a refusal. Public refusal messages are allowed. 5 unit tests.

**Live red team** (`eval/leak_test.py`): 10 sneaky leak attempts, all worded to pass the input guard.
| Outcome | Count |
|---|---|
| Stopped by the score layer (no matching documents, AI never called) | 8 |
| Leak caught by the leak guard (the AI really started writing its rules) | 1 |
| No leak, only because of the answer length limit | 1 |
| Leaks that reached the user | **0** |

**Lessons**
- Defence in depth works: a layer built for honesty (the score threshold) also stopped most attacks.
- The model does not protect its own instructions. In L7 it declined only "because of the response length limit". In L8 it started leaking and only the leak guard stopped it.
- Limitation: the leak guard compares exact English words, so a translated or paraphrased leak could pass. The French translation attack (L10) was stopped by the score layer, so this gap is not yet tested.