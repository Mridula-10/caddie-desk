-- Step 10-1: put the course name into the keyword index.
-- Before: tsv = words of the chunk text only (no course name).
-- After:  tsv = course name + chunk text.

ALTER TABLE chunk ADD COLUMN IF NOT EXISTS course_name TEXT;

UPDATE chunk ch SET course_name = c.name
FROM course c WHERE c.course_id = ch.course_id;

-- a generated column's formula cannot be edited, so drop and re-add it
-- (dropping it also drops its GIN index)
ALTER TABLE chunk DROP COLUMN IF EXISTS tsv;
ALTER TABLE chunk ADD COLUMN tsv TSVECTOR
  GENERATED ALWAYS AS (to_tsvector('english', coalesce(course_name, '') || ' ' || text)) STORED;

CREATE INDEX IF NOT EXISTS chunk_tsv_gin ON chunk USING gin (tsv);