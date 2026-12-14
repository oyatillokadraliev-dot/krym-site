import os
import sqlite3
import requests

DB_PATH = os.path.join(os.path.dirname(__file__), "instance", "krym.db")
TURSO_DATABASE_URL = os.environ.get("TURSO_DATABASE_URL", "").strip()
TURSO_AUTH_TOKEN = os.environ.get("TURSO_AUTH_TOKEN", "").strip()


class TursoRow:
    """Обёртка над строкой ответа Turso, полностью совместимая с sqlite3.Row."""

    def __init__(self, columns, values):
        self._columns = list(columns)
        self._values = list(values)
        self._map = {col: val for col, val in zip(self._columns, self._values)}

    def __getitem__(self, key):
        if isinstance(key, int):
            return self._values[key]
        return self._map[key]

    def __iter__(self):
        return iter(self._values)

    def __len__(self):
        return len(self._values)

    def keys(self):
        return self._columns

    def get(self, key, default=None):
        return self._map.get(key, default)


def _encode_turso_arg(val):
    if val is None:
        return {"type": "null"}
    if isinstance(val, bool):
        return {"type": "integer", "value": "1" if val else "0"}
    if isinstance(val, int):
        return {"type": "integer", "value": str(val)}
    if isinstance(val, float):
        return {"type": "float", "value": val}
    return {"type": "text", "value": str(val)}


def _decode_turso_val(cell):
    if not isinstance(cell, dict):
        return cell
    t = cell.get("type")
    if t == "null":
        return None
    v = cell.get("value")
    if t == "integer" and v is not None:
        return int(v)
    if t == "float" and v is not None:
        return float(v)
    return v


class TursoCursor:
    def __init__(self, conn):
        self._conn = conn
        self._rows = []
        self._idx = 0
        self.lastrowid = None
        self.rowcount = -1

    def execute(self, sql, params=()):
        stmt = {"sql": sql}
        if params:
            stmt["args"] = [_encode_turso_arg(p) for p in params]
        res = self._conn._send_pipeline([{"type": "execute", "stmt": stmt}, {"type": "close"}])[0]
        cols = [c["name"] for c in res.get("cols", [])]
        raw_rows = res.get("rows", [])
        self._rows = [
            TursoRow(cols, [_decode_turso_val(cell) for cell in r])
            for r in raw_rows
        ]
        self._idx = 0
        self.lastrowid = res.get("last_insert_rowid")
        if self.lastrowid is not None:
            try:
                self.lastrowid = int(self.lastrowid)
            except (ValueError, TypeError):
                pass
        self.rowcount = res.get("affected_row_count", len(self._rows))
        return self

    def executemany(self, sql, seq_of_params):
        requests_list = []
        for params in seq_of_params:
            stmt = {"sql": sql, "args": [_encode_turso_arg(p) for p in params]}
            requests_list.append({"type": "execute", "stmt": stmt})
        if requests_list:
            requests_list.append({"type": "close"})
            self._conn._send_pipeline(requests_list)
        return self

    def executescript(self, script):
        # Разбиваем SQL-скрипт на отдельные выражения, убирая однострочные комментарии
        cleaned_lines = []
        for line in script.splitlines():
            stripped = line.strip()
            if not stripped or stripped.startswith("--"):
                continue
            if "--" in line:
                line = line.split("--", 1)[0]
            cleaned_lines.append(line)
        full_sql = "\n".join(cleaned_lines)
        statements = [s.strip() for s in full_sql.split(";") if s.strip()]
        if not statements:
            return self
        reqs = [{"type": "execute", "stmt": {"sql": s}} for s in statements]
        reqs.append({"type": "close"})
        self._conn._send_pipeline(reqs)
        return self

    def fetchone(self):
        if self._idx >= len(self._rows):
            return None
        row = self._rows[self._idx]
        self._idx += 1
        return row

    def fetchall(self):
        res = self._rows[self._idx:]
        self._idx = len(self._rows)
        return res


_TURSO_SESSION = requests.Session()

