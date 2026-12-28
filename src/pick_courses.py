"""Step 3C: choose 50 complete courses and save their ids."""
import json
import time
from pathlib import Path

import httpx

STATE_URL = "https://api.opengolfapi.org/v1/courses/state/{state}"
DETAIL_URL = "https://api.opengolfapi.org/api/v1/courses/{id}"

TARGETS = {"CA": 20, "AZ": 15, "NV": 15}   # 50 in total
RAW_DIR = Path("data/raw")
IDS_FILE = Path("data/course_ids.txt")
PAUSE = 0.5                                 # seconds between requests: be polite


def find_list(data):
    if isinstance(data, list):
        return data
    for key in ("courses", "results", "data", "items"):
        if isinstance(data.get(key), list):
            return data[key]
    return []


def why_incomplete(c):
    if (c.get("course_name") or "").startswith("#"):
        return "not a real course name"
    if c.get("holes") != 18:
        return f"holes={c.get('holes')}"
    if len(c.get("holes_data") or []) != 18:
        return "no 18-hole scorecard"
    if c.get("par") is None:
        return "no par"
    tees = [t for t in (c.get("tees") or []) if t.get("slope")]
    if not tees:
        return "no tees with slope"
    months = (c.get("climate") or {}).get("monthly") or []
    if len(months) != 12:
        return "no 12-month climate"
    return None


def main():
    RAW_DIR.mkdir(parents=True, exist_ok=True)
    chosen = []

    with httpx.Client(timeout=30) as client:
        for state, want in TARGETS.items():
            r = client.get(STATE_URL.format(state=state))
            r.raise_for_status()
            candidates = find_list(r.json())
            candidates.sort(key=lambda c: (c.get("name") or c.get("course_name") or ""))
            print(f"\n{state}: {len(candidates)} courses listed, need {want}")

            got = 0
            for cand in candidates:
                if got >= want:
                    break
                cid = cand["id"]
                time.sleep(PAUSE)
                d = client.get(DETAIL_URL.format(id=cid))
                if d.status_code != 200:
                    print(f"  skip {cid}: HTTP {d.status_code}")
                    continue
                course = d.json()
                reason = why_incomplete(course)
                name = course.get("course_name")
                if reason:
                    print(f"  skip  {name}: {reason}")
                    continue
                (RAW_DIR / f"{cid}.json").write_text(json.dumps(course, indent=2), encoding="utf-8")
                chosen.append(cid)
                got += 1
                print(f"  KEEP  {name}  ({got}/{want})")

            if got < want:
                print(f"  WARNING: only found {got} complete courses in {state}")

    IDS_FILE.write_text("\n".join(chosen) + "\n", encoding="utf-8")
    print(f"\nDone: {len(chosen)} course ids saved to {IDS_FILE}")


if __name__ == "__main__":
    main()