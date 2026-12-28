# Planted hard cases (used for golden questions in Step 8)

| Course | Document | Plant | Tests |
|---|---|---|---|
| Badlands Golf Club | rate_card | No twilight rate mentioned | Refusal: "What's the twilight rate at Badlands?" |
| Casablanca Resort Casino | local_rules | Calls itself "9-hole layout" (DB says 18) | Answer from the document vs the database |
| Boulder Creek GC Coyote Run Eldorado Valley | booking_policy | Cancellation window 24 h | Picking the exact course among similar names |
| Boulder Creek GC Desert Hawk Coyote Run | booking_policy | Cancellation window 48 h | Same |
| Boulder Creek GC Desert Hawk Eldorado Valley | booking_policy | Cancellation window 72 h | Same |
| Tierra Del Sol, Alta Sierra, etc. | (data) | Real data quirks: NULL slopes, hole pars not matching course par | SQL correctness (NULLS LAST) |