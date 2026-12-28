-- Step 12-2: extra details for every logged answer
ALTER TABLE run_log
    ADD COLUMN IF NOT EXISTS cited_chunk_ids bigint[],   -- the chunks the answer actually cites
    ADD COLUMN IF NOT EXISTS refusal_layer  text,        -- live / course / score / llm / cite
    ADD COLUMN IF NOT EXISTS refusal_reason text,
    ADD COLUMN IF NOT EXISTS top_score      real;        -- best reranker scorez