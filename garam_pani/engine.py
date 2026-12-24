"""Exact integer min-cost flow, no third-party runtime dependencies."""
from __future__ import annotations

from collections import defaultdict, deque
from copy import deepcopy
from dataclasses import dataclass
from heapq import heappop, heappush
from typing import Any

MAX_REQUESTS = 250
MAX_SLOTS = 48
MAX_CAPACITY = 250


class InputError(ValueError):
    """Invalid or inconsistent planning inputs."""


@dataclass
class Edge:
    to: int
    rev: int
    cap: int
    cost: int


class Flow:
    def __init__(self, n: int):
        self.graph: list[list[Edge]] = [[] for _ in range(n)]

    def add(self, u: int, v: int, cap: int, cost: int = 0) -> Edge:
        a = Edge(v, len(self.graph[v]), cap, cost)
        b = Edge(u, len(self.graph[u]), 0, -cost)
        self.graph[u].append(a)
        self.graph[v].append(b)
        return a

    def min_cost(self, source: int, sink: int, amount: int) -> tuple[int, int]:
        """Successive shortest augmenting paths with feasible potentials.

        Initial forward costs are nonnegative. Reverse residual edges allow
        replacing earlier assignments rather than greedily fixing them.
        """
        n = len(self.graph)
        potential = [0] * n
        sent = cost = 0
        while sent < amount:
            dist: list[int | None] = [None] * n
            dist[source] = 0
            parent: list[tuple[int, int] | None] = [None] * n
            heap = [(0, source)]
            while heap:
                d, u = heappop(heap)
                if dist[u] != d:
                    continue
                for i, e in enumerate(self.graph[u]):
                    if not e.cap:
                        continue
                    nd = d + e.cost + potential[u] - potential[e.to]
                    if dist[e.to] is None or nd < dist[e.to]:
                        dist[e.to] = nd
                        parent[e.to] = (u, i)
                        heappush(heap, (nd, e.to))
            if parent[sink] is None:
                break
            for v, d in enumerate(dist):
                if d is not None:
                    potential[v] += d
            delta = amount - sent
            v = sink
            while v != source:
                u, i = parent[v]  # type: ignore[misc]
                delta = min(delta, self.graph[u][i].cap)
                v = u
            v = sink
            while v != source:
                u, i = parent[v]  # type: ignore[misc]
                e = self.graph[u][i]
                e.cap -= delta
                self.graph[v][e.rev].cap += delta
                cost += delta * e.cost
                v = u
            sent += delta
        return sent, cost


def _integer(value: Any, name: str, low: int, high: int) -> int:
    if type(value) is not int or not low <= value <= high:
        raise InputError(f"{name} must be an integer in [{low}, {high}]")
    return value


def _id(value: Any, name: str) -> str:
    if not isinstance(value, str) or not value.strip() or len(value) > 64:
        raise InputError(f"{name} must be a nonempty string of at most 64 characters")
    return value


def validate(plan: dict) -> tuple[list[dict], list[dict]]:
    if not isinstance(plan, dict):
        raise InputError("plan must be an object")
    slots, reqs = plan.get("slots"), plan.get("requests")
    if not isinstance(slots, list) or len(slots) > MAX_SLOTS:
        raise InputError(f"provide at most {MAX_SLOTS} slots")
    if not isinstance(reqs, list) or len(reqs) > MAX_REQUESTS:
        raise InputError(f"provide at most {MAX_REQUESTS} requests")
    slots = deepcopy(slots)
    reqs = deepcopy(reqs)
    seen = set()
    for s in slots:
        if not isinstance(s, dict):
            raise InputError("each slot must be an object")
        sid = _id(s.get("id"), "slot id")
        if sid in seen:
            raise InputError(f"duplicate slot {sid}")
        seen.add(sid)
        start = _integer(s.get("start"), "slot start", 0, 1439)
        end = _integer(s.get("end"), "slot end", 1, 1440)
        if end - start != 15:
            raise InputError("every service slot must be exactly 15 minutes")
        _integer(s.get("capacity"), "capacity", 0, MAX_CAPACITY)
        if type(s.get("closed", False)) is not bool:
            raise InputError("closed must be boolean")
    slots.sort(key=lambda s: (s["start"], s["id"]))
    if any(a["end"] > b["start"] for a, b in zip(slots, slots[1:])):
        raise InputError("service slots must not overlap")
    students = set()
    for r in reqs:
        if not isinstance(r, dict):
            raise InputError("each request must be an object")
        rid = _id(r.get("id"), "student id")
        if rid in students:
            raise InputError(f"duplicate request {rid}")
        students.add(rid)
        if _integer(r.get("start"), "window start", 0, 1439) >= _integer(r.get("end"), "window end", 1, 1440):
            raise InputError(f"invalid availability for {rid}")
        _integer(r.get("history", 0), "history", 0, 70)
        if r.get("preferred") is not None and r["preferred"] not in seen:
            raise InputError(f"unknown preferred slot for {rid}")
        if type(r.get("locked", False)) is not bool:
            raise InputError("locked must be boolean")
        if r.get("locked") and r.get("previous") is None:
            raise InputError(f"locked request {rid} has no previous slot")
        if r.get("previous") is not None and not isinstance(r["previous"], str):
            raise InputError(f"invalid previous slot for {rid}")
    return slots, reqs


