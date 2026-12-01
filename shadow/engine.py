"""The autonomy ladder.

Every incoming item gets a prediction. What happens next depends on the workflow's
current level (0-5), the item's confidence, its risk flags and its category cap.
Everything that happens is written to an append-only event log, which is what the
"why" panel and the audit trail read from.
"""
import json
import random
import threading
import time

from . import config as C
from .brain import NaiveBayes, risk_flags
from .db import connect, TABLES
from .demo_data import extract_order, make_email, render_reply

OPEN = ("pending", "exception", "awaiting_approval")


class EngineError(Exception):
    pass


def _norm(s):
    return " ".join((s or "").split())


class Engine:
    def __init__(self, db_path=None, clock=None, seed=7, brain_cls=NaiveBayes):
        self.conn = connect(db_path or C.DB_PATH)
        self.lock = threading.RLock()
        self.clock = clock or time.time
        self.rng = random.Random(seed)
        self.brain_cls = brain_cls
        self._model, self._model_n = None, -1
        r = self.conn.execute("SELECT id FROM workflows LIMIT 1").fetchone()
        self.wid = r["id"] if r else self._new_workflow()

    # ---------- small helpers ----------
    def _new_workflow(self):
        cur = self.conn.execute("INSERT INTO workflows(name,level,level_marker,level_since) VALUES(?,?,?,?)",
                                ("Support email triage", 0, 0, self.clock()))
        self.conn.commit()
        return cur.lastrowid

    def q1(self, sql, *a):
        r = self.conn.execute(sql, a).fetchone()
        return dict(r) if r else None

    def qa(self, sql, *a):
        return [dict(r) for r in self.conn.execute(sql, a).fetchall()]

    def ex(self, sql, *a):
        cur = self.conn.execute(sql, a)
        self.conn.commit()
        return cur

    def log(self, type, message, item_id=None, **payload):
        self.ex("INSERT INTO events(ts,workflow_id,item_id,type,message,payload) VALUES(?,?,?,?,?,?)",
                self.clock(), self.wid, item_id, type, message, json.dumps(payload))

    def level(self):
        return self.q1("SELECT level FROM workflows WHERE id=?", self.wid)["level"]

    def item(self, iid):
        it = self.q1("SELECT * FROM items WHERE id=?", iid)
        if not it:
            raise EngineError(f"item {iid} not found")
        return it

    @staticmethod
    def public_item(it):
        return {k: v for k, v in it.items() if k not in ("truth_label", "internal_note")}

    @staticmethod
    def text_of(it):
        return f"{it['subject']} {it['subject']} {it['body']}"

    # ---------- model + predictions ----------
    def model(self):
        n = self.q1("SELECT COUNT(*) c FROM examples")["c"]
        if n != self._model_n:
            rows = self.qa("SELECT text,label FROM examples ORDER BY id")
            self._model = self.brain_cls(C.LABELS).fit([(r["text"], r["label"]) for r in rows])
            self._model_n = n
        return self._model

    def prediction(self, item_id, refresh=True):
        """Latest prediction. For open items it is recomputed whenever the model has learned something new,
        so 'what would it have done right now' is always honest."""
        it = self.item(item_id)
        last = self.q1("SELECT * FROM predictions WHERE item_id=? ORDER BY id DESC LIMIT 1", item_id)
        model = self.model()
        stale = last is None or (refresh and it["status"] in OPEN and last["model_n"] != self._model_n)
        if stale:
            res = model.predict(self.text_of(it))
            flags = risk_flags(f"{it['subject']} {it['body']}")
            label, conf = res["label"], res["confidence"]
            order = extract_order(f"{it['subject']} {it['body']}")
            draft = render_reply(label, it["name"], order)
            reason = f"Looks like '{label}' ({conf:.0%})"
            if res["evidence"]:
                reason += " because of: " + ", ".join(res["evidence"])
            if res["known_ratio"] < 0.4:
                reason += "; unfamiliar wording"
            if flags:
                reason += "; risk flags: " + ", ".join(flags)
            self.ex("INSERT INTO predictions(item_id,model_n,label,confidence,probs,draft,reason,flags,created_at)"
                    " VALUES(?,?,?,?,?,?,?,?,?)", item_id, self._model_n, label, conf, json.dumps(res["probs"]),
                    draft, reason, json.dumps(flags), self.clock())
            last = self.q1("SELECT * FROM predictions WHERE item_id=? ORDER BY id DESC LIMIT 1", item_id)
        last["probs"] = json.loads(last["probs"])
        last["flags"] = json.loads(last["flags"])
        return last

    # ---------- intake + routing ----------
    def ingest(self, sender, name, subject, body, truth_label=None):
        cur = self.ex("INSERT INTO items(workflow_id,sender,name,subject,body,received_at,status,truth_label)"
                      " VALUES(?,?,?,?,?,?,?,?)", self.wid, sender, name, subject, body, self.clock(), "pending",
                      truth_label)
        iid = cur.lastrowid
        self.log("received", f"Email from {name}: {subject}", iid)
        self.prediction(iid)  # the silent "shadow" prediction
        self.route(iid)
        return iid

    def seed_demo(self, n):
        return [self.ingest(**make_email(self.rng)) for _ in range(n)]

    def _set_status(self, iid, status, why):
        it = self.item(iid)
        if it["status"] == status and it["route_reason"] == why:
            return
        self.ex("UPDATE items SET status=?, route_reason=? WHERE id=?", status, why, iid)
        self.log("routed", why, iid, status=status)

    def route(self, iid):
        it = self.item(iid)
        if it["status"] not in OPEN:
            return
        p = self.prediction(iid)
        level = self.level()
        if level <= 2:
            return self._set_status(iid, "pending", f"Level {level} ({C.LEVELS[level]}): a person handles every item")
        cap = C.LABEL_MAX_LEVEL.get(p["label"], 5)
        eff = min(level, cap)
        if it["pinned"]:
            return self._set_status(iid, "exception", "A person undid an earlier automatic action on this item")
        if p["flags"]:
            return self._set_status(iid, "exception", "Risk flags (" + ", ".join(p["flags"]) + "): a person must decide")
        if p["confidence"] < C.CONF_THRESHOLD:
            return self._set_status(iid, "exception",
                                    f"Confidence {p['confidence']:.0%} is below the {C.CONF_THRESHOLD:.0%} threshold")
        if eff <= 2:
            return self._set_status(iid, "exception", f"'{p['label']}' is capped at level {cap}: a person must handle it")
        if eff == 3:
            why = (f"'{p['label']}' is capped at level 3: needs approval" if cap < level
                   else "Level 3: acts only after a person approves")
            return self._set_status(iid, "awaiting_approval", why)
        hold = C.HOLD_SECONDS.get(level, 0)
        self._apply(iid, p["label"], p["draft"], actor="engine", hold=hold, level=level, why=p["reason"])

    def reroute_open(self):
        for r in self.qa("SELECT id FROM items WHERE status IN ('pending','exception','awaiting_approval') ORDER BY id"):
            self.route(r["id"])

    # ---------- acting (dry-run, apply, undo) ----------
    def dry_run_plan(self, it, label, reply, hold):
        return {
            "changes": [
                {"field": "Category", "from": it["label"] or "(none)", "to": label},
                {"field": f"Reply to {it['sender']}", "from": "(nothing sent)", "to": reply},
                {"field": "Item", "from": it["status"], "to": f"held {hold}s, then sent" if hold else "done"},
            ],
            "undo": f"Can be recalled for {hold}s" if hold else "Cannot be recalled once sent",
            "hold_seconds": hold,
        }

    def dry_run(self, iid):
        it, p = self.item(iid), self.prediction(iid)
        return self.dry_run_plan(it, p["label"], p["draft"], 0)

    def _apply(self, iid, label, reply, actor, hold, level, why):
        it = self.item(iid)
        now = self.clock()
        plan = self.dry_run_plan(it, label, reply, hold)
        ob = self.ex("INSERT INTO outbox(item_id,to_addr,subject,body,status,release_at,created_at,sent_at)"
                     " VALUES(?,?,?,?,?,?,?,?)", iid, it["sender"], "Re: " + it["subject"], reply,
                     "held" if hold else "sent", now + hold, now, None if hold else now).lastrowid
        inverse = {"status": it["status"], "label": it["label"], "outbox_id": ob}
        act = self.ex("INSERT INTO actions(item_id,outbox_id,level,actor,plan,inverse,status,created_at)"
                      " VALUES(?,?,?,?,?,?,?,?)", iid, ob, level, actor, json.dumps(plan), json.dumps(inverse),
                      "applied", now).lastrowid
        status = "held" if hold else "done"
        note = f"Auto-handled at level {level}; reply held {hold}s" if hold else it["route_reason"]
        self.ex("UPDATE items SET label=?, final_reply=?, status=?, resolved_by=?, route_reason=? WHERE id=?",
                label, reply, status, actor, note if actor == "engine" else it["route_reason"], iid)
        if actor == "engine":
            self.log("auto_acted", f"Labelled '{label}' and queued a reply" + (f" (recallable for {hold}s)" if hold else "")
                     + f". Why: {why}", iid, action_id=act, level=level)
        return act

    def undo(self, action_id):
        a = self.q1("SELECT * FROM actions WHERE id=?", action_id)
        if not a:
            raise EngineError("action not found")
        if a["actor"] != "engine":
            raise EngineError("Only automatic actions can be undone")
        if a["status"] != "applied":
            raise EngineError("Already undone")
        ob = self.q1("SELECT * FROM outbox WHERE id=?", a["outbox_id"])
        recalled = ob["status"] == "held"
        if recalled:
            self.ex("UPDATE outbox SET status='cancelled' WHERE id=?", ob["id"])
        inv = json.loads(a["inverse"])
        self.ex("UPDATE actions SET status='undone' WHERE id=?", action_id)
        self.ex("UPDATE items SET label=?, final_reply=NULL, status='exception', resolved_by=NULL, pinned=1,"
                " route_reason=? WHERE id=?", inv["label"], "Undone by a person: needs a decision", a["item_id"])
        self._outcome(a["item_id"], a["level"], 0, "undone")
        note = ("Reply recalled before sending." if recalled
                else "Reply had already been sent, so the customer may need a follow-up.")
        self.log("undone", f"A person undid the automatic action. {note}", a["item_id"], action_id=action_id)
        self._check_demotion()
        return {"ok": True, "recalled": recalled, "note": note}

    def tick(self):
        now = self.clock()
        for ob in self.qa("SELECT * FROM outbox WHERE status='held' AND release_at<=?", now):
            self._release(ob)

    def _release(self, ob):
        self.ex("UPDATE outbox SET status='sent', sent_at=? WHERE id=?", self.clock(), ob["id"])
        a = self.q1("SELECT * FROM actions WHERE outbox_id=?", ob["id"])
        self.ex("UPDATE items SET status='done' WHERE id=? AND status='held'", ob["item_id"])
        self._outcome(ob["item_id"], a["level"], 1, "auto")
        self.log("sent", "Hold window passed with no objection; reply sent", ob["item_id"])

    def release_held_now(self):
        self.ex("UPDATE outbox SET release_at=? WHERE status='held'", self.clock())
        self.tick()

    # ---------- people acting ----------
    def template(self, iid, label):
        it = self.item(iid)
        if label not in C.LABELS:
            raise EngineError("unknown category")
        return render_reply(label, it["name"], extract_order(f"{it['subject']} {it['body']}"))

    def resolve(self, iid, label, reply):
        if label not in C.LABELS:
            raise EngineError("Pick a category first")
        it = self.item(iid)
        if it["status"] not in OPEN:
            raise EngineError("This item is already handled")
        level = self.level()
        p = self.prediction(iid)  # what the system would have done, computed before it learns from this decision
        reply = (reply or "").strip()
        same = p["label"] == label
        unchanged = same and _norm(reply) == _norm(p["draft"])
        kind = ok = None
        if it["status"] == "pending":
            kind, ok = [("agreement", same), ("suggestion", same), ("draft", unchanged)][min(level, 2)]
        elif it["status"] == "awaiting_approval":
            kind, ok = "approval", unchanged
        self.ex("INSERT INTO examples(item_id,label,text,created_at) VALUES(?,?,?,?)", iid, label, self.text_of(it),
                self.clock())
        self._apply(iid, label, reply, actor="human", hold=0, level=level, why="")
        self.ex("UPDATE items SET resolved_by='human' WHERE id=?", iid)
        verb = {None: "Resolved by a person", "agreement": "Prediction " + ("matched" if ok else "missed"),
                "suggestion": "Suggestion " + ("accepted" if ok else "overridden"),
                "draft": "Draft " + ("sent unchanged" if ok else "edited"),
                "approval": "Proposal " + ("approved unchanged" if ok else "changed")}[kind]
        self.log("human_resolved", f"{verb}. Final category '{label}' (system said '{p['label']}', {p['confidence']:.0%})",
                 iid, ok=ok, kind=kind)
        if kind:
            self._outcome(iid, level, 1 if ok else 0, kind)
        self._check_demotion()
        return {"ok": ok, "kind": kind, "predicted": p["label"]}

    def set_follow_up(self, iid, enabled):
        if not isinstance(enabled, bool):
            raise EngineError("follow_up must be a boolean")
        it = self.item(iid)
        value = int(enabled)
        if it["follow_up"] != value:
            self.ex("UPDATE items SET follow_up=? WHERE id=?", value, iid)
            message = "Added to the follow-up list" if enabled else "Removed from the follow-up list"
            self.log("follow_up", message, iid, follow_up=enabled)
        return {"ok": True, "follow_up": enabled}

    def set_internal_note(self, iid, note):
        if not isinstance(note, str):
            raise EngineError("note must be text")
        if len(note) > 2000:
            raise EngineError("note must be 2000 characters or fewer")
        it = self.item(iid)
        note = note.strip()
        if it["internal_note"] != note:
            self.ex("UPDATE items SET internal_note=? WHERE id=?", note, iid)
            message = "Internal note saved" if note else "Internal note cleared"
            self.log("note_updated", message, iid, length=len(note))
        return {"ok": True, "note": note}

    # ---------- outcomes, gates, levels ----------
    def _outcome(self, iid, level, ok, kind):
        self.ex("INSERT INTO outcomes(workflow_id,item_id,level,ok,kind,ts) VALUES(?,?,?,?,?,?)",
                self.wid, iid, level, ok, kind, self.clock())

    def _recent(self, limit):
        w = self.q1("SELECT * FROM workflows WHERE id=?", self.wid)
        rows = self.qa("SELECT ok FROM outcomes WHERE workflow_id=? AND level=? AND id>? ORDER BY id DESC LIMIT ?",
                       self.wid, w["level"], w["level_marker"], limit)
        return [r["ok"] for r in rows]

    def gate_status(self):
        level = self.level()
        if level >= 5:
            return {"level": 5, "final": True}
        need_n, need_rate = C.GATES[level]
        rows = self._recent(C.GATE_WINDOW)
        n = len(rows)
        rate = sum(rows) / n if n else 0.0
        return {"level": level, "next": level + 1, "n": n, "need_n": need_n, "rate": rate, "need_rate": need_rate,
                "ready": n >= need_n and rate >= need_rate - 1e-9, "window": C.GATE_WINDOW}

    def set_level(self, new, actor, why):
        old = self.level()
        marker = self.q1("SELECT COALESCE(MAX(id),0) m FROM outcomes")["m"]
        self.ex("UPDATE workflows SET level=?, level_marker=?, level_since=? WHERE id=?", new, marker, self.clock(), self.wid)
        self.log("level_changed", f"Level {old} ({C.LEVELS[old]}) to {new} ({C.LEVELS[new]}) by {actor}. {why}",
                 old=old, new=new, actor=actor)
        self.reroute_open()

    def promote(self):
        g = self.gate_status()
        if g.get("final"):
            raise EngineError("Already at the highest level")
        if not g["ready"]:
            raise EngineError(f"Not ready: {g['n']}/{g['need_n']} samples at {g['rate']:.0%} (need {g['need_rate']:.0%})")
        self.set_level(g["next"], "a person", f"Gate passed with {g['rate']:.0%} over {g['n']} items.")

    def drop_to(self, level):
        if not (0 <= level < self.level()):
            raise EngineError("Choose a lower level than the current one")
        self.set_level(level, "a person", "Manually stepped back.")

    def _check_demotion(self):
        level = self.level()
        if level < 1:
            return
        rows = self._recent(C.DEMOTE_WINDOW)
        if len(rows) >= C.DEMOTE_MIN and sum(rows) / len(rows) < C.DEMOTE_BELOW:
            rate = sum(rows) / len(rows)
            self.log("alert", f"Accuracy at level {level} fell to {rate:.0%} over the last {len(rows)} items. "
                              f"Stepping back to level {level - 1}.")
            self.set_level(level - 1, "auto-demotion", f"Accuracy fell to {rate:.0%}.")

    # ---------- reads for the UI ----------
    def counts(self):
        c = {s: 0 for s in ("pending", "exception", "awaiting_approval", "held", "done", "follow_up")}
        for r in self.qa("SELECT status, COUNT(*) c FROM items GROUP BY status"):
            c[r["status"]] = r["c"]
        c["follow_up"] = self.q1("SELECT COUNT(*) c FROM items WHERE follow_up=1")["c"]
        return c

    def state(self):
        level = self.level()
        return {"level": level, "level_name": C.LEVELS[level], "levels": C.LEVELS, "labels": C.LABELS,
                "gate": self.gate_status(), "counts": self.counts(), "now": self.clock(),
                "config": {"conf_threshold": C.CONF_THRESHOLD, "hold_seconds": C.HOLD_SECONDS,
                          "label_caps": C.LABEL_MAX_LEVEL}}

    def list_items(self, status, limit=100):
        order = "DESC" if status in ("done", "follow_up") else "ASC"
        level = self.level()
        out = []
        if status == "follow_up":
            items = self.qa(f"SELECT * FROM items WHERE follow_up=1 ORDER BY id {order} LIMIT ?", limit)
        else:
            items = self.qa(f"SELECT * FROM items WHERE status=? ORDER BY id {order} LIMIT ?", status, limit)
        for it in items:
            row = self.public_item(it)
            hidden = it["status"] == "pending" and level == 0
            if not hidden:
                p = self.prediction(it["id"], refresh=it["status"] in OPEN)
                row["suggest"], row["confidence"] = p["label"], p["confidence"]
            if it["status"] == "held":
                a = self.q1("SELECT * FROM actions WHERE item_id=? AND status='applied' ORDER BY id DESC LIMIT 1", it["id"])
                if a:
                    ob = self.q1("SELECT release_at FROM outbox WHERE id=?", a["outbox_id"])
                    row["release_at"] = ob["release_at"]
            out.append(row)
        return out

    def item_detail(self, iid):
        it = self.item(iid)
        level = self.level()
        hidden = it["status"] == "pending" and level == 0
        d = {"item": self.public_item(it), "level": level, "hidden_prediction": hidden, "prediction": None,
             "dry_run": None, "action": None}
        d["item"]["internal_note"] = it["internal_note"]
        if not hidden:
            d["prediction"] = self.prediction(iid)
        if it["status"] == "awaiting_approval":
            d["dry_run"] = self.dry_run(iid)
        a = self.q1("SELECT * FROM actions WHERE item_id=? ORDER BY id DESC LIMIT 1", iid)
        if a:
            ob = self.q1("SELECT status, release_at FROM outbox WHERE id=?", a["outbox_id"])
            d["action"] = {"id": a["id"], "actor": a["actor"], "status": a["status"], "level": a["level"],
                           "outbox": ob["status"], "release_at": ob["release_at"], "plan": json.loads(a["plan"])}
        d["events"] = self.qa("SELECT ts,type,message FROM events WHERE item_id=? ORDER BY id", iid)
        return d

    def events(self, limit=60):
        return self.qa("SELECT id,ts,type,message,item_id FROM events ORDER BY id DESC LIMIT ?", limit)

    def model_rules(self):
        m = self.model()
        return [{"label": l, "words": m.top_words(l), "examples": m.prior[l]} for l in C.LABELS]

    def report(self):
        outs = self.qa("SELECT level, ok, kind FROM outcomes WHERE workflow_id=? ORDER BY id", self.wid)
        by_level = {}
        for o in outs:
            b = by_level.setdefault(o["level"], {"n": 0, "ok": 0})
            b["n"] += 1
            b["ok"] += o["ok"]
        okc = lambda k: sum(1 for o in outs if o["kind"] == k and o["ok"])
        undone = sum(1 for o in outs if o["kind"] == "undone")
        overrides = sum(1 for o in outs if o["kind"] in ("suggestion", "draft", "approval") and not o["ok"])
        minutes = sum(C.MINUTES_SAVED[k] * okc(k) for k in C.MINUTES_SAVED)
        total = self.q1("SELECT COUNT(*) c FROM items")["c"]
        return {
            "total_items": total,
            "handled_by_system": okc("auto"),
            "handled_by_people": self.q1("SELECT COUNT(*) c FROM items WHERE resolved_by='human'")["c"],
            "mistakes_caught": undone + overrides,
            "undone": undone,
            "hours_saved": round(minutes / 60.0, 2),
            "by_level": [{"level": l, "name": C.LEVELS[l], **v} for l, v in sorted(by_level.items())],
            "series": [{"ok": o["ok"], "level": o["level"]} for o in outs[-60:]],
            "gate": self.gate_status(),
        }

    # ---------- demo helpers ----------
    def ingest_demo(self, n):
        return self.seed_demo(n)

    def demo_human(self, count=5, error_rate=0.01, edit_rate=0.02, undo_rate=0.85):
        """Plays the human so you can fast-forward the demo. It knows each email's true category."""
        self.tick()
        undone = 0
        for it in self.qa("SELECT * FROM items WHERE status='held' ORDER BY id"):
            if it["label"] != it["truth_label"] and self.rng.random() < undo_rate:
                a = self.q1("SELECT id FROM actions WHERE item_id=? AND status='applied' ORDER BY id DESC LIMIT 1", it["id"])
                if a:
                    self.undo(a["id"])
                    undone += 1
        handled = 0
        rows = self.qa("SELECT id FROM items WHERE status IN ('exception','awaiting_approval','pending') ORDER BY id LIMIT ?",
                       count)
        for r in rows:
            it = self.item(r["id"])
            if it["status"] not in OPEN:
                continue
            truth = it["truth_label"] or self.prediction(it["id"])["label"]
            label = truth
            if self.rng.random() < error_rate:
                label = self.rng.choice([l for l in C.LABELS if l != truth])
            p = self.prediction(it["id"])
            reply = p["draft"] if label == p["label"] else self.template(it["id"], label)
            if self.rng.random() < edit_rate:
                reply += "\n\nP.S. Let us know if there is anything else."
            self.resolve(it["id"], label, reply)
            handled += 1
        return {"handled": handled, "undone": undone}

    def reset(self):
        for t in TABLES:
            self.conn.execute(f"DELETE FROM {t}")
        self.conn.execute("DELETE FROM sqlite_sequence")
        self.conn.commit()
        self._model_n = -1
        self.wid = self._new_workflow()
