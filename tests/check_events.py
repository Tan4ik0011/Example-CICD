"""Check documents indexed by a fresh Compose project."""
import json
import sys
import time
from urllib.error import URLError
from urllib.request import urlopen


def documents(pattern):
    with urlopen(f"{sys.argv[1]}/{pattern}/_search?size=10", timeout=5) as response:
        return json.load(response)["hits"]["hits"]


deadline = time.monotonic() + 240
while time.monotonic() < deadline:
    try:
        valid = documents("nginx-access-*")
        rejected = documents("nginx-rejected-*")
        status = f"indexed {len(valid)} valid and {len(rejected)} rejected"
        if len(valid) + len(rejected) >= 4:
            break
    except (URLError, OSError) as error:
        status = str(error)
    time.sleep(2)
else:
    sys.exit(f"Ingestion timed out: {status}")

[event] = valid
assert event["_index"] == "nginx-access-2024.12.31", event
source = event["_source"]
assert source["@timestamp"] == "2024-12-31T22:30:00.000Z", source
expected = dict(method="GET", target="/health?q=1", path="/health",
                http_version="1.1", response=200, status_class="2xx", bytes=42)
assert {key: source["nginx"][key] for key in expected} == expected, source
failures = sorted(tag for hit in rejected for tag in hit["_source"]["tags"]
                  if tag.endswith("failure"))
assert len(rejected) == 3 and failures == [
    "_dateparsefailure", "_grokparsefailure", "_jsonparsefailure"
], rejected
print("Verified field types, UTC index and all three rejection paths.")
