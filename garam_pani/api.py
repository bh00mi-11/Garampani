"""Framework-free Lambda HTTP handler and approval store."""
from __future__ import annotations
from copy import deepcopy
import base64
import hmac
import json
import os
import threading
import time
import secrets
import hashlib
from datetime import datetime, timezone

from .demo import HOSTELS, hostel_fixture
from .verification import verify, VerificationError
from .recommendations import recommend
from .rooms import fixture as room_fixture, validate_rooms, solve_rooms, room_fcfs, verify_rooms
from .engine import InputError, solve, fcfs, capacity_advisor, alternatives, with_previous, validate


class Conflict(Exception):
    pass


def _empty_record():
    return {"version": 0, "plan": None, "result": None, "day": 1, "history": [], "fairness_history": [], "fairness_enabled": True, "released": {}, "clock": 0}


class MemoryStore:
    """Local development only; process-local state."""
    def __init__(self):
        self._records = {}
        self._lock = threading.Lock()

    def read(self, hostel_id):
        with self._lock:
            return deepcopy(self._records.get(hostel_id, _empty_record()))

    def write(self, hostel_id, expected, record):
        with self._lock:
            if self._records.get(hostel_id, _empty_record())["version"] != expected:
                raise Conflict("Roster changed; reload and preview again.")
            self._records[hostel_id] = deepcopy(record)


def _check_version(body, current):
    if not isinstance(body, dict) or type(body.get("base_version")) is not int or body["base_version"] != current["version"]:
        raise Conflict("Roster changed; reload and preview again.")


def _fair_plan(plan, current):
    plan = deepcopy(plan)
    fairness_enabled = plan.get("fairness_enabled", current.get("fairness_enabled", True)) is not False
    plan["fairness_enabled"] = fairness_enabled
    history = current.get("history", [])[-7:]
    fairness_history = current.get("fairness_history", [])[-7:]
    plan["rotation"] = current.get("day", 1) - 1
    for r in plan["requests"]:
        if not fairness_enabled:
            r["history"] = 0
        elif history:
            r["history"] = sum(r["id"] in day["missed"] for day in history)
        elif fairness_history:
            r["history"] = min(70, sum(day["scores"].get(r["id"], 0) for day in fairness_history))
    return plan


def _metadata(current):
    return {k: deepcopy(current.get(k, default)) for k, default in
            (("day", 1), ("history", []), ("fairness_history", []), ("fairness_enabled", True), ("released", {}), ("clock", 0))}


def _recovery(body, current):
    _check_version(body, current)
    if not current.get("result"):
        raise InputError("Publish a roster before recording a release.")
    rid, reason, clock = body.get("student_id"), body.get("reason"), body.get("clock")
    if not isinstance(rid, str) or rid not in current["result"]["assignments"]:
        raise InputError("Select an active resident.")
    if reason not in ("cancelled", "no_show"):
        raise InputError("Select cancellation or confirmed no-show.")
    if type(clock) is not int or not current.get("clock", 0) <= clock <= 1440:
        raise InputError("Demo time cannot move backwards.")
    previous = current["result"]["assignments"]
    sid = previous[rid]
    original = current["plan"]
    if reason == "no_show":
        if sid is None:
            raise InputError("A waitlisted resident cannot be marked no-show.")
        slot = next(s for s in original["slots"] if s["id"] == sid)
        if clock < max(0, slot["start"] - 5):
            raise InputError("No-show requires the five-minute check-in cutoff; use cancellation before it.")
    elif sid is not None:
        slot = next(s for s in original["slots"] if s["id"] == sid)
        if clock >= slot["start"]:
            raise InputError("After the slot starts, use confirmed no-show if the resident was absent.")
    plan = deepcopy(original)
    plan["requests"] = [r for r in plan["requests"] if r["id"] != rid]
    for slot in plan["slots"]:
        if slot["start"] <= clock:
            slot["closed"] = True
    for r in plan["requests"]:
        r["previous"] = previous[r["id"]]
        r["locked"] = previous[r["id"]] is not None
    result = solve(plan)
    offers = [{"student_id": k, "slot_id": v} for k, v in result["assignments"].items()
              if v is not None and previous[k] is None]
    return plan, result, offers


