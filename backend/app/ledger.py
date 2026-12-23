"""Atomic token wallet and reservation operations.

The conditional balance update, BEGIN IMMEDIATE lock, and same-transaction
idempotency receipt adapt the implementation in rl-risk-api.zip's
sqlite_token_debit.py. Reservation adds a separate hold before final debit.
"""

from datetime import datetime, timedelta, timezone
import hashlib
import json
from pathlib import Path
import sqlite3
from uuid import uuid4

from .db import transaction, utc_now
from .pricing import calculate_cost


INITIAL_DEMO_BALANCE = 100


class LedgerError(Exception):
    def __init__(self, code: str, message: str, status_code: int = 409):
        self.code = code
        self.message = message
        self.status_code = status_code
        super().__init__(message)


def _wallet(connection: sqlite3.Connection, user_id: str, kind: str = "main") -> sqlite3.Row:
    row = connection.execute("SELECT * FROM wallets WHERE user_id = ? AND kind = ?", (user_id, kind)).fetchone()
    if row is None:
        raise LedgerError("WALLET_NOT_FOUND", "Token wallet not found", 404)
    return row


def _wallet_by_id(connection: sqlite3.Connection, wallet_id: str) -> sqlite3.Row:
    row = connection.execute("SELECT * FROM wallets WHERE id = ?", (wallet_id,)).fetchone()
    if row is None:
        raise LedgerError("WALLET_NOT_FOUND", "Token wallet not found", 404)
    return row


def _record(
    connection: sqlite3.Connection,
    wallet_id: str,
    user_id: str,
    event_type: str,
    amount: int,
    reserved_delta: int,
    reservation_id: str | None = None,
    report_id: str | None = None,
    assessment_id: str | None = None,
) -> None:
    wallet = _wallet_by_id(connection, wallet_id)
    connection.execute(
        """INSERT INTO token_transactions
        (id,wallet_id,user_id,type,amount,reserved_delta,balance_after,available_after,reservation_id,report_id,assessment_id,created_at)
        VALUES(?,?,?,?,?,?,?,?,?,?,?,?)""",
        (
            str(uuid4()), wallet_id, user_id, event_type, amount, reserved_delta,
            wallet["balance"], wallet["balance"] - wallet["reserved"],
            reservation_id, report_id, assessment_id, utc_now(),
        ),
    )


def ensure_wallet(connection: sqlite3.Connection, user_id: str, *, kind: str = "main", initial_balance: int = INITIAL_DEMO_BALANCE) -> sqlite3.Row:
    """Provision a new wallet only when explicitly called by a trusted server path."""
    row = connection.execute("SELECT * FROM wallets WHERE user_id = ? AND kind = ?", (user_id, kind)).fetchone()
    if row is not None:
        return row
    wallet_id = str(uuid4())
    connection.execute(
        "INSERT INTO wallets(id,user_id,kind,balance,reserved) VALUES(?,?,?,?,0)",
        (wallet_id, user_id, kind, initial_balance),
    )
    if initial_balance:
        _record(connection, wallet_id, user_id, "credit", initial_balance, 0)
    return _wallet(connection, user_id, kind)


def _fingerprint(payload: dict) -> str:
    raw = json.dumps(payload, sort_keys=True, separators=(",", ":"), ensure_ascii=True)
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()


def _receipt(connection: sqlite3.Connection, user_id: str, operation: str, key: str, fingerprint: str) -> dict | None:
    row = connection.execute(
        "SELECT request_hash,response_json FROM operation_receipts WHERE user_id = ? AND operation = ? AND request_key = ?",
        (user_id, operation, key),
    ).fetchone()
    if row is None:
        return None
    if row["request_hash"] != fingerprint:
        raise LedgerError("IDEMPOTENCY_CONFLICT", "Idempotency key was used with a different request")
    return json.loads(row["response_json"])


def _save_receipt(connection: sqlite3.Connection, user_id: str, operation: str, key: str, fingerprint: str, response: dict) -> None:
    connection.execute(
        """INSERT INTO operation_receipts(user_id,operation,request_key,request_hash,response_json,created_at)
        VALUES(?,?,?,?,?,?)""",
        (user_id, operation, key, fingerprint, json.dumps(response, sort_keys=True), utc_now()),
    )


def _expire_pending(connection: sqlite3.Connection) -> None:
    now = utc_now()
    pending = connection.execute(
        "SELECT * FROM reservations WHERE status = 'reserved' AND expires_at <= ?", (now,)
    ).fetchall()
    for reservation in pending:
        updated = connection.execute(
            "UPDATE wallets SET reserved = reserved - ? WHERE id = ? AND reserved >= ?",
            (reservation["cost"], reservation["wallet_id"], reservation["cost"]),
        )
        if updated.rowcount != 1:
            raise RuntimeError("Reservation hold invariant violated")
        connection.execute(
            "UPDATE reservations SET status = 'expired', completed_at = ? WHERE id = ?",
            (now, reservation["id"]),
        )
        _record(connection, reservation["wallet_id"], reservation["user_id"], "expire", 0, -reservation["cost"], reservation["id"])


