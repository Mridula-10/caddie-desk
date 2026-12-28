CREATE EXTENSION IF NOT EXISTS vector;
CREATE EXTENSION IF NOT EXISTS pg_trgm;

-- structured half: golf facts
CREATE TABLE IF NOT EXISTS course (
  course_id   TEXT PRIMARY KEY,
  name        TEXT NOT NULL,
  city        TEXT,
  state       CHAR(2),
  lat         DOUBLE PRECISION,
  lon         DOUBLE PRECISION,
  holes       SMALLINT,
  par         SMALLINT,
  course_type TEXT,
  website     TEXT,
  source      TEXT NOT NULL,
  fetched_at  TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE TABLE IF NOT EXISTS tee_set (
  course_id     TEXT REFERENCES course ON DELETE CASCADE,
  tee_name      TEXT,
  gender        TEXT,
  course_rating NUMERIC(4,1),
  slope         SMALLINT,
  total_yards   INTEGER,
  PRIMARY KEY (course_id, tee_name, gender)
);

CREATE TABLE IF NOT EXISTS hole (
  course_id    TEXT REFERENCES course ON DELETE CASCADE,
  hole_no      SMALLINT CHECK (hole_no BETWEEN 1 AND 18),
  par          SMALLINT,
  yards        INTEGER,
  stroke_index SMALLINT,
  PRIMARY KEY (course_id, hole_no)
);

CREATE TABLE IF NOT EXISTS climate_norm (
  course_id   TEXT REFERENCES course ON DELETE CASCADE,
  month       SMALLINT CHECK (month BETWEEN 1 AND 12),
  temp_high_c NUMERIC(4,1),
  temp_low_c  NUMERIC(4,1),
  precip_mm   NUMERIC(6,1),
  PRIMARY KEY (course_id, month)
);

-- unstructured half: documents and chunks
CREATE TABLE IF NOT EXISTS document (
  doc_id       BIGSERIAL PRIMARY KEY,
  course_id    TEXT REFERENCES course ON DELETE CASCADE,
  doc_type     TEXT NOT NULL,
  title        TEXT,
  source_url   TEXT NOT NULL,
  origin       TEXT NOT NULL,
  retrieved_at TIMESTAMPTZ NOT NULL DEFAULT now(),
  content_hash TEXT NOT NULL,
  raw_text     TEXT NOT NULL,
  UNIQUE (course_id, doc_type, source_url)
);

CREATE TABLE IF NOT EXISTS chunk (
  chunk_id     BIGSERIAL PRIMARY KEY,
  doc_id       BIGINT REFERENCES document ON DELETE CASCADE,
  course_id    TEXT NOT NULL,
  doc_type     TEXT NOT NULL,
  ord          INTEGER NOT NULL,
  heading_path TEXT,
  text         TEXT NOT NULL,
  token_count  INTEGER NOT NULL,
  embedding    VECTOR(384),
  tsv          TSVECTOR GENERATED ALWAYS AS (to_tsvector('english', text)) STORED,
  UNIQUE (doc_id, ord)
);

-- logging: "why did it say that?"
CREATE TABLE IF NOT EXISTS run_log (
  run_id      BIGSERIAL PRIMARY KEY,
  asked_at    TIMESTAMPTZ NOT NULL DEFAULT now(),
  question    TEXT NOT NULL,
  route       TEXT,
  sql_text    TEXT,
  chunk_ids   BIGINT[],
  answer      TEXT,
  refused     BOOLEAN,
  latency_ms  INTEGER,
  model       TEXT,
  config_hash TEXT

);