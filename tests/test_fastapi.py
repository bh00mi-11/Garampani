"""FastAPI + SqlStore integration tests."""
from __future__ import annotations

from copy import deepcopy
from fastapi.testclient import TestClient

from garam_pani import app as app_module
from garam_pani.demo import hostel_fixture
from garam_pani.sql_store import SqlStore


def _make_client(tmp_path):
    db_url = f"sqlite:///{tmp_path / 'test.db'}"
    app_module.STORE = SqlStore(db_url)
    return TestClient(app_module.app), db_url


def test_fastapi_lifecycle_and_restart(tmp_path):
    client, db_url = _make_client(tmp_path)

    # Serve frontend and health
    assert client.get("/").status_code == 200
    assert client.get("/api/health").status_code == 200

    # Load demo fixture
    plan = hostel_fixture("boys")

    # Submit & allocate
    gen = client.post("/api/hostels/boys/rosters/generate", json={"base_version": 0, "plan": plan})
    assert gen.status_code == 200
    assert gen.json()["result"]["served"] > 0

    # Approve
    app_res = client.post("/api/hostels/boys/rosters/approve", json={"base_version": 0, "plan": plan})
    assert app_res.status_code == 200
    assert app_res.json()["version"] == 1

    # Stale version rejected
    stale = client.post("/api/hostels/boys/rosters/approve", json={"base_version": 0, "plan": plan})
    assert stale.status_code == 409

    # Mark a slot broken and propose repair
    broken_plan = deepcopy(plan)
    broken_plan["slots"][0]["closed"] = True
    rep = client.post("/api/hostels/boys/rosters/repair", json={"base_version": 1, "plan": broken_plan})
    assert rep.status_code == 200
    assert rep.json()["base_version"] == 1

    # Data survives a restart (new SqlStore instance on same DB)
    app_module.STORE = SqlStore(db_url)
    client2 = TestClient(app_module.app)
    cur = client2.get("/api/hostels/boys/rosters/current")
    assert cur.status_code == 200
    assert cur.json()["version"] == 1
    assert cur.json()["result"] is not None
