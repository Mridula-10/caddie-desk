SET maintenance_work_mem = '512MB';

-- vector search (HNSW = a graph that finds nearest vectors fast)
CREATE INDEX IF NOT EXISTS chunk_embedding_hnsw
  ON chunk USING hnsw (embedding vector_cosine_ops)
  WITH (m = 16, ef_construction = 64);

-- keyword search (used in Step 10)
CREATE INDEX IF NOT EXISTS chunk_tsv_gin ON chunk USING gin (tsv);

-- filter by course / document type
CREATE INDEX IF NOT EXISTS chunk_course_idx ON chunk (course_id, doc_type);

-- fuzzy course-name matching (used in Step 10)
CREATE INDEX IF NOT EXISTS course_name_trgm ON course USING gin (name gin_trgm_ops);