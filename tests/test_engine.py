import os, random, sqlite3, sys, tempfile, unittest
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from shadow import config as C
from shadow.brain import NaiveBayes
from shadow.demo_data import make_email
from shadow.db import connect
from shadow.engine import Engine, EngineError
from server import api


def fresh(seed=3):
    t = [0.0]
    e = Engine(":memory:", clock=lambda: t[0], seed=seed)
    return e, t


def trained(e, n=60):
    """Give the model real examples by having a 'person' handle n emails at level 0."""
    e.seed_demo(n)
    while e.qa("SELECT id FROM items WHERE status='pending'"):
        e.demo_human(10, error_rate=0, edit_rate=0)


class DatabaseTests(unittest.TestCase):
    def test_existing_database_gets_follow_up_column(self):
        with tempfile.TemporaryDirectory() as directory:
            path = os.path.join(directory, "legacy.db")
            with sqlite3.connect(path) as legacy:
                legacy.execute("CREATE TABLE items(id INTEGER PRIMARY KEY, status TEXT, pinned INTEGER DEFAULT 0)")

            conn = connect(path)
            columns = {row["name"] for row in conn.execute("PRAGMA table_info(items)")}
            self.assertIn("follow_up", columns)
            self.assertIn("internal_note", columns)
            conn.execute("INSERT INTO items(status) VALUES('pending')")
            defaults = conn.execute("SELECT follow_up, internal_note FROM items").fetchone()
            self.assertEqual((defaults["follow_up"], defaults["internal_note"]), (0, ""))
            conn.close()


class BrainTests(unittest.TestCase):
    def test_classifier_learns(self):
        rng = random.Random(1)
        train = [make_email(rng) for _ in range(150)]
        test = [make_email(rng) for _ in range(150)]
        m = NaiveBayes(C.LABELS).fit([(f"{x['subject']} {x['subject']} {x['body']}", x["truth_label"]) for x in train])
        hits = sum(m.predict(f"{x['subject']} {x['subject']} {x['body']}")["label"] == x["truth_label"] for x in test)
        self.assertGreater(hits / len(test), 0.80)


