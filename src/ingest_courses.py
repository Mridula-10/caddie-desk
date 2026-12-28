"""Step 3D: load the 50 chosen courses into Postgres.

Safe to run twice: every insert is an upsert (ON CONFLICT ... DO UPDATE).
"""
import json
import time
from pathlib import Path

import httpx

from src.db import connect

DETAIL_URL = "https://api.opengolfapi.org/api/v1/courses/{id}"
RAW_DIR = Path("data/raw")
IDS_FILE = Path("data/course_ids.txt")


def as_dict(value):
    """Real data is ragged: return value if it is a dict, otherwise {}."""
    return value if isinstance(value, dict) else {}


def as_list(value):
    """Return value if it is a list, otherwise []."""
    return value if isinstance(value, list) else []


def load_course(cid, client):
    """Read the saved JSON; download it only if missing."""
    path = RAW_DIR / f"{cid}.json"
    if path.exists():
        return json.loads(path.read_text(encoding="utf-8"))
    time.sleep(0.5)
    r = client.get(DETAIL_URL.format(id=cid))
    r.raise_for_status()
    RAW_DIR.mkdir(parents=True, exist_ok=True)
    path.write_text(r.text, encoding="utf-8")
    return r.json()


def hole_yards(yardages):
    """API 'yardages' is often None; if it is a dict of tee -> yards, take the longest."""
    if isinstance(yardages, dict):
        nums = [v for v in yardages.values() if isinstance(v, (int, float))]
        return int(max(nums)) if nums else None
    if isinstance(yardages, (int, float)):
        return int(yardages)
    return None


def upsert_course(cur, c):
    web = as_dict(as_dict(c.get("facilities")).get("_web"))
    amenities = as_list(web.get("amenities")) or None
    cur.execute("""
        INSERT INTO course (course_id, name, city, state, lat, lon, holes, par,
                            course_type, yardage, year_built, website, address,
                            amenities, web_description, green_fee_note, source)
        VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,'opengolfapi')
        ON CONFLICT (course_id) DO UPDATE SET
            name = EXCLUDED.name, city = EXCLUDED.city, state = EXCLUDED.state,
            lat = EXCLUDED.lat, lon = EXCLUDED.lon, holes = EXCLUDED.holes,
            par = EXCLUDED.par, course_type = EXCLUDED.course_type,
            yardage = EXCLUDED.yardage, year_built = EXCLUDED.year_built,
            website = EXCLUDED.website, address = EXCLUDED.address,
            amenities = EXCLUDED.amenities, web_description = EXCLUDED.web_description,
            green_fee_note = EXCLUDED.green_fee_note, fetched_at = now()
    """, (
        c["id"], c.get("course_name"), c.get("city"), c.get("state"),
        c.get("lat"), c.get("lng"), c.get("holes"), c.get("par"),
        c.get("type"), c.get("yardage"), c.get("year_built"),
        c.get("website"), c.get("address"),
        amenities, web.get("description"), web.get("green_fee_note"),
    ))


def upsert_tees(cur, c):
    n = 0
    for t in as_list(c.get("tees")):
        t = as_dict(t)
        if not t.get("tee_name"):
            continue                      # cannot store a tee with no name
        cur.execute("""
            INSERT INTO tee_set (course_id, tee_name, gender, course_rating, slope, yardage)
            VALUES (%s,%s,%s,%s,%s,%s)
            ON CONFLICT (course_id, tee_name, gender) DO UPDATE SET
                course_rating = EXCLUDED.course_rating,
                slope = EXCLUDED.slope, yardage = EXCLUDED.yardage
        """, (c["id"], t["tee_name"], t.get("gender") or "Unknown",
              t.get("course_rating"), t.get("slope"), t.get("yardage")))
        n += 1
    return n


def upsert_holes(cur, c):
    n = 0
    for h in as_list(c.get("holes_data")):
        h = as_dict(h)
        num = h.get("number")
        if not isinstance(num, int) or not 1 <= num <= 18:
            continue
        cur.execute("""
            INSERT INTO hole (course_id, hole_no, par, yards, stroke_index)
            VALUES (%s,%s,%s,%s,%s)
            ON CONFLICT (course_id, hole_no) DO UPDATE SET
                par = EXCLUDED.par, yards = EXCLUDED.yards,
                stroke_index = EXCLUDED.stroke_index
        """, (c["id"], num, h.get("par"), hole_yards(h.get("yardages")),
              h.get("handicap_index")))
        n += 1
    return n


def upsert_climate(cur, c):
    n = 0
    for m in as_list(as_dict(c.get("climate")).get("monthly")):
        m = as_dict(m)
        if not m.get("month"):
            continue
        cur.execute("""
            INSERT INTO climate_norm (course_id, month, avg_high_f, avg_low_f, avg_temp_f, precip_in)
            VALUES (%s,%s,%s,%s,%s,%s)
            ON CONFLICT (course_id, month) DO UPDATE SET
                avg_high_f = EXCLUDED.avg_high_f, avg_low_f = EXCLUDED.avg_low_f,
                avg_temp_f = EXCLUDED.avg_temp_f, precip_in = EXCLUDED.precip_in
        """, (c["id"], m["month"], m.get("avg_high_f"), m.get("avg_low_f"),
              m.get("avg_temp_f"), m.get("avg_precipitation_in")))
        n += 1
    return n


def main():
    ids = IDS_FILE.read_text(encoding="utf-8").split()
    totals = {"courses": 0, "tees": 0, "holes": 0, "climate": 0}
    tee_counts = []

    with httpx.Client(timeout=30) as client, connect() as conn, conn.cursor() as cur:
        for cid in ids:
            c = load_course(cid, client)
            upsert_course(cur, c)
            t = upsert_tees(cur, c)
            totals["tees"] += t
            tee_counts.append(t)
            totals["holes"] += upsert_holes(cur, c)
            totals["climate"] += upsert_climate(cur, c)
            totals["courses"] += 1
            conn.commit()                 # save after each course
            print(f"  loaded {c.get('course_name')}  ({t} tees)")

    print(f"\n{totals['courses']} courses loaded")
    print(f"{totals['tees']} tee sets (min {min(tee_counts)}, max {max(tee_counts)} per course)")
    print(f"{totals['holes']} holes, {totals['climate']} climate months")


if __name__ == "__main__":
    main()
    