CREATE EXTENSION IF NOT EXISTS vector;
CREATE EXTENSION IF NOT EXISTS pg_trgm;

-- ---------- structured half: golf facts (adapted to OpenGolfAPI) ----------
CREATE TABLE IF NOT EXISTS course (
  course_id       TEXT PRIMARY KEY,          -- API: id
  name            TEXT NOT NULL,             -- API: course_name
  city            TEXT,
  state           CHAR(2),
  lat             DOUBLE PRECISION,          -- API: lat
  lon             DOUBLE PRECISION,          -- API: lng
  holes           SMALLINT,
  par             SMALLINT,
  course_type     TEXT,                      -- API: type
  yardage         INTEGER,                   -- API: yardage (longest tee)
  year_built      SMALLINT,
  website         TEXT,
  address         TEXT,
  amenities       TEXT[],                    -- API: facilities._web.amenities
  web_description TEXT,                      -- API: facilities._web.description
  green_fee_note  TEXT,                      -- API: facilities._web.green_fee_note
  source          TEXT NOT NULL,
  fetched_at      TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE TABLE IF NOT EXISTS tee_set (
  course_id     TEXT REFERENCES course ON DELETE CASCADE,
  tee_name      TEXT,
  gender        TEXT,
  course_rating NUMERIC(4,1),
  slope         SMALLINT,
  yardage       INTEGER,                     -- API: yardage
  PRIMARY KEY (course_id, tee_name, gender)
);

CREATE TABLE IF NOT EXISTS hole (
  course_id    TEXT REFERENCES course ON DELETE CASCADE,
  hole_no      SMALLINT CHECK (hole_no BETWEEN 1 AND 18),   -- API: number
  par          SMALLINT,
  yards        INTEGER,                      -- API: yardages (often empty)
  stroke_index SMALLINT,                     -- API: handicap_index
  PRIMARY KEY (course_id, hole_no)
);

CREATE TABLE IF NOT EXISTS climate_norm (
  course_id    TEXT REFERENCES course ON DELETE CASCADE,
  month        SMALLINT CHECK (month BETWEEN 1 AND 12),
  avg_high_f   NUMERIC(5,1),                 -- kept in Fahrenheit, as the API gives it
  avg_low_f    NUMERIC(5,1),
  avg_temp_f   NUMERIC(5,1),
  precip_in    NUMERIC(6,2),                 -- inches
  PRIMARY KEY (course_id, month)
);

-- ---------- unstructured half: documents and chunks ----------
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
  course_name  TEXT,                         -- copied in so keyword search can match it
  doc_type     TEXT NOT NULL,
  ord          INTEGER NOT NULL,
  heading_path TEXT,
  text         TEXT NOT NULL,
  token_count  INTEGER NOT NULL,
  embedding    VECTOR(384),
  tsv          TSVECTOR GENERATED ALWAYS AS
               (to_tsvector('english', coalesce(course_name, '') || ' ' || text)) STORED,
  UNIQUE (doc_id, ord)
);

-- ---------- logging: "why did it say that?" ----------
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