def _eligible(r: dict, s: dict) -> bool:
    return not s.get("closed", False) and r["start"] <= s["start"] and s["end"] <= r["end"]


def _weights(n: int, s: int) -> tuple[int, ...]:
    # Bounds U, M, F, D, P. The extra tie ordering is deterministic traversal,
    # not another objective. One higher-priority unit dominates all lower terms.
    bounds = [n, n, 70 * n, n * max(s - 1, 0), n * max(s - 1, 0)]
    result = [0] * 5
    lower = 0
    for i in range(4, -1, -1):
        result[i] = lower + 1
        lower += result[i] * bounds[i]
    return tuple(result)


def _prepare(plan: dict):
    slots, reqs = validate(plan)
    by_slot = {s["id"]: s for s in slots}
    remaining = {s["id"]: s["capacity"] for s in slots}
    locked = {}
    mutable = []
    for r in reqs:
        if r.get("locked"):
            s = by_slot.get(r["previous"])
            if s is None or not (r["start"] <= s["start"] and s["end"] <= r["end"]):
                raise InputError(f"locked assignment for {r['id']} is incompatible; review manually")
            # A closed slot is unavailable to new users, but its prior
            # physical capacity remains relevant for finished/locked service.
            locked[r["id"]] = s["id"]
            remaining[s["id"]] -= 1
            if remaining[s["id"]] < 0:
                raise InputError(f"locked assignments exceed capacity at {s['id']}; review manually")
        else:
            mutable.append(r)
    eligible = {r["id"]: [s["id"] for s in slots if _eligible(r, s)] for r in mutable}
    return slots, reqs, mutable, locked, remaining, eligible


def _terms(r: dict, sid: str | None, rank: dict[str, int], fairness_enabled: bool = True) -> tuple[int, ...]:
    prev = r.get("previous")
    moved = int(prev is not None and prev != sid)
    if sid is None:
        return 1, moved, r.get("history", 0) if fairness_enabled else 0, 0, 0
    displacement = abs(rank[sid] - rank[prev]) if moved and prev in rank else 0
    pref = r.get("preferred")
    preference = abs(rank[sid] - rank[pref]) if pref in rank else 0
    return 0, moved, 0, displacement, preference