class LadderTests(unittest.TestCase):
    def test_cannot_promote_without_evidence(self):
        e, _ = fresh()
        e.seed_demo(5)
        with self.assertRaises(EngineError):
            e.promote()

    def test_level0_hides_prediction_and_scores_it(self):
        e, _ = fresh()
        iid = e.seed_demo(1)[0]
        self.assertTrue(e.item_detail(iid)["hidden_prediction"])
        e.resolve(iid, "refund", "x")
        self.assertEqual(e.gate_status()["n"], 1)
        self.assertNotIn("truth_label", e.item_detail(iid)["item"])

    def test_full_climb(self):
        e, t = fresh()
        e.seed_demo(40)
        for _ in range(80):
            if e.level() == 5:
                break
            e.ingest_demo(5)
            e.demo_human(5, error_rate=0.02, edit_rate=0.05)
            t[0] += 100
            e.tick()
            if e.gate_status().get("ready"):
                e.promote()
        self.assertEqual(e.level(), 5)

    def test_refund_never_auto_sent_and_risk_goes_to_person(self):
        e, t = fresh()
        trained(e)
        e.set_level(4, "test", "setup")
        e.seed_demo(60)
        sent = e.qa("SELECT i.label FROM items i JOIN actions a ON a.item_id=i.id WHERE a.actor='engine'")
        self.assertTrue(sent)
        self.assertNotIn("refund", [r["label"] for r in sent])
        self.assertNotIn("escalate", [r["label"] for r in sent])
        self.assertTrue(e.qa("SELECT id FROM items WHERE status='awaiting_approval'"))
        self.assertTrue(e.qa("SELECT id FROM items WHERE status='exception'"))

    def test_undo_inside_hold_window_recalls_reply(self):
        e, t = fresh()
        trained(e)
        e.set_level(4, "test", "setup")
        e.seed_demo(20)
        held = e.qa("SELECT id FROM items WHERE status='held'")
        self.assertTrue(held)
        a = e.q1("SELECT id, outbox_id FROM actions WHERE item_id=?", held[0]["id"])
        r = e.undo(a["id"])
        self.assertTrue(r["recalled"])
        self.assertEqual(e.q1("SELECT status FROM outbox WHERE id=?", a["outbox_id"])["status"], "cancelled")
        self.assertEqual(e.item(held[0]["id"])["status"], "exception")
        with self.assertRaises(EngineError):
            e.undo(a["id"])

    def test_hold_window_releases_after_time(self):
        e, t = fresh()
        trained(e)
        e.set_level(4, "test", "setup")
        e.seed_demo(10)
        self.assertTrue(e.counts()["held"])
        t[0] += C.HOLD_SECONDS[4] + 1
        e.tick()
        self.assertEqual(e.counts()["held"], 0)
        self.assertEqual(e.qa("SELECT COUNT(*) c FROM outbox WHERE status='held'")[0]["c"], 0)

    def test_automatic_demotion_after_repeated_undo(self):
        e, t = fresh()
        trained(e)
        e.set_level(4, "test", "setup")
        e.seed_demo(30)
        for it in e.qa("SELECT id FROM items WHERE status='held'"):
            if e.level() < 4:
                break
            e.undo(e.q1("SELECT id FROM actions WHERE item_id=? AND status='applied'", it["id"])["id"])
        self.assertLess(e.level(), 4)
        self.assertTrue(e.qa("SELECT id FROM events WHERE type='alert'"))

    def test_learning_from_corrections(self):
        e, _ = fresh()
        iid = e.ingest("a@x.com", "Ann Lee", "Weird thing", "my zorblax is broken and I want my money back")
        e.resolve(iid, "technical", "ok")
        j = e.ingest("a@x.com", "Ann Lee", "Weird thing again", "zorblax broken")
        self.assertEqual(e.prediction(j)["label"], "technical")

    def test_follow_up_list_includes_open_and_done_items_and_can_be_cleared(self):
        e, _ = fresh()
        pending = e.ingest("a@x.com", "Ann Lee", "Question", "Need help with my account")
        done = e.ingest("b@x.com", "Sam Lee", "Invoice", "Please explain my invoice")
        e.resolve(done, "billing", "We will review your invoice.")

        e.set_follow_up(pending, True)
        e.set_follow_up(done, True)
        self.assertEqual({item["id"] for item in e.list_items("follow_up")}, {pending, done})
        self.assertEqual(e.counts()["follow_up"], 2)

        e.set_follow_up(pending, False)
        self.assertEqual([item["id"] for item in e.list_items("follow_up")], [done])
        self.assertEqual(e.item(pending)["status"], "pending")
        with self.assertRaises(EngineError):
            e.set_follow_up(done, "false")

    def test_follow_up_api_route(self):
        e, _ = fresh()
        iid = e.ingest("a@x.com", "Ann Lee", "Question", "Need help with my account")
        result = api(e, "POST", f"/items/{iid}/follow-up", {}, {"follow_up": True})
        items = api(e, "GET", "/items", {"status": ["follow_up"]}, {})
        self.assertEqual(result, {"ok": True, "follow_up": True})
        self.assertEqual([item["id"] for item in items], [iid])

    def test_internal_note_is_saved_audited_and_excluded_from_queue_rows(self):
        e, _ = fresh()
        iid = e.ingest("a@x.com", "Ann Lee", "Question", "Need help with my account")

        result = api(e, "POST", f"/items/{iid}/note", {}, {"note": "  Ask billing before replying.  "})
        detail = api(e, "GET", f"/items/{iid}", {}, {})
        self.assertEqual(result, {"ok": True, "note": "Ask billing before replying."})
        self.assertEqual(detail["item"]["internal_note"], "Ask billing before replying.")
        self.assertNotIn("internal_note", e.list_items("pending")[0])
        self.assertEqual(detail["events"][-1]["message"], "Internal note saved")
        self.assertNotIn("Ask billing", detail["events"][-1]["message"])

        api(e, "POST", f"/items/{iid}/note", {}, {"note": ""})
        self.assertEqual(e.item_detail(iid)["item"]["internal_note"], "")
        self.assertEqual(e.item_detail(iid)["events"][-1]["message"], "Internal note cleared")

    def test_internal_note_validates_type_and_size(self):
        e, _ = fresh()
        iid = e.ingest("a@x.com", "Ann Lee", "Question", "Need help with my account")
        with self.assertRaises(EngineError):
            e.set_internal_note(iid, None)
        with self.assertRaises(EngineError):
            e.set_internal_note(iid, "n" * 2001)


if __name__ == "__main__":
    unittest.main(verbosity=2)
