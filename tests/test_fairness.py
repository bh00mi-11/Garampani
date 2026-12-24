"""Tests for Step 3: Fairness Memory."""
from __future__ import annotations

from copy import deepcopy
from fastapi.testclient import TestClient

from garam_pani import app as app_module
from garam_pani.engine import solve
from garam_pani.sql_store import SqlStore


def _two_student_plan(fairness_enabled=True):
    return {
        "fairness_enabled": fairness_enabled,
        "slots": [{"id": "s1", "start": 360, "end": 375, "capacity": 1}],
        "requests": [
            {"id": "alice", "start": 360, "end": 375, "preferred": "s1"},
            {"id": "bob", "start": 360, "end": 375, "preferred": "s1"},
        ],
    }


def test_same_assigned_count_fairness_on_and_off():
    plan_on = _two_student_plan(fairness_enabled=True)
    plan_on["requests"][0]["history"] = 10
    plan_off = _two_student_plan(fairness_enabled=False)
    plan_off["requests"][0]["history"] = 10

    res_on = solve(plan_on)
    res_off = solve(plan_off)
    assert res_on["served"] == res_off["served"] == 1
    assert res_on["assignments"]["alice"] == "s1"


def test_two_students_one_place_over_14_days(tmp_path):
    db_url = f"sqlite:///{tmp_path / 'fairness14.db'}"
    app_module.STORE = SqlStore(db_url)
    client = TestClient(app_module.app)

    counts = {"alice": 0, "bob": 0}
    for day in range(1, 15):
        date_str = f"2026-12-{day:02d}"
        cur = client.get("/api/hostels/boys/rosters/current").json()
        plan = _two_student_plan(fairness_enabled=True)
        res = client.post(
            "/api/hostels/boys/rosters/approve",
            json={"base_version": cur["version"], "plan": plan, "date": date_str},
        )
        assert res.status_code == 200
        assignments = res.json()["result"]["assignments"]
        for sid, slot in assignments.items():
            if slot is not None:
                counts[sid] += 1
        nxt = client.post(
            "/api/hostels/boys/rosters/next-day",
            json={"base_version": res.json()["version"], "confirmed": True},
        )
        assert nxt.status_code == 200

    assert counts["alice"] == 7
    assert counts["bob"] == 7


def test_repair_approval_same_date_replaces_history_and_survives_restart(tmp_path):
    db_url = f"sqlite:///{tmp_path / 'repair_hist.db'}"
    app_module.STORE = SqlStore(db_url)
    client = TestClient(app_module.app)

    plan = _two_student_plan(fairness_enabled=True)
    res1 = client.post(
        "/api/hostels/boys/rosters/approve",
        json={"base_version": 0, "plan": plan, "date": "2026-12-24"},
    )
    assert res1.status_code == 200
    assert len(res1.json()["fairness_history"]) == 1

    # Approve a repair for the same date -> replaces that day's history, no double count
    res2 = client.post(
        "/api/hostels/boys/rosters/approve",
        json={"base_version": 1, "plan": plan, "date": "2026-12-24"},
    )
    assert res2.status_code == 200
    assert len(res2.json()["fairness_history"]) == 1

    # Restart simulation
    app_module.STORE = SqlStore(db_url)
    client2 = TestClient(app_module.app)
    cur = client2.get("/api/hostels/boys/rosters/current").json()
    assert len(cur["fairness_history"]) == 1
    assert cur["fairness_history"][0]["date"] == "2026-12-24"


def test_unapproved_generate_and_repair_do_not_affect_fairness(tmp_path):
    db_url = f"sqlite:///{tmp_path / 'unapproved.db'}"
    app_module.STORE = SqlStore(db_url)
    client = TestClient(app_module.app)

    plan = _two_student_plan(fairness_enabled=True)
    gen = client.post("/api/hostels/boys/rosters/generate", json={"base_version": 0, "plan": plan})
    assert gen.status_code == 200
    rep = client.post("/api/hostels/boys/rosters/repair", json={"base_version": 0, "plan": plan})
    assert rep.status_code == 200

    cur = client.get("/api/hostels/boys/rosters/current").json()
    assert cur["version"] == 0
    assert cur["fairness_history"] == []


def test_fairness_improved_flag(tmp_path):
    db_url = f"sqlite:///{tmp_path / 'improved.db'}"
    app_module.STORE = SqlStore(db_url)
    client = TestClient(app_module.app)

    plan = _two_student_plan(fairness_enabled=True)
    plan["requests"][1]["history"] = 10  # bob has past dissatisfaction
    gen = client.post("/api/hostels/boys/rosters/generate", json={"base_version": 0, "plan": plan})
    assert gen.status_code == 200
    data = gen.json()
    assert data["result"]["assignments"]["bob"] == "s1"
    assert "bob" in data["fairness_improved"]
    assert "alice" not in data["fairness_improved"]


def test_worse_slot_dissatisfaction_gives_priority_next_day(tmp_path):
    db_url = f"sqlite:///{tmp_path / 'worse_slot.db'}"
    app_module.STORE = SqlStore(db_url)
    client = TestClient(app_module.app)

    # Day 1: alice gets her preferred s1 (score 0); bob gets s2 instead of preferred s1 (score 1)
    plan1 = {
        "fairness_enabled": True,
        "slots": [
            {"id": "s1", "start": 360, "end": 375, "capacity": 1},
            {"id": "s2", "start": 375, "end": 390, "capacity": 1},
        ],
        "requests": [
            {"id": "alice", "start": 360, "end": 390, "preferred": "s1"},
            {"id": "bob", "start": 360, "end": 390, "preferred": "s1"},
        ],
    }
    gen1 = client.post("/api/hostels/boys/rosters/generate", json={"base_version": 0, "plan": plan1})
    assert gen1.status_code == 200
    app1 = client.post("/api/hostels/boys/rosters/approve", json={"base_version": 0, "plan": plan1, "date": "2026-12-01"})
    assert app1.status_code == 200
    scores = app1.json()["fairness_history"][0]["scores"]
    assert scores["alice"] == 0
    assert scores["bob"] == 1

    # Advance to Day 2
    nxt = client.post("/api/hostels/boys/rosters/next-day", json={"base_version": 1, "confirmed": True})
    assert nxt.status_code == 200

    # Day 2: only 1 slot (s1) available; bob has history=1 > alice's 0, so bob gets s1
    plan2 = {
        "fairness_enabled": True,
        "slots": [{"id": "s1", "start": 360, "end": 375, "capacity": 1}],
        "requests": [
            {"id": "alice", "start": 360, "end": 375, "preferred": "s1"},
            {"id": "bob", "start": 360, "end": 375, "preferred": "s1"},
        ],
    }
    gen2 = client.post("/api/hostels/boys/rosters/generate", json={"base_version": nxt.json()["version"], "plan": plan2})
    assert gen2.status_code == 200
    assert gen2.json()["result"]["assignments"]["bob"] == "s1"
    assert gen2.json()["result"]["assignments"]["alice"] is None
