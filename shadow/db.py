import os
import sqlite3

SCHEMA = """
CREATE TABLE IF NOT EXISTS workflows(
  id INTEGER PRIMARY KEY, name TEXT, level INTEGER DEFAULT 0,
  level_marker INTEGER DEFAULT 0, level_since REAL);
CREATE TABLE IF NOT EXISTS items(
  id INTEGER PRIMARY KEY AUTOINCREMENT, workflow_id INTEGER, sender TEXT, name TEXT,
  subject TEXT, body TEXT, received_at REAL, status TEXT, label TEXT, final_reply TEXT,
  resolved_by TEXT, truth_label TEXT, route_reason TEXT, pinned INTEGER DEFAULT 0,
  follow_up INTEGER NOT NULL DEFAULT 0, internal_note TEXT NOT NULL DEFAULT '');
CREATE TABLE IF NOT EXISTS predictions(
  id INTEGER PRIMARY KEY AUTOINCREMENT, item_id INTEGER, model_n INTEGER, label TEXT,
  confidence REAL, probs TEXT, draft TEXT, reason TEXT, flags TEXT, created_at REAL);
CREATE TABLE IF NOT EXISTS examples(
  id INTEGER PRIMARY KEY AUTOINCREMENT, item_id INTEGER, label TEXT, text TEXT, created_at REAL);
CREATE TABLE IF NOT EXISTS outcomes(
  id INTEGER PRIMARY KEY AUTOINCREMENT, workflow_id INTEGER, item_id INTEGER, level INTEGER,
  ok INTEGER, kind TEXT, ts REAL);
CREATE TABLE IF NOT EXISTS outbox(
  id INTEGER PRIMARY KEY AUTOINCREMENT, item_id INTEGER, to_addr TEXT, subject TEXT, body TEXT,
  status TEXT, release_at REAL, created_at REAL, sent_at REAL);
CREATE TABLE IF NOT EXISTS actions(
  id INTEGER PRIMARY KEY AUTOINCREMENT, item_id INTEGER, outbox_id INTEGER, level INTEGER,
  actor TEXT, plan TEXT, inverse TEXT, status TEXT, created_at REAL);
CREATE TABLE IF NOT EXISTS events(
  id INTEGER PRIMARY KEY AUTOINCREMENT, ts REAL, workflow_id INTEGER, item_id INTEGER,
  type TEXT, message TEXT, payload TEXT);
CREATE INDEX IF NOT EXISTS idx_items_status ON items(status);
CREATE INDEX IF NOT EXISTS idx_events_item ON events(item_id);
CREATE INDEX IF NOT EXISTS idx_outcomes_level ON outcomes(workflow_id, level, id);
"""

TABLES = ["workflows", "items", "predictions", "examples", "outcomes", "outbox", "actions", "events"]


def connect(path):
    if path != ":memory:":
        os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
    conn = sqlite3.connect(path, check_same_thread=False)
    conn.row_factory = sqlite3.Row
    conn.executescript(SCHEMA)
    item_columns = {row["name"] for row in conn.execute("PRAGMA table_info(items)")}
    if "follow_up" not in item_columns:
        conn.execute("ALTER TABLE items ADD COLUMN follow_up INTEGER NOT NULL DEFAULT 0")
    if "internal_note" not in item_columns:
        conn.execute("ALTER TABLE items ADD COLUMN internal_note TEXT NOT NULL DEFAULT ''")
    conn.execute("CREATE INDEX IF NOT EXISTS idx_items_follow_up ON items(follow_up, id)")
    conn.commit()
    return conn