def expire_pending(path: Path) -> None:
    """Commit expired hold releases independently of a later failed request."""
    with transaction(path) as connection:
        _expire_pending(connection)


def get_wallet(path: Path, user_id: str) -> dict:
    expire_pending(path)
    with transaction(path) as connection:
        wallet = _wallet(connection, user_id)
        totals = connection.execute(
            """SELECT COALESCE(SUM(CASE WHEN type='commit' THEN -amount ELSE 0 END),0),
                      SUM(CASE WHEN type='commit' THEN 1 ELSE 0 END),
                      SUM(CASE WHEN type IN ('release','expire') THEN 1 ELSE 0 END)
               FROM token_transactions WHERE wallet_id = ?""",
            (wallet["id"],),
        ).fetchone()
        return {
            "user_id": user_id,
            "balance": wallet["balance"],
            "reserved": wallet["reserved"],
            "available": wallet["balance"] - wallet["reserved"],
            "total_spent": totals[0],
            "completed_transactions": totals[1],
            "released_reservations": totals[2],
        }


def get_history(path: Path, user_id: str, *, limit: int = 100, offset: int = 0) -> dict:
    expire_pending(path)
    with transaction(path) as connection:
        wallet = _wallet(connection, user_id)
        total = connection.execute(
            "SELECT COUNT(*) FROM token_transactions WHERE user_id = ? AND wallet_id = ?",
            (user_id, wallet["id"]),
        ).fetchone()[0]
        rows = connection.execute(
            """SELECT t.id,t.type,t.amount,t.reserved_delta,t.balance_after,t.available_after,
                      t.reservation_id,t.report_id,t.assessment_id,t.created_at,r.categories_json
            FROM token_transactions AS t
            LEFT JOIN reservations AS r ON r.id = t.reservation_id
            WHERE t.user_id = ? AND t.wallet_id = ?
            ORDER BY t.created_at DESC,t.id DESC LIMIT ? OFFSET ?""",
            (user_id, wallet["id"], limit, offset),
        ).fetchall()
        items = []
        for row in rows:
            item = dict(row)
            raw_categories = item.pop("categories_json")
            item["categories"] = json.loads(raw_categories) if raw_categories else []
            item["legacy_billing_demo"] = item["type"] == "commit" and item["assessment_id"] is None
            items.append(item)
        return {"items": items, "total": total, "next_offset": offset + len(rows) if offset + len(rows) < total else None}


def reserve_in_transaction(
    connection: sqlite3.Connection,
    user_id: str,
    categories: list[str],
    key: str,
    *,
    kind: str = "main",
    reservation_minutes: int = 15,
    operation_scope: str | None = None,
) -> dict:
    """Reserve inside a caller-owned transaction for atomic assessment creation."""
    operation = operation_scope or f"reserve:{kind}"
    fingerprint = _fingerprint({"categories": categories})
    previous = _receipt(connection, user_id, operation, key, fingerprint)
    if previous is not None:
        current = connection.execute("SELECT status FROM reservations WHERE id = ?", (previous["reservation_id"],)).fetchone()
        if current is not None:
            previous["status"] = current["status"]
        return previous
    wallet = _wallet(connection, user_id, kind)
    cost = calculate_cost(categories)
    # Adapted from sqlite_token_debit.py: conditional balance guard inside
    # the immediate transaction prevents concurrent overspending.
    updated = connection.execute(
        "UPDATE wallets SET reserved = reserved + ? WHERE id = ? AND balance - reserved >= ?",
        (cost, wallet["id"], cost),
    )
    if updated.rowcount != 1:
        raise LedgerError("INSUFFICIENT_BALANCE", "Insufficient available token balance")
    reservation_id = str(uuid4())
    created_at = utc_now()
    expires_at = (datetime.now(timezone.utc) + timedelta(minutes=reservation_minutes)).isoformat(timespec="microseconds")
    connection.execute(
        """INSERT INTO reservations
        (id,wallet_id,user_id,categories_json,cost,status,created_at,expires_at)
        VALUES(?,?,?,?,?,'reserved',?,?)""",
        (reservation_id, wallet["id"], user_id, json.dumps(categories), cost, created_at, expires_at),
    )
    _record(connection, wallet["id"], user_id, "reserve", 0, cost, reservation_id)
    response = {
        "reservation_id": reservation_id,
        "status": "reserved",
        "cost": cost,
        "categories": categories,
        "created_at": created_at,
        "expires_at": expires_at,
    }
    _save_receipt(connection, user_id, operation, key, fingerprint, response)
    return response


def reserve(path: Path, user_id: str, categories: list[str], key: str, *, kind: str = "main", reservation_minutes: int = 15) -> dict:
    """Create exactly one hold or replay its original receipt."""
    expire_pending(path)
    with transaction(path) as connection:
        return reserve_in_transaction(
            connection, user_id, categories, key, kind=kind,
            reservation_minutes=reservation_minutes,
        )