def _bottlenecks(mutable: list[dict], assigned: dict, eligible: dict, remaining: dict) -> list[dict]:
    # Traverse alternating residual edges of the chosen maximum matching.
    # Every reachable slot is saturated, otherwise an augmenting path exists.
    occupants = defaultdict(list)
    for r in mutable:
        sid = assigned[r["id"]]
        if sid is not None:
            occupants[sid].append(r["id"])
    witnesses: list[tuple[set[str], set[str]]] = []
    for r in mutable:
        root = r["id"]
        if assigned[root] is not None:
            continue
        a, t = {root}, set()
        queue = deque([root])
        while queue:
            rid = queue.popleft()
            for sid in eligible[rid]:
                if sid in t:
                    continue
                t.add(sid)
                for other in occupants[sid]:
                    if other not in a:
                        a.add(other)
                        queue.append(other)
        # Merge overlapping groups, including through a saturated slot.
        i = 0
        while i < len(witnesses):
            old_a, old_t = witnesses[i]
            if a & old_a or t & old_t:
                a |= old_a
                t |= old_t
                witnesses.pop(i)
                i = 0
            else:
                i += 1
        witnesses.append((a, t))
    out = []
    for a, t in witnesses:
        capacity = sum(remaining[s] for s in t)
        deficit = len(a) - capacity
        if deficit <= 0:
            raise RuntimeError("invalid maximum-matching shortage certificate")
        out.append({
            "students": sorted(a), "slots": sorted(t), "demand": len(a),
            "capacity": capacity, "deficit": deficit,
            "waitlisted": sorted(r for r in a if assigned[r] is None),
            "reason": "no_eligible_slot" if not t else "compatible_capacity_shortage",
        })
    return sorted(out, key=lambda x: (-x["deficit"], x["students"]))


def _report(slots, reqs, mutable, locked, remaining, eligible, assignment, *, explain=True):
    counts = defaultdict(int)
    rank = {s["id"]: i for i, s in enumerate(slots)}
    for sid in assignment.values():
        if sid is not None:
            counts[sid] += 1
    if any(counts[s["id"]] > s["capacity"] for s in slots):
        raise RuntimeError("solver exceeded capacity")
    if any(assignment[r["id"]] is not None and assignment[r["id"]] not in eligible[r["id"]] for r in mutable):
        raise RuntimeError("solver produced an incompatible slot")
    if any(assignment[rid] != sid for rid, sid in locked.items()):
        raise RuntimeError("solver changed a lock")
    terms = [sum(_terms(r, assignment[r["id"]], rank)[k] for r in mutable) for k in range(5)]
    changes = [{"id": r["id"], "from": r.get("previous"), "to": assignment[r["id"]]}
               for r in mutable if r.get("previous") is not None and r["previous"] != assignment[r["id"]]]
    assigned_count = sum(sid is not None for sid in assignment.values())
    return {
        "assignments": assignment, "served": assigned_count, "total": len(reqs),
        "waitlisted": len(reqs) - assigned_count, "movements": terms[1], "changes": changes,
        "coverage": round(100 * assigned_count / len(reqs), 2) if reqs else 100.0,
        "objective": dict(zip(("unassigned", "disruptions", "deprivation", "displacement", "preference"), terms)),
        "slots": [{**s, "assigned": counts[s["id"]]} for s in slots],
        "bottlenecks": _bottlenecks(mutable, assignment, eligible, remaining) if explain else [],
    }


def solve(plan: dict, *, consented_new=None) -> dict:
    slots, reqs, mutable, locked, remaining, eligible = _prepare(plan)
    if consented_new is not None:
        # During recovery, all existing bookings are locked; unconfirmed
        # replacement offers cannot become published bookings.
        eligible = {rid: choices if rid in consented_new else [] for rid, choices in eligible.items()}
    # Stable input-independent tie traversal for otherwise equal choices.
    mutable = sorted(mutable, key=lambda r: r["id"])
    # Rotate deterministic traversal only among equal-cost choices. The
    # objective (coverage, stability, deprivation, preference) is unchanged.
    if mutable:
        offset = _integer(plan.get("rotation", 0), "rotation", 0, 1000000) % len(mutable)
        mutable = mutable[offset:] + mutable[:offset]
    n, s = len(mutable), len(slots)
    rank = {slot["id"]: i for i, slot in enumerate(slots)}
    weights = _weights(n, s)
    source, first_r, first_s, sink = 0, 1, 1 + n, 1 + n + s
    network = Flow(sink + 1)
    references = {}
    fairness_enabled = plan.get("fairness_enabled", True) is not False
    for i, r in enumerate(mutable):
        node = first_r + i
        network.add(source, node, 1)
        for sid in eligible[r["id"]]:
            cost = sum(a * b for a, b in zip(_terms(r, sid, rank, fairness_enabled), weights))
            references[(r["id"], sid)] = network.add(node, first_s + rank[sid], 1, cost)
        cost = sum(a * b for a, b in zip(_terms(r, None, rank, fairness_enabled), weights))
        references[(r["id"], None)] = network.add(node, sink, 1, cost)
    for i, slot in enumerate(slots):
        network.add(first_s + i, sink, remaining[slot["id"]])
    sent, _ = network.min_cost(source, sink, n)
    if sent != n:
        raise RuntimeError("waitlist route failed to carry all requests")
    assignment = dict(locked)
    for r in mutable:
        selected = [sid for sid in [*eligible[r["id"]], None] if references[(r["id"], sid)].cap == 0]
        if len(selected) != 1:
            raise RuntimeError("expected exactly one outcome per request")
        assignment[r["id"]] = selected[0]
    return _report(slots, reqs, mutable, locked, remaining, eligible, assignment)


