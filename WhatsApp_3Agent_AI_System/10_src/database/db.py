"""SQLite database layer for WhatsApp_3Agent_AI_System."""
import sqlite3
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
DB_PATH = ROOT / "03_data" / "database" / "whatsapp.db"

SCHEMA = """
CREATE TABLE IF NOT EXISTS imports (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    source_file TEXT NOT NULL,
    file_size INTEGER,
    imported_at TEXT NOT NULL,
    total_messages INTEGER NOT NULL,
    new_messages INTEGER NOT NULL,
    duplicates_skipped INTEGER NOT NULL,
    sale_reports_extracted INTEGER NOT NULL,
    attendance_events_extracted INTEGER NOT NULL
);

CREATE TABLE IF NOT EXISTS messages (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    msg_hash TEXT NOT NULL UNIQUE,
    source_file TEXT NOT NULL,
    msg_ts TEXT,
    msg_date TEXT,
    msg_time TEXT,
    sender TEXT NOT NULL,
    category TEXT NOT NULL,
    body TEXT NOT NULL,
    attachment_name TEXT,
    attachment_ext TEXT,
    latitude REAL,
    longitude REAL,
    map_url TEXT
);

CREATE INDEX IF NOT EXISTS idx_messages_date ON messages(msg_date);
CREATE INDEX IF NOT EXISTS idx_messages_sender ON messages(sender);
CREATE INDEX IF NOT EXISTS idx_messages_category ON messages(category);

CREATE TABLE IF NOT EXISTS sale_reports (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    message_id INTEGER NOT NULL UNIQUE,
    report_date TEXT,
    msg_date TEXT,
    msg_ts TEXT,
    sender TEXT,
    store_name TEXT,
    store_code TEXT,
    brand TEXT,
    staff_name TEXT,
    qty REAL,
    amount REAL,
    target REAL,
    achieve REAL,
    parse_status TEXT NOT NULL,
    FOREIGN KEY (message_id) REFERENCES messages(id)
);

CREATE INDEX IF NOT EXISTS idx_sale_reports_date ON sale_reports(report_date);
CREATE INDEX IF NOT EXISTS idx_sale_reports_store ON sale_reports(store_code);

CREATE TABLE IF NOT EXISTS attendance_events (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    message_id INTEGER NOT NULL UNIQUE,
    event_date TEXT,
    event_time TEXT,
    msg_ts TEXT,
    sender TEXT NOT NULL,
    event_type TEXT NOT NULL,
    latitude REAL,
    longitude REAL,
    map_url TEXT,
    note TEXT,
    FOREIGN KEY (message_id) REFERENCES messages(id)
);

CREATE INDEX IF NOT EXISTS idx_attendance_date ON attendance_events(event_date);
CREATE INDEX IF NOT EXISTS idx_attendance_sender ON attendance_events(sender);

CREATE TABLE IF NOT EXISTS store_aliases (
    alias TEXT PRIMARY KEY,
    store_code TEXT,
    store_name TEXT,
    approved_by TEXT,
    updated_at TEXT
);
"""


def connect(db_path=DB_PATH):
    db_path = Path(db_path)
    db_path.parent.mkdir(parents=True, exist_ok=True)
    con = sqlite3.connect(db_path)
    con.execute("PRAGMA foreign_keys = ON")
    con.executescript(SCHEMA)
    return con