def settle_in_transaction(
    connection: sqlite3.Connection,
    reservation_id: str,
    key: str,
    operation: str,
    *,
    report_id: str | None = None,
    expected_user_id: str | None = None,
    expected_wallet_kind: str | None = None,
    assessment_id: str | None = None,
) -> dict:
    """Finalize a hold inside the same transaction as its assessment report."""
    if operation not in {"commit", "release"}:
        raise ValueError("Unknown settlement operation")
    fingerprint = _fingerprint({"reservation_id": reservation_id, "report_id": report_id if operation == "commit" else None})
    reservation = connection.execute("SELECT * FROM reservations WHERE id = ?", (reservation_id,)).fetchone()
    if reservation is None or (expected_user_id is not None and reservation["user_id"] != expected_user_id):
        raise LedgerError("RESERVATION_NOT_FOUND", "Reservation not found", 404)
    wallet = _wallet_by_id(connection, reservation["wallet_id"])
    if expected_wallet_kind is not None and wallet["kind"] != expected_wallet_kind:
        raise LedgerError("RESERVATION_NOT_FOUND", "Reservation not found", 404)
    linked = connection.execute("SELECT id FROM assessments WHERE reservation_id = ?", (reservation_id,)).fetchone()
    if linked is not None and assessment_id != linked["id"]:
        raise LedgerError("ASSESSMENT_MANAGED_RESERVATION", "Assessment reservations are settled by the assessment service")
    if linked is None and assessment_id is not None:
        raise LedgerError("ASSESSMENT_NOT_FOUND", "Assessment reservation not found", 404)
    user_id = reservation["user_id"]
    previous = _receipt(connection, user_id, operation, key, fingerprint)
    if previous is not None:
        return previous
    target_status = "committed" if operation == "commit" else "released"
    if reservation["status"] == target_status:
        if operation == "commit" and report_id != reservation["report_id"]:
            raise LedgerError("REPORT_CONFLICT", "Reservation was already committed with a different report ID")
        response = {"reservation_id": reservation_id, "status": target_status, "cost": reservation["cost"], "report_id": reservation["report_id"]}
        _save_receipt(connection, user_id, operation, key, fingerprint, response)
        return response
    if reservation["status"] != "reserved":
        raise LedgerError("INVALID_RESERVATION_STATE", f"Reservation is already {reservation['status']}")
    if reservation["expires_at"] <= utc_now():
        raise LedgerError("INVALID_RESERVATION_STATE", "Reservation has expired")
    if operation == "commit":
        # Final conditional debit is adapted from the original ZIP adapter.
        updated = connection.execute(
            """UPDATE wallets SET balance = balance - ?, reserved = reserved - ?
            WHERE id = ? AND balance >= ? AND reserved >= ?""",
            (reservation["cost"], reservation["cost"], wallet["id"], reservation["cost"], reservation["cost"]),
        )
        amount = -reservation["cost"]
    else:
        updated = connection.execute(
            "UPDATE wallets SET reserved = reserved - ? WHERE id = ? AND reserved >= ?",
            (reservation["cost"], wallet["id"], reservation["cost"]),
        )
        amount = 0
    if updated.rowcount != 1:
        raise RuntimeError("Reservation settlement invariant violated")
    connection.execute(
        "UPDATE reservations SET status = ?, report_id = ?, completed_at = ? WHERE id = ?",
        (target_status, report_id if operation == "commit" else None, utc_now(), reservation_id),
    )
    _record(connection, wallet["id"], user_id, operation, amount, -reservation["cost"], reservation_id, report_id if operation == "commit" else None, assessment_id)
    response = {"reservation_id": reservation_id, "status": target_status, "cost": reservation["cost"], "report_id": report_id if operation == "commit" else None}
    _save_receipt(connection, user_id, operation, key, fingerprint, response)
    return response


def _settle_once(
    path: Path,
    reservation_id: str,
    key: str,
    operation: str,
    *,
    report_id: str | None = None,
    expected_user_id: str | None = None,
    expected_wallet_kind: str | None = None,
) -> dict:
    with transaction(path) as connection:
        return settle_in_transaction(
            connection, reservation_id, key, operation, report_id=report_id,
            expected_user_id=expected_user_id,
            expected_wallet_kind=expected_wallet_kind,
        )


def settle(
    path: Path,
    reservation_id: str,
    key: str,
    operation: str,
    *,
    report_id: str | None = None,
    expected_user_id: str | None = None,
    expected_wallet_kind: str | None = None,
) -> dict:
    """Persist expired releases even if the requested settlement fails."""
    expire_pending(path)
    try:
        return _settle_once(
            path, reservation_id, key, operation, report_id=report_id,
            expected_user_id=expected_user_id,
            expected_wallet_kind=expected_wallet_kind,
        )
    except LedgerError:
        # Handles the narrow race where the deadline passes after preflight.
        expire_pending(path)
        raise

