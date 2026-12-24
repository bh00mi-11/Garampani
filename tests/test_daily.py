import unittest
from copy import deepcopy
from collections import Counter
from garam_pani.api import dispatch, MemoryStore
from garam_pani.demo import hostel_fixture
from garam_pani.engine import solve

class DailyTest(unittest.TestCase):
    def setUp(self):
        self.store = MemoryStore()

    def post(self, route, **body):
        return dispatch("POST", "/hostels/girls/rosters/" + route, body, {}, self.store)

    def publish(self):
        status, rec = self.post("approve", base_version=0, plan=hostel_fixture("girls"))
        self.assertEqual(status, 200)
        return rec

    def release(self, rec, rid, reason="cancelled", clock=355, consent=True):
        args = dict(base_version=rec["version"], student_id=rid, reason=reason, clock=clock)
        status, preview = self.post("release-preview", **args)
        self.assertEqual(status, 200, preview)
        self.assertEqual(self.store.read("girls"), rec)
        status, result = self.post("release-confirm", **args, confirmed=True, accepted_offers=preview["offers"] if consent else [])
        self.assertEqual(status, 200, result)
        return preview, result

    def test_fairness_and_day_idempotence(self):
        rec = self.publish()
        self.assertEqual(rec["result"]["waitlisted"], 2)
        missed = {k for k,v in rec["result"]["assignments"].items() if v is None}
        status, nxt = self.post("next-day", base_version=rec["version"], confirmed=True)
        self.assertEqual(status, 200)
        self.assertEqual(nxt["day"], 2)
        self.assertEqual(set(nxt["history"][0]["missed"]), missed)
        self.assertEqual(self.post("next-day", base_version=rec["version"], confirmed=True)[0], 409)
        self.assertEqual(self.post("next-day", base_version=nxt["version"], confirmed=True)[0], 400)
        tampered = deepcopy(nxt["plan"])
        for req in tampered["requests"]: req["history"] = 7
        status, next_rec = self.post("approve", base_version=nxt["version"], plan=tampered)
        self.assertEqual(status, 200)
        self.assertEqual(next_rec["result"]["served"], 9)
        self.assertTrue(all(next_rec["result"]["assignments"][rid] is not None for rid in missed))
        self.assertEqual({r["id"] for r in next_rec["plan"]["requests"] if r["history"]==10}, missed)

    def test_cancellation_recovery_and_consent(self):
        rec = self.publish()
        rid = next(k for k,v in rec["result"]["assignments"].items() if v=="S1")
        prev, updated = self.release(rec, rid)
        self.assertEqual(len(prev["offers"]), 1)
        self.assertEqual(prev["offers"][0]["slot_id"], "S1")
        self.assertEqual(updated["result"]["served"], 9)
        self.assertEqual(updated["result"]["movements"], 0)
        for k,v in rec["result"]["assignments"].items():
            if k!=rid and v is not None: self.assertEqual(updated["result"]["assignments"][k],v)
        self.assertEqual(self.post("approve", base_version=updated["version"], plan=rec["plan"])[0], 400)
        status, nxt = self.post("next-day", base_version=updated["version"], confirmed=True)
        self.assertEqual(status, 200)
        self.assertNotIn(rid, nxt["history"][0]["missed"])
        self.assertIn(rid, {r["id"] for r in nxt["plan"]["requests"]})
        self.assertEqual(self.store.read("boys")["version"], 0)

    def test_confirmed_no_show_before_start(self):
        rec = self.publish()
        rid = next(k for k,v in rec["result"]["assignments"].items() if v=="S1")
        preview, result = self.release(rec, rid, "no_show", 355)
        self.assertEqual(len(preview["offers"]), 1)
        self.assertEqual(result["result"]["served"], 9)
        self.assertEqual(result["result"]["movements"], 0)

    def test_no_consent_and_elapsed_no_show(self):
        rec = self.publish()
        rid = next(k for k,v in rec["result"]["assignments"].items() if v=="S1")
        self.assertEqual(self.post("release-preview", base_version=rec["version"], student_id=rid, reason="no_show", clock=354)[0], 400)
        preview, result = self.release(rec, rid, "no_show", 361)
        self.assertEqual(preview["offers"], [])
        self.assertEqual(result["result"]["served"], 8)
        self.assertTrue(result["plan"]["slots"][0]["closed"])
        self.assertEqual(self.post("release-preview", base_version=result["version"], student_id="F1", reason="cancelled", clock=355)[0], 400)
        rec = self.post("next-day", base_version=result["version"], confirmed=True)[1]
        self.assertNotIn(rid, rec["history"][0]["missed"])
        # New day restores the prior service window, but does not carry yesterday's locks.
        self.assertFalse(rec["plan"]["slots"][0].get("closed"))
        status, rec = self.post("approve", base_version=rec["version"], plan=rec["plan"])
        rid = next(k for k,v in rec["result"]["assignments"].items() if v=="S1")
        preview, result = self.release(rec, rid, consent=False)
        self.assertEqual(len(preview["offers"]), 1)
        self.assertIsNone(result["result"]["assignments"][preview["offers"][0]["student_id"]])

    def test_rotation_equal_cost(self):
        p = {"slots":[{"id":"S","start":360,"end":375,"capacity":1}],"requests":[{"id":str(i),"start":360,"end":375,"history":0} for i in range(4)]}
        winners = []
        for day in range(4):
            p["rotation"]=day
            result=solve(p)
            self.assertEqual(result["served"],1)
            winners.extend(k for k,v in result["assignments"].items() if v)
        self.assertEqual(len(set(winners)),4)

    def test_seven_day_history(self):
        rec=self.publish()
        missed=Counter()
        for _ in range(10):
            for k,v in rec["result"]["assignments"].items():
                if v is None: missed[k]+=1
            status,nxt=self.post("next-day",base_version=rec["version"],confirmed=True)
            self.assertEqual(status,200)
            self.assertLessEqual(len(nxt["history"]),7)
            status,rec=self.post("approve",base_version=nxt["version"],plan=nxt["plan"])
            self.assertEqual(status,200)
            self.assertEqual(rec["result"]["served"],9)
        self.assertEqual(sum(missed.values()),20)
        self.assertEqual(set(missed),{"E1","E2","E3","E4","E5","E6"})
        self.assertLessEqual(max(missed.values()),4)

if __name__=="__main__": unittest.main()
