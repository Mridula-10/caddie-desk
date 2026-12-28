import json
import httpx

SEARCH_URL = "https://api.opengolfapi.org/v1/courses/search"
DETAIL_URL = "https://api.opengolfapi.org/api/v1/courses/{id}"

with httpx.Client(timeout=30) as client:
    # Door 1: search
    r = client.get(SEARCH_URL, params={"q": "tierra", "state": "CA"})
    results = r.json()["courses"]
    print("Search found", len(results), "courses")

    # Door 2: full detail of Tierra Del Sol (last result)
    course_id = results[-1]["id"]
    course = client.get(DETAIL_URL.format(id=course_id)).json()

print("Course:", course["course_name"])
print("Number of tees:", len(course["tees"]))
print("Number of holes:", len(course["holes_data"]))
print("FIRST HOLE:", course["holes_data"][0])

# find where the climate months are
for key, value in course.items():
    if isinstance(value, dict):
        for sub, items in value.items():
            if isinstance(items, list) and items and isinstance(items[0], dict) and "month" in items[0]:
                print("CLIMATE IS AT: course['" + key + "']['" + sub + "']")
                print("FIRST MONTH:", items[0])

with open("data/sample_course.json", "w", encoding="utf-8") as f:
    json.dump(course, f, indent=2)
print("Saved to data/sample_course.json")