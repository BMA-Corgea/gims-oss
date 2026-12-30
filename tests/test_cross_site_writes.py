"""A page on another website can't write to GIMS through the visitor's browser."""
from __future__ import annotations

from fastapi.testclient import TestClient

from api.app import app
from api.routers.backup import routes_schedules

HOME = "http://127.0.0.1:8000"
LAN = "http://192.168.1.20:8000"
ELSEWHERE = "http://elsewhere.example"

CASES = [  # address GIMS is opened at, what the client sends, may it write?
    (HOME, {"Sec-Fetch-Site": "cross-site", "Origin": ELSEWHERE}, False),
    (HOME, {"Sec-Fetch-Site": "same-site", "Origin": "http://127.0.0.1:9000"}, False),
    (HOME, {"Origin": ELSEWHERE}, False),
    (HOME, {"Origin": "http://127.0.0.1:9000"}, False),
    (HOME, {"Origin": "null"}, False),
    (HOME, {"Sec-Fetch-Site": "same-origin", "Origin": HOME}, True),
    ("http://localhost:8000", {"Origin": "http://localhost:8000"}, True),
    (LAN, {"Origin": LAN}, True),
    (HOME, {}, True),  # a script or a command-line client
]


def test_only_our_own_pages_and_non_browsers_can_write(monkeypatch):
    ran = []
    monkeypatch.setattr(routes_schedules, "_load_schedules", lambda: ran.append(1) or [])

    for address, headers, allowed in CASES:
        ran.clear()
        client = TestClient(app, base_url=address)
        # Any writing route would do; this one takes an empty body, like a bare form's.
        response = client.post("/api/storage/schedule/tick", headers=headers)

        assert response.status_code == (200 if allowed else 403), (address, headers)
        assert bool(ran) is allowed  # a refused write never reaches the route's code
        assert client.get("/launcher", headers=headers).status_code == 200  # reading still works