class TursoConnection:
    def __init__(self, url, token):
        http_url = url.replace("libsql://", "https://").rstrip("/")
        self._endpoint = f"{http_url}/v2/pipeline"
        self._headers = {
            "Authorization": f"Bearer {token}",
            "Content-Type": "application/json",
        }

    def _send_pipeline(self, requests_list):
        global _TURSO_SESSION
        try:
            resp = _TURSO_SESSION.post(
                self._endpoint,
                headers=self._headers,
                json={"requests": requests_list},
                timeout=15,
            )
        except requests.RequestException:
            _TURSO_SESSION = requests.Session()
            resp = _TURSO_SESSION.post(
                self._endpoint,
                headers=self._headers,
                json={"requests": requests_list},
                timeout=15,
            )
        resp.raise_for_status()
        data = resp.json()
        results = []
        for item in data.get("results", []):
            if item.get("type") == "error":
                err = item.get("error", {})
                raise sqlite3.OperationalError(err.get("message", "Turso SQL error"))
            if "response" in item and "result" in item["response"]:
                results.append(item["response"]["result"])
        return results

    def cursor(self):
        return TursoCursor(self)

    def execute(self, sql, params=()):
        cur = self.cursor()
        return cur.execute(sql, params)

    def executemany(self, sql, seq_of_params):
        cur = self.cursor()
        return cur.executemany(sql, seq_of_params)

    def executescript(self, script):
        cur = self.cursor()
        return cur.executescript(script)

    def commit(self):
        # В Turso HTTP pipeline каждый запрос фиксируется автоматически
        pass

    def close(self):
        pass


SCHEMA = """
CREATE TABLE IF NOT EXISTS admin_users (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    username TEXT NOT NULL UNIQUE,
    password_hash TEXT NOT NULL,
    created_at TEXT NOT NULL DEFAULT (datetime('now'))
);

CREATE TABLE IF NOT EXISTS clients (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    name TEXT NOT NULL,
    phone TEXT NOT NULL UNIQUE,
    password_hash TEXT NOT NULL,
    created_at TEXT NOT NULL DEFAULT (datetime('now'))
);

CREATE TABLE IF NOT EXISTS schedule_items (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    branch TEXT NOT NULL CHECK (branch IN ('babajka', 'nachalovskoe')),
    days TEXT NOT NULL,
    time_range TEXT NOT NULL,
    class_name TEXT NOT NULL,
    sort_order INTEGER NOT NULL DEFAULT 0
);

CREATE TABLE IF NOT EXISTS trainers (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    branch TEXT NOT NULL CHECK (branch IN ('babajka', 'nachalovskoe')),
    name TEXT NOT NULL,
    sport TEXT NOT NULL,
    photo_path TEXT,
    bio TEXT,
    sort_order INTEGER NOT NULL DEFAULT 0
);

CREATE TABLE IF NOT EXISTS directions (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    branch TEXT NOT NULL CHECK (branch IN ('babajka', 'nachalovskoe')),
    title TEXT NOT NULL,
    description TEXT,
    sort_order INTEGER NOT NULL DEFAULT 0
);

CREATE TABLE IF NOT EXISTS prices (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    branch TEXT NOT NULL CHECK (branch IN ('babajka', 'nachalovskoe')),
    group_title TEXT NOT NULL,
    title TEXT NOT NULL,
    price TEXT NOT NULL,
    sort_order INTEGER NOT NULL DEFAULT 0
);

CREATE TABLE IF NOT EXISTS integration_trainers (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    branch TEXT NOT NULL CHECK (branch IN ('babajka', 'nachalovskoe')),
    name TEXT NOT NULL,
    phone TEXT,
    password_hash TEXT NOT NULL,
    external_id TEXT,
    created_at TEXT NOT NULL DEFAULT (datetime('now')),
    UNIQUE (branch, external_id)
);

CREATE TABLE IF NOT EXISTS trainings (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    branch TEXT NOT NULL CHECK (branch IN ('babajka', 'nachalovskoe')),
    trainer_id INTEGER REFERENCES integration_trainers(id),
    sport TEXT NOT NULL,
    title TEXT NOT NULL,
    date TEXT NOT NULL,
    start_time TEXT NOT NULL,
    end_time TEXT,
    capacity INTEGER,
    status TEXT NOT NULL DEFAULT 'scheduled' CHECK (status IN ('scheduled', 'cancelled', 'completed')),
    source TEXT NOT NULL DEFAULT 'site' CHECK (source IN ('site', '1c_sync')),
    external_id TEXT,
    synced_at TEXT,
    created_at TEXT NOT NULL DEFAULT (datetime('now')),
    room_title TEXT,
    trainer_name TEXT,
    booking_online INTEGER,
    UNIQUE (branch, external_id)
);

CREATE TABLE IF NOT EXISTS bookings (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    training_id INTEGER NOT NULL REFERENCES trainings(id),
    client_id INTEGER NOT NULL REFERENCES clients(id),
    status TEXT NOT NULL DEFAULT 'confirmed' CHECK (status IN ('confirmed', 'cancelled', 'attended', 'no_show')),
    source TEXT NOT NULL DEFAULT 'site' CHECK (source IN ('site', '1c_sync')),
    external_id TEXT,
    idempotency_key TEXT,
    cancelled_at TEXT,
    created_at TEXT NOT NULL DEFAULT (datetime('now'))
);

CREATE TABLE IF NOT EXISTS attendance (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    booking_id INTEGER NOT NULL REFERENCES bookings(id),
    status TEXT NOT NULL CHECK (status IN ('present', 'absent')),
    marked_by_trainer_id INTEGER REFERENCES integration_trainers(id),
    marked_at TEXT NOT NULL DEFAULT (datetime('now')),
    synced_to_1c INTEGER NOT NULL DEFAULT 0,
    UNIQUE (booking_id)
);

CREATE TABLE IF NOT EXISTS reviews (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    branch TEXT NOT NULL CHECK (branch IN ('babajka', 'nachalovskoe')),
    author_name TEXT NOT NULL,
    text TEXT NOT NULL,
    status TEXT NOT NULL DEFAULT 'published' CHECK (status IN ('published', 'hidden')),
    admin_reply TEXT,
    created_at TEXT NOT NULL DEFAULT (datetime('now'))
);

CREATE TABLE IF NOT EXISTS integration_log (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    branch TEXT,
    method TEXT NOT NULL,
    status TEXT NOT NULL,
    message TEXT,
    created_at TEXT NOT NULL DEFAULT (datetime('now'))
);

CREATE INDEX IF NOT EXISTS idx_trainings_branch_date ON trainings (branch, date);
CREATE INDEX IF NOT EXISTS idx_trainings_trainer ON trainings (trainer_id);
CREATE INDEX IF NOT EXISTS idx_bookings_client ON bookings (client_id);
CREATE INDEX IF NOT EXISTS idx_bookings_training ON bookings (training_id);
CREATE INDEX IF NOT EXISTS idx_attendance_booking ON attendance (booking_id);
CREATE INDEX IF NOT EXISTS idx_reviews_branch_status ON reviews (branch, status);
CREATE INDEX IF NOT EXISTS idx_integration_log_branch_method ON integration_log (branch, method);
"""