def _next_day(current, body):
    _check_version(body, current)
    if not current.get("result") or body.get("confirmed") is not True:
        raise InputError("Confirm that the published service day has ended and all absences were recorded.")
    if current.get("day", 1) >= 1000000:
        raise InputError("Demo day limit reached.")
    missed = sorted(rid for rid, sid in current["result"]["assignments"].items() if sid is None)
    meta = _metadata(current)
    meta["history"] = (meta["history"] + [{"day": meta["day"], "missed": missed}])[-7:]
    meta["day"] += 1
    meta["released"], meta["clock"] = {}, 0
    source = deepcopy(current.get("day_plan", current["plan"]))
    for r in source["requests"]:
        r.pop("previous", None)
        r.pop("locked", None)
    source = _fair_plan(source, meta)
    return {**meta, "version": current["version"] + 1, "plan": source, "result": None,
            "last_day": {"day": meta["day"] - 1, "missed": missed,
                         "released": current.get("released", {})}}


def _plan(body, current):
    if not isinstance(body, dict) or not isinstance(body.get("plan"), dict):
        raise InputError("plan object required")
    if type(body.get("base_version")) is not int or body["base_version"] != current["version"]:
        raise Conflict("Roster changed; reload and preview again.")
    if current.get("released"):
        raise InputError("Attendance recovery has begun. Use release controls or close this day.")
    plan = deepcopy(body["plan"])
    validate(plan)
    plan = _fair_plan(plan, current)
    previous = current["result"]["assignments"] if current["result"] else {}
    plan = with_previous(plan, previous)
    # The client is a trusted demo coordinator. Existing locks cannot be
    # removed, and cannot disappear from the request list during repair.
    old_requests = {r["id"]: r for r in (current["plan"] or {}).get("requests", [])}
    incoming = {r["id"]: r for r in plan["requests"]}
    for rid, old in old_requests.items():
        if old.get("locked"):
            if rid not in incoming:
                raise InputError(f"cannot remove locked request {rid}")
            incoming[rid]["locked"] = True
    validate(plan)
    return plan


