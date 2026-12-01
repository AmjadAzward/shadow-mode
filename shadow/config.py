"""Everything tunable lives here. Change a number, restart, done."""
import os

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DB_PATH = os.environ.get("SHADOW_DB", os.path.join(ROOT, "data", "shadow.db"))

LABELS = ["refund", "shipping", "technical", "billing", "account", "escalate"]

LEVELS = ["Observe", "Suggest", "Draft", "Approve", "Undo-window", "Autonomous"]

# Highest autonomy level a category may ever reach. Anything not listed can reach 5.
# refund = money moves, so it never goes past "a person clicks Approve".
# escalate = an unhappy customer, so a person always handles it.
LABEL_MAX_LEVEL = {"refund": 3, "escalate": 2}

# Below this confidence the item goes to the exception queue (levels 3+).
CONF_THRESHOLD = 0.70

# How long an auto-handled reply is held back so it can still be recalled.
HOLD_SECONDS = {4: 60, 5: 0}

# Promotion gates: level -> (min samples, min success rate) measured on the last
# GATE_WINDOW outcomes at that level. The demo values are small so you can see the
# whole ladder in one sitting. For real work use something like 50 / 0.95.
GATES = {
    0: (12, 0.80),   # Observe -> Suggest   : prediction matched what the person did
    1: (12, 0.90),   # Suggest -> Draft     : suggestion accepted
    2: (12, 0.95),   # Draft -> Approve     : draft sent unchanged
    3: (12, 0.98),   # Approve -> Undo      : approved without edits
    4: (15, 1.00),   # Undo -> Autonomous   : nothing recalled or corrected
}
GATE_WINDOW = 25

# Automatic step-back: if the last DEMOTE_WINDOW outcomes at a level (at least
# DEMOTE_MIN of them) succeed less often than DEMOTE_BELOW, drop one level.
DEMOTE_WINDOW = 8
DEMOTE_MIN = 5
DEMOTE_BELOW = 0.80

# Rough minutes of human time each kind of success saves (for the report only).
MINUTES_SAVED = {"auto": 1.5, "approval": 1.0, "draft": 0.75, "suggestion": 0.25}