def get_connection():
    if TURSO_DATABASE_URL and TURSO_AUTH_TOKEN:
        return TursoConnection(TURSO_DATABASE_URL, TURSO_AUTH_TOKEN)
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    return conn


def _ensure_trainings_1c_columns(conn):
    existing = {row["name"] for row in conn.execute("PRAGMA table_info(trainings)").fetchall()}
    migrations = {
        "room_title": "ALTER TABLE trainings ADD COLUMN room_title TEXT",
        "trainer_name": "ALTER TABLE trainings ADD COLUMN trainer_name TEXT",
        "booking_online": "ALTER TABLE trainings ADD COLUMN booking_online INTEGER",
    }
    for column, ddl in migrations.items():
        if column not in existing:
            conn.execute(ddl)

    existing_bookings = {row["name"] for row in conn.execute("PRAGMA table_info(bookings)").fetchall()}
    if "cancelled_at" not in existing_bookings:
        conn.execute("ALTER TABLE bookings ADD COLUMN cancelled_at TEXT")

    existing_trainers = {row["name"] for row in conn.execute("PRAGMA table_info(integration_trainers)").fetchall()}
    if "is_active" not in existing_trainers:
        conn.execute("ALTER TABLE integration_trainers ADD COLUMN is_active INTEGER NOT NULL DEFAULT 1")


def init_db():
    if not (TURSO_DATABASE_URL and TURSO_AUTH_TOKEN):
        os.makedirs(os.path.dirname(DB_PATH), exist_ok=True)
    conn = get_connection()
    conn.executescript(SCHEMA)
    _ensure_trainings_1c_columns(conn)
    conn.commit()
    conn.close()

def log_integration_call(branch, method, status=None, message=None, request_summary=None, http_status=None, success=None, error_message=None):
    if success is not None and status is None:
        status = "ok" if success else f"error ({http_status or 'net'})"
    if error_message is not None and message is None:
        message = error_message
    if request_summary:
        message = f"{message or ''} | req: {request_summary}".strip(" |")
    conn = get_connection()
    conn.execute(
        "INSERT INTO integration_log (branch, method, status, message) VALUES (?, ?, ?, ?)",
        (branch, method, status or "info", message),
    )
    conn.commit()
    conn.close()
