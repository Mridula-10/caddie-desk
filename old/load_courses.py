
import gzip, json, os
import psycopg
from psycopg.types.json import Jsonb
from dotenv import load_dotenv

load_dotenv()
FILE = "data/opengolfapi-us.geojson.gz"

SCHEMA = """
CREATE EXTENSION IF NOT EXISTS vector;

CREATE TABLE IF NOT EXISTS courses (
    id          TEXT PRIMARY KEY,
    name        TEXT,
    city        TEXT,
    state       TEXT,
    latitude    DOUBLE PRECISION,
    longitude   DOUBLE PRECISION,
    holes       INT,
    par         INT,
    website     TEXT,
    phone       TEXT,
    properties  JSONB          -- full original record, nothing lost
);

CREATE TABLE IF NOT EXISTS holes (
    course_id   TEXT REFERENCES courses(id) ON DELETE CASCADE,
    hole_number INT,
    par         INT,
    details     JSONB,
    PRIMARY KEY (course_id, hole_number)
);
"""

def to_int(v):
    try:
        return int(v)
    except (TypeError, ValueError):
        return None

with gzip.open(FILE, "rt", encoding="utf-8") as f:
    features = json.load(f)["features"]

course_rows, hole_rows = [], []
for i, ft in enumerate(features):
    p = ft.get("properties", {}) or {}
    geom = ft.get("geometry") or {}
    lon, lat = (geom.get("coordinates") or [None, None])[:2]
    cid = str(p.get("id") or ft.get("id") or f"row-{i}")

    course_rows.append((
        cid, p.get("name"), p.get("city"), p.get("state"),
        lat, lon, to_int(p.get("holes")), to_int(p.get("par")),
        p.get("website"), p.get("phone"), Jsonb(p),
    ))

    for h in p.get("scorecard") or []:
        n = to_int(h.get("hole"))
        if n is not None:
            hole_rows.append((cid, n, to_int(h.get("par")), Jsonb(h)))

with psycopg.connect(os.environ["DATABASE_URL"]) as conn:
    conn.execute(SCHEMA)
    with conn.cursor() as cur:
        cur.executemany("""
            INSERT INTO courses VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)
            ON CONFLICT (id) DO UPDATE SET
              name=EXCLUDED.name, city=EXCLUDED.city, state=EXCLUDED.state,
              latitude=EXCLUDED.latitude, longitude=EXCLUDED.longitude,
              holes=EXCLUDED.holes, par=EXCLUDED.par, website=EXCLUDED.website,
              phone=EXCLUDED.phone, properties=EXCLUDED.properties
        """, course_rows)
        cur.executemany("""
            INSERT INTO holes VALUES (%s,%s,%s,%s)
            ON CONFLICT (course_id, hole_number) DO UPDATE SET
              par=EXCLUDED.par, details=EXCLUDED.details
        """, hole_rows)

    print("Courses:", conn.execute("SELECT count(*) FROM courses").fetchone()[0])
    print("Holes:  ", conn.execute("SELECT count(*) FROM holes").fetchone()[0])