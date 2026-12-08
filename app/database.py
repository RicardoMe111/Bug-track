import os
import sqlite3
from collections.abc import Generator
from pathlib import Path

DATABASE_PATH = Path(
    os.getenv(
        "BUG_TRACKER_DB_PATH",
        Path(__file__).resolve().parent.parent / "data" / "bug_tracker.db",
    )
)

SCHEMA_SQL = """
CREATE TABLE IF NOT EXISTS users (
    id INTEGER PRIMARY KEY,
    username TEXT NOT NULL UNIQUE,
    display_name TEXT NOT NULL,
    role TEXT NOT NULL CHECK (role IN ('submitter', 'admin', 'developer', 'verifier'))
);

CREATE TABLE IF NOT EXISTS bugs (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    title TEXT NOT NULL,
    description TEXT NOT NULL,
    reproduction_steps TEXT NOT NULL,
    expected_result TEXT NOT NULL,
    actual_result TEXT NOT NULL,
    severity TEXT NOT NULL CHECK (severity IN ('致命', '高', '中', '低')),
    status TEXT NOT NULL CHECK (
        status IN ('新建', '已驳回', '已确认', '开发中', '待验证', '重新打开', '已关闭')
    ),
    submitter_id INTEGER NOT NULL REFERENCES users(id),
    assignee_id INTEGER NOT NULL REFERENCES users(id),
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL,
    version INTEGER NOT NULL DEFAULT 1 CHECK (version >= 1)
);

CREATE TABLE IF NOT EXISTS bug_operation_logs (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    bug_id INTEGER NOT NULL REFERENCES bugs(id),
    operator_id INTEGER NOT NULL REFERENCES users(id),
    action TEXT NOT NULL,
    from_status TEXT CHECK (
        from_status IS NULL OR
        from_status IN ('新建', '已驳回', '已确认', '开发中', '待验证', '重新打开', '已关闭')
    ),
    to_status TEXT CHECK (
        to_status IS NULL OR
        to_status IN ('新建', '已驳回', '已确认', '开发中', '待验证', '重新打开', '已关闭')
    ),
    details TEXT,
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS bug_comments (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    bug_id INTEGER NOT NULL REFERENCES bugs(id),
    author_id INTEGER NOT NULL REFERENCES users(id),
    content TEXT NOT NULL,
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS idempotency_records (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    idempotency_key TEXT NOT NULL UNIQUE,
    user_id INTEGER NOT NULL REFERENCES users(id),
    bug_id INTEGER NOT NULL UNIQUE REFERENCES bugs(id),
    response_json TEXT NOT NULL,
    created_at TEXT NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_bugs_status ON bugs(status);
CREATE INDEX IF NOT EXISTS idx_bugs_severity ON bugs(severity);
CREATE INDEX IF NOT EXISTS idx_bugs_submitter ON bugs(submitter_id);
CREATE INDEX IF NOT EXISTS idx_bugs_assignee ON bugs(assignee_id);
CREATE INDEX IF NOT EXISTS idx_bug_logs_bug_id ON bug_operation_logs(bug_id, id);
CREATE INDEX IF NOT EXISTS idx_bug_comments_bug_id ON bug_comments(bug_id, id);
"""

PRESET_USERS = [
    (1, "submit_tester", "提交测试员", "submitter"),
    (2, "admin", "系统管理员", "admin"),
    (3, "developer", "开发人员", "developer"),
    (4, "verify_tester", "验证测试员", "verifier"),
]


def get_connection() -> sqlite3.Connection:
    connection = sqlite3.connect(DATABASE_PATH, timeout=5, check_same_thread=False)
    connection.row_factory = sqlite3.Row
    connection.execute("PRAGMA foreign_keys = ON")
    connection.execute("PRAGMA busy_timeout = 5000")
    return connection


def get_db() -> Generator[sqlite3.Connection, None, None]:
    connection = get_connection()
    try:
        yield connection
    finally:
        connection.close()


def init_db() -> None:
    DATABASE_PATH.parent.mkdir(parents=True, exist_ok=True)
    connection = get_connection()
    try:
        connection.execute("PRAGMA journal_mode = WAL")
        connection.executescript(SCHEMA_SQL)
        connection.executemany(
            "INSERT OR IGNORE INTO users (id, username, display_name, role) VALUES (?, ?, ?, ?)",
            PRESET_USERS,
        )
        connection.commit()
    finally:
        connection.close()