def fcfs(plan: dict, *, repair: bool = False) -> dict:
    slots, reqs, mutable, locked, remaining, eligible = _prepare(plan)
    assignment = dict(locked)
    remaining = remaining.copy()
    if repair:
        for r in mutable:
            sid = r.get("previous")
            if sid in eligible[r["id"]] and remaining[sid] > 0:
                assignment[r["id"]] = sid
                remaining[sid] -= 1
    for r in mutable:
        if r["id"] in assignment:
            continue
        sid = next((x for x in eligible[r["id"]] if remaining[x] > 0), None)
        assignment[r["id"]] = sid
        if sid is not None:
            remaining[sid] -= 1
    return _report(slots, reqs, mutable, locked, remaining, eligible, assignment, explain=False)


def with_previous(plan: dict, assignments: dict[str, str | None]) -> dict:
    result = deepcopy(plan)
    for r in result["requests"]:
        r["previous"] = assignments.get(r["id"])
    return result


def capacity_advisor(plan: dict, *, increment: int = 1, slot_ids=None) -> dict:
    _integer(increment, "increment", 1, 5)
    baseline = solve(plan)
    stable = with_previous(plan, baseline["assignments"])
    results = []
    for slot in stable["slots"]:
        if slot_ids is not None and slot["id"] not in slot_ids:
            continue
        if slot.get("closed") or slot["capacity"] + increment > MAX_CAPACITY:
            continue
        candidate = deepcopy(stable)
        next(s for s in candidate["slots"] if s["id"] == slot["id"])["capacity"] += increment
        after = solve(candidate)
        results.append({"slot_id": slot["id"], "added": increment, "served": after["served"],
                        "gain": after["served"] - baseline["served"], "movements": after["movements"]})
    results.sort(key=lambda x: (-x["gain"], x["movements"], x["slot_id"]))
    return {"baseline": baseline["served"], "options": results}


def alternatives(plan: dict, student_id: str, *, max_steps: int = 4) -> list[dict]:
    _integer(max_steps, "max_steps", 1, 8)
    baseline = solve(plan)
    if student_id not in baseline["assignments"]:
        raise InputError("unknown student")
    if baseline["assignments"][student_id] is not None:
        return []
    stable = with_previous(plan, baseline["assignments"])
    r = next(r for r in stable["requests"] if r["id"] == student_id)
    if r.get("locked"):
        return []
    # Test smallest extensions. A suggestion is an assumption, not consent.
    options = []
    for steps in range(1, max_steps + 1):
        for left in range(steps + 1):
            right = steps - left
            start, end = r["start"] - 15 * left, r["end"] + 15 * right
            if start < 0 or end > 1440:
                continue
            candidate = deepcopy(stable)
            request = next(x for x in candidate["requests"] if x["id"] == student_id)
            request.update(start=start, end=end)
            after = solve(candidate)
            sid = after["assignments"][student_id]
            if sid is not None and after["served"] > baseline["served"] and after["movements"] == 0:
                options.append({"start": start, "end": end, "slot_id": sid,
                                "gain": after["served"] - baseline["served"], "movements": after["movements"],
                                "extension_minutes": steps * 15})
        if options:
            return sorted(options, key=lambda x: (-x["gain"], x["movements"], x["start"]))
    return []

