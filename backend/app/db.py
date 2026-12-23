"""SQLite connection and schema. Every balance mutation uses BEGIN IMMEDIATE."""

from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path
import sqlite3
from typing import Iterator


def utc_now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="microseconds")


def connect(path: Path) -> sqlite3.Connection:
    connection = sqlite3.connect(str(path), timeout=15, isolation_level=None, check_same_thread=False)
    connection.row_factory = sqlite3.Row
    connection.execute("PRAGMA foreign_keys = ON")
    connection.execute("PRAGMA busy_timeout = 15000")
    return connection


@contextmanager
def transaction(path: Path) -> Iterator[sqlite3.Connection]:
    connection = connect(path)
    try:
        connection.execute("BEGIN IMMEDIATE")
        yield connection
        connection.commit()
    except BaseException:
        connection.rollback()
        raise
    finally:
        connection.close()


def init_db(path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    connection = connect(path)
    try:
        connection.execute("PRAGMA journal_mode = WAL")
        connection.executescript(
            """
            CREATE TABLE IF NOT EXISTS users (
                id TEXT PRIMARY KEY,
                email TEXT UNIQUE,
                password_hash TEXT,
                auth_source TEXT NOT NULL DEFAULT 'demo',
                created_at TEXT NOT NULL
            );
            CREATE TABLE IF NOT EXISTS wallets (
                id TEXT PRIMARY KEY,
                user_id TEXT NOT NULL REFERENCES users(id),
                kind TEXT NOT NULL CHECK(kind IN ('main','insufficient_demo')),
                balance INTEGER NOT NULL CHECK(balance >= 0),
                reserved INTEGER NOT NULL DEFAULT 0 CHECK(reserved >= 0),
                CHECK(balance >= reserved),
                UNIQUE(user_id,kind)
            );
            CREATE TABLE IF NOT EXISTS reservations (
                id TEXT PRIMARY KEY,
                wallet_id TEXT NOT NULL REFERENCES wallets(id),
                user_id TEXT NOT NULL REFERENCES users(id),
                categories_json TEXT NOT NULL,
                cost INTEGER NOT NULL CHECK(cost >= 0),
                status TEXT NOT NULL CHECK(status IN ('reserved','committed','released','expired')),
                report_id TEXT,
                created_at TEXT NOT NULL,
                expires_at TEXT NOT NULL,
                completed_at TEXT
            );
            CREATE INDEX IF NOT EXISTS reservations_expiry ON reservations(status,expires_at);
            CREATE INDEX IF NOT EXISTS reservations_user ON reservations(user_id,created_at);
            CREATE TABLE IF NOT EXISTS operation_receipts (
                user_id TEXT NOT NULL REFERENCES users(id),
                operation TEXT NOT NULL,
                request_key TEXT NOT NULL,
                request_hash TEXT NOT NULL,
                response_json TEXT NOT NULL,
                created_at TEXT NOT NULL,
                PRIMARY KEY(user_id,operation,request_key)
            );
            CREATE TABLE IF NOT EXISTS token_transactions (
                id TEXT PRIMARY KEY,
                wallet_id TEXT NOT NULL REFERENCES wallets(id),
                user_id TEXT NOT NULL REFERENCES users(id),
                type TEXT NOT NULL,
                amount INTEGER NOT NULL,
                reserved_delta INTEGER NOT NULL,
                balance_after INTEGER NOT NULL,
                available_after INTEGER NOT NULL,
                reservation_id TEXT REFERENCES reservations(id),
                report_id TEXT,
                created_at TEXT NOT NULL
            );
            CREATE INDEX IF NOT EXISTS token_transactions_user ON token_transactions(user_id,created_at DESC);
            CREATE TABLE IF NOT EXISTS assessments (
                id TEXT PRIMARY KEY,
                user_id TEXT NOT NULL REFERENCES users(id),
                idempotency_key TEXT NOT NULL,
                request_hash TEXT NOT NULL,
                categories_json TEXT NOT NULL,
                mode TEXT NOT NULL CHECK(mode IN ('research','live')),
                environment TEXT NOT NULL,
                evidence_source TEXT,
                evidence_sha256 TEXT,
                original_experiment_at TEXT,
                created_at TEXT NOT NULL,
                started_at TEXT,
                completed_at TEXT,
                processing_duration_ms INTEGER,
                token_cost INTEGER NOT NULL CHECK(token_cost >= 0),
                reservation_id TEXT NOT NULL UNIQUE REFERENCES reservations(id),
                status TEXT NOT NULL CHECK(status IN ('PENDING','PROCESSING','COMPLETED','FAILED','CANCELLED')),
                stage TEXT NOT NULL,
                report_id TEXT,
                error_detail TEXT,
                UNIQUE(user_id,idempotency_key)
            );
            CREATE INDEX IF NOT EXISTS assessments_user_created ON assessments(user_id,created_at DESC);
            CREATE INDEX IF NOT EXISTS assessments_status ON assessments(status,created_at);
            CREATE TABLE IF NOT EXISTS assessment_events (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                assessment_id TEXT NOT NULL REFERENCES assessments(id),
                stage TEXT NOT NULL,
                at TEXT NOT NULL,
                detail TEXT
            );
            CREATE INDEX IF NOT EXISTS assessment_events_assessment ON assessment_events(assessment_id,id);
            CREATE TABLE IF NOT EXISTS assessment_reports (
                id TEXT PRIMARY KEY,
                assessment_id TEXT NOT NULL UNIQUE REFERENCES assessments(id),
                user_id TEXT NOT NULL REFERENCES users(id),
                snapshot_json TEXT NOT NULL,
                pdf_blob BLOB NOT NULL,
                generated_at TEXT NOT NULL
            );
            """
        )
        columns = {row[1] for row in connection.execute("PRAGMA table_info(token_transactions)")}
        if "assessment_id" not in columns:
            connection.execute("ALTER TABLE token_transactions ADD COLUMN assessment_id TEXT REFERENCES assessments(id)")
        connection.execute("PRAGMA user_version = 1")
    finally:
        connection.close()