def dispatch(method, path, body, headers, store, *, token=None):
    """Return (status code, JSON object); API token is coordinator-only."""
    headers = {k.lower(): v for k, v in headers.items()}
    if token and not hmac.compare_digest(headers.get("authorization", ""), "Bearer " + token):
        return 401, {"error": "A valid coordinator token is required."}
    try:
        if method == "GET" and path == "/health":
            return 200, {"status": "ok", "storage": store.__class__.__name__}
        if method == "GET" and path == "/hostels":
            return 200, {"hostels": list(HOSTELS.values()), "synthetic": True}
        # Scope every roster operation server-side, including version checks.
        parts = path.split("/", 3)
        if len(parts) != 4 or parts[1] != "hostels" or parts[2] not in HOSTELS:
            return 404, {"error": "Select a valid hostel."}
        hostel_id, path = parts[2], "/" + parts[3]
        # Alternative room-scenario records are isolated from the operational
        # individual roster (including session namespaces and expiry).
        if method == "GET" and path == "/rooms/demo":
            return 200, {"plan": room_fixture(hostel_id), "current": store.read("rooms#" + hostel_id)}
        if method == "POST" and path in {"/rooms/preview", "/rooms/save"}:
            key = "rooms#" + hostel_id
            current = store.read(key)
            _check_version(body, current)
            plan = validate_rooms(body.get("plan"))
            previous = (current.get("result") or {}).get("assignments", {})
            if any(rid not in {r["id"] for r in plan["rooms"]} for rid, sid in previous.items() if sid is not None):
                raise InputError("Keep previously allocated rooms in the scenario; reset the public demo to start over.")
            result = solve_rooms(plan, previous)
            verification = verify_rooms(plan, result, previous)
            record = {"version": current["version"], "plan": plan, "result": result,
                      "baseline": room_fcfs(plan), "verification": verification}
            if path == "/rooms/save":
                record["version"] += 1
                store.write(key, current["version"], record)
            return 200, record
        if method == "GET" and path == "/demo":
            return 200, {"hostel": HOSTELS[hostel_id], "plan": hostel_fixture(hostel_id),
                         "synthetic": True, "current": store.read(hostel_id)}
        if method == "GET" and path == "/rosters/current":
            return 200, store.read(hostel_id)
        if method == "POST" and path in {"/rosters/release-preview", "/rosters/release-confirm", "/rosters/next-day"}:
            current = store.read(hostel_id)
            if path == "/rosters/next-day":
                record = _next_day(current, body)
            else:
                plan, result, offers = _recovery(body, current)
                if path == "/rosters/release-preview":
                    return 200, {"offers": offers, "result": result, "base_version": current["version"], "verification": verify(plan, result)}
                accepted = body.get("accepted_offers")
                if body.get("confirmed") is not True or not isinstance(accepted, list) or any(o not in offers for o in accepted) or len(accepted) != len({o["student_id"] for o in accepted}):
                    raise InputError("Confirm the release and select only consented replacement offers.")
                accepted_ids = {o["student_id"] for o in accepted}
                # Preserve exact offered slots when only a subset accepts.
                for r in plan["requests"]:
                    accepted_offer = next((o for o in accepted if o["student_id"] == r["id"]), None)
                    if accepted_offer:
                        r["previous"] = accepted_offer["slot_id"]
                        r["locked"] = True
                result = solve(plan, consented_new=accepted_ids)
                verification = verify(plan, result, previous=current["result"]["assignments"],
                                      released=body["student_id"], accepted=accepted, clock=body["clock"])
                result["recovery_note"] = "Only consented offers are published; other residents remain waitlisted."
                meta = _metadata(current)
                meta["released"][body["student_id"]] = {"reason": body["reason"], "clock": body["clock"]}
                meta["clock"] = body["clock"]
                record = {**meta, "version": current["version"] + 1, "plan": plan, "result": result,
                          "day_plan": current.get("day_plan", current["plan"]),
                          "baseline": None, "verification": verification,
                          "recommendations": {"status": "recovery", "options": []},
                          "approved_at": datetime.now(timezone.utc).isoformat()}
            store.write(hostel_id, current["version"], record)
            return 200, record
        if method == "POST" and path in {
            "/rosters/generate", "/rosters/repair", "/rosters/what-if",
            "/rosters/alternatives", "/rosters/approve"
        }:
            current = store.read(hostel_id)
            plan = _plan(body, current)
            if path == "/rosters/what-if":
                return 200, capacity_advisor(plan, increment=body.get("increment", 1))
            if path == "/rosters/alternatives":
                return 200, {"options": alternatives(plan, body.get("student_id"), max_steps=body.get("max_steps", 4))}
            result = solve(plan)
            fairness_improved = []
            if plan.get("fairness_enabled", True) is not False and any(r.get("history", 0) > 0 for r in plan["requests"]):
                unfair = solve({**plan, "fairness_enabled": False})
                rank = {s["id"]: i for i, s in enumerate(plan["slots"])}
                for r in plan["requests"]:
                    rid = r["id"]
                    sid_f, sid_u = result["assignments"].get(rid), unfair["assignments"].get(rid)
                    if sid_f is not None and sid_u is None:
                        fairness_improved.append(rid)
                    elif sid_f is not None and sid_u is not None and r.get("preferred") in rank:
                        pr = rank[r["preferred"]]
                        if abs(rank[sid_f] - pr) < abs(rank[sid_u] - pr):
                            fairness_improved.append(rid)
            verification = verify(plan, result)
            recommendations = recommend(plan, result, HOSTELS[hostel_id]["student"]["id"])
            if path in {"/rosters/generate", "/rosters/repair"}:
                baseline = fcfs(plan, repair=bool(current["result"]))
                return 200, {"base_version": current["version"], "plan": plan, "result": result, "baseline": baseline,
                             "fairness_improved": fairness_improved,
                             "verification": verification, "recommendations": recommendations}
            # Recompute server-side; do not trust client-provided assignments.
            rank = {s["id"]: i for i, s in enumerate(plan["slots"])}
            scores = {}
            for r in plan["requests"]:
                sid = result["assignments"].get(r["id"])
                if sid is None:
                    scores[r["id"]] = 10
                else:
                    pref = r.get("preferred")
                    scores[r["id"]] = abs(rank[sid] - rank[pref]) if pref in rank else 0
            approve_date = body.get("date") or datetime.now(timezone.utc).date().isoformat()
            meta = _metadata(current)
            fh = [entry for entry in meta["fairness_history"] if entry.get("date") != approve_date]
            fh.append({"date": approve_date, "scores": scores})
            meta["fairness_history"] = fh[-7:]
            meta["fairness_enabled"] = bool(plan.get("fairness_enabled", True))
            record = {**meta, "version": current["version"] + 1, "plan": plan, "result": result,
                      "baseline": fcfs(plan, repair=bool(current["result"])),
                      "fairness_improved": fairness_improved,
                      "verification": verification, "recommendations": recommendations,
                      "approved_at": datetime.now(timezone.utc).isoformat()}
            store.write(hostel_id, current["version"], record)
            return 200, record
        return 404, {"error": "Route not found."}
    except VerificationError as exc:
        return 422, {"error": str(exc)}
    except InputError as exc:
        return 400, {"error": str(exc)}
    except Conflict as exc:
        return 409, {"error": str(exc)}


