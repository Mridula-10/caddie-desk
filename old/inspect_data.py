import gzip, json, os, urllib.request
from collections import Counter

URL = "https://github.com/opengolfapi/data/releases/latest/download/opengolfapi-us.geojson.gz"
FILE = "data/opengolfapi-us.geojson.gz"

os.makedirs("data", exist_ok=True)
if not os.path.exists(FILE):
    print("Downloading...")
    urllib.request.urlretrieve(URL, FILE)

with gzip.open(FILE, "rt", encoding="utf-8") as f:
    data = json.load(f)

features = data["features"]
print("Total courses:", len(features))

keys = Counter(k for ft in features for k in ft["properties"].keys())
print("\nFields (how many courses have each):")
for k, n in keys.most_common():
    print(f"  {k}: {n}")

print("\nExample course:")
print(json.dumps(features[0], indent=2)[:2000])

