"""Exercise a fresh session on the built app with the standard library."""

import json
from http.cookiejar import CookieJar
from urllib.request import HTTPCookieProcessor, Request, build_opener

base = "http://127.0.0.1:8000/"
browser = build_opener(HTTPCookieProcessor(CookieJar()))


def read(path: str, body: dict[str, str] | None = None) -> str:
    request = Request(
        base + path,
        data=json.dumps(body).encode() if body is not None else None,
        headers={"Content-Type": "application/json"},
    )
    with browser.open(request, timeout=20) as response:
        return response.read().decode()


assert "Yearline" in read("")
access = json.loads(read("api/session"))
assert access["mode"] == "fake"
assert json.loads(read("api/login", access["demo"]))["count"] == 0
assert json.loads(read("api/review"))["mode"] == "fake"
assert json.loads(read("api/sample", {}))["count"] == 45
insights = json.loads(read("api/analyze", {}))["insights"]
assert insights
assert "September" in read(
    "api/ask", {"question": "Which months drained me most, and why?"}
)
path = "api/insights/" + insights[0]["id"] + "/challenge"
assert json.loads(read(path, {"note": "Could this be travel?"}))["insights"][0][
    "versions"
][-1]["decision"]
assert json.loads(read("api/plan", {"note": "protect March"}))["plan"]["goals"]
assert json.loads(read("api/story", {"tone": "reflective"}))["story"]
for suffix in ("md", "html"):
    output = read("api/export/" + suffix)
    assert (
        "Highlights" in output
        and "Marlowe" not in output
        and "OrchidVault" not in output
    )
with browser.open(
    Request(base + "api/review", method="DELETE"), timeout=10
) as response:
    assert json.load(response)["deleted"]
assert "demo" in json.loads(read("api/session"))
print("Yearline sample workflow passed.")