DEMO_LIFETIME = 6 * 60 * 60


class DemoStore:
    """Use a signed session namespace, never the coordinator's record keys."""
    def __init__(self, store, namespace):
        self.store = store
        self.namespace = namespace

    def read(self, hostel_id):
        return self.store.read(self.namespace + "#" + hostel_id)

    def write(self, hostel_id, expected, record):
        self.store.write(self.namespace + "#" + hostel_id, expected, record)


def _demo_signature(payload, key):
    return hmac.new(key.encode(), ("garampaani-demo:" + payload).encode(), hashlib.sha256).hexdigest()


def issue_demo(key):
    payload = str(int(time.time()) + DEMO_LIFETIME) + "." + secrets.token_hex(16)
    return payload + "." + _demo_signature(payload, key)


def demo_namespace(value, key):
    try:
        expires, nonce, signature = value.split(".")
        if len(nonce) != 32 or any(c not in "0123456789abcdef" for c in nonce):
            return None
        if not expires.isascii() or not expires.isdigit() or len(expires) > 12:
            return None
        if int(expires) <= int(time.time()):
            return None
        if not hmac.compare_digest(signature, _demo_signature(expires + "." + nonce, key)):
            return None
        return "demo#" + expires + "#" + nonce
    except (ValueError, TypeError):
        return None


def route_request(method, path, body, headers, store, key):
    if method == "POST" and path == "/demo-session":
        return 200, {"token": issue_demo(key), "expires_in": DEMO_LIFETIME}
    auth = headers.get("authorization", "")
    if auth.startswith("Demo "):
        namespace = demo_namespace(auth[5:], key)
        if namespace is None:
            return 401, {"error": "Demo session expired or invalid. Reset the demo."}
        if isinstance(body, dict) and isinstance(body.get("plan"), dict):
            plan = body["plan"]
            if any(isinstance(plan.get(k), list) and len(plan[k]) > 40 for k in ("slots", "requests")):
                return 400, {"error": "Public demo supports up to 40 slots and residents."}
        return dispatch(method, path, body, headers, DemoStore(store, namespace))
    return dispatch(method, path, body, headers, store, token=key)

