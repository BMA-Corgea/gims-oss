"""A page on another website can't write to GIMS, and with GIMS_HOST set GIMS answers only to its
own address."""
from __future__ import annotations

import os
import shutil
import subprocess
from pathlib import Path

import pytest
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
    (HOME, {"Origin": "http://["}, False),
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


ADDRESSES = [  # GIMS_HOST, addresses it answers to, addresses it refuses
    (None, ["localhost", "elsewhere.example", "lab-pc:8100", "192.168.1.20:8100", ""], []),  # not set: no check
    ("", ["localhost", "elsewhere.example", "lab-pc:8100", "192.168.1.20:8100", ""], []),
    ("127.0.0.1", ["localhost", "LocalHost:8100", "127.0.0.1", "127.0.0.1:8100", "[::1]", "[::1]:8100"],
     ["elsewhere.example", "elsewhere.example:8100", "localhost.elsewhere.example",
      "192.168.1.20:8100", "[fe80::1]", "", ":8100"]),
    ("Lab-PC", ["lab-pc:8100", "LAB-PC", "localhost:8100"], ["elsewhere.example", "192.168.1.20"]),
    ("192.168.1.20", ["192.168.1.20:8100", "127.0.0.1"], ["192.168.1.21:8100", "lab-pc"]),
    ("fe80::1", ["[fe80::1]:8100", "[::1]"], ["[fe80::2]:8100"]),
    ("0.0.0.0", ["192.168.1.20:8100", "[fe80::1]:8100", "localhost"], ["lab-pc:8100", "1.2.3.4.elsewhere.example", ""]),
    ("::", ["192.168.1.20", "[fe80::1]", "localhost"], ["lab-pc", "elsewhere.example:8100"]),
]


def test_with_gims_host_set_gims_answers_only_to_its_own_address(monkeypatch):
    ran = []
    monkeypatch.setattr(routes_schedules, "_load_schedules", lambda: ran.append(1) or [])
    client = TestClient(app, base_url=HOME)

    for chosen, ours, others in ADDRESSES:
        if chosen is None:
            monkeypatch.delenv("GIMS_HOST", raising=False)
        else:
            monkeypatch.setenv("GIMS_HOST", chosen)
        for host in ours + others:
            ran.clear()
            read = client.get("/api/storage/schedules", headers={"Host": host})
            write = client.post("/api/storage/schedule/tick", headers={"Host": host})

            expected = 200 if host in ours else 403
            assert (read.status_code, write.status_code) == (expected, expected), (chosen, host)
            assert bool(ran) is (host in ours)  # a refused request never reaches the route's code
            if host in others:
                assert "127.0.0.1" in read.json()["message"] and "GIMS_HOST" in read.json()["message"]


@pytest.mark.skipif(shutil.which("bash") is None, reason="start.sh needs bash")
@pytest.mark.parametrize("chosen, told", [(None, "127.0.0.1"), ("", "127.0.0.1"), ("0.0.0.0", "0.0.0.0")])
def test_start_sh_tells_gims_the_address_it_listens_on(tmp_path, chosen, told):
    """The check above is on only when GIMS_HOST reaches the server. Runs the real start.sh next to
    a stand-in python that prints what it was given."""
    shutil.copy(Path(__file__).resolve().parents[1] / "start.sh", tmp_path)
    bin_dir = tmp_path / ".venv" / "bin"
    bin_dir.mkdir(parents=True)
    (bin_dir / "activate").write_text(f'PATH="{tmp_path}/.venv/bin:$PATH"\n')
    (bin_dir / "python").write_text('#!/bin/sh\necho "GIMS_HOST=$GIMS_HOST $*"\n')
    (bin_dir / "python").chmod(0o755)
    env = {k: v for k, v in os.environ.items() if k != "GIMS_HOST"}
    if chosen is not None:
        env["GIMS_HOST"] = chosen

    run = subprocess.run(["bash", str(tmp_path / "start.sh")], env=env, capture_output=True, text=True, timeout=60)

    server = run.stdout.splitlines()[-1]
    assert server.startswith(f"GIMS_HOST={told} -m uvicorn api.app:app --host {told} "), run.stdout + run.stderr
