"""SQLite 持久化：quotations 表建表与 CRUD（唯一写入口）。"""

from __future__ import annotations

import json
import os
import sqlite3
from contextlib import closing
from datetime import datetime
from pathlib import Path

from app.config import PROJECT_ROOT

DB_PATH = str(PROJECT_ROOT / "data" / "quotations.db")
DOCS_DIR = str(PROJECT_ROOT / "data" / "docs")

STATUS_PENDING = "待审核"
STATUS_APPROVED = "已通过"
STATUS_REJECTED = "已驳回"
ALL_STATUSES = (STATUS_PENDING, STATUS_APPROVED, STATUS_REJECTED)

_COLUMNS = (
    "quotation_id",
    "customer_code",
    "customer_name",
    "customer_level",
    "items_json",
    "subtotal",
    "combo_factor",
    "total",
    "credit_limit",
    "over_credit",
    "source",
    "status",
    "odoo_order_no",
    "download_url",
    "created_at",
    "reviewed_at",
    "review_note",
)

_CREATE_TABLE_SQL = """
CREATE TABLE IF NOT EXISTS quotations (
  quotation_id TEXT PRIMARY KEY,
  customer_code TEXT NOT NULL,
  customer_name TEXT NOT NULL,
  customer_level TEXT NOT NULL,
  items_json TEXT NOT NULL,
  subtotal TEXT NOT NULL,
  combo_factor TEXT NOT NULL,
  total TEXT NOT NULL,
  credit_limit TEXT NOT NULL,
  over_credit INTEGER NOT NULL DEFAULT 0,
  source TEXT NOT NULL DEFAULT 'workflow',
  status TEXT NOT NULL DEFAULT '待审核',
  odoo_order_no TEXT,
  download_url TEXT,
  created_at TEXT NOT NULL,
  reviewed_at TEXT,
  review_note TEXT
)
"""

_MAX_ID_ATTEMPTS = 1000


def _connect() -> sqlite3.Connection:
    os.makedirs(str(Path(DB_PATH).parent), exist_ok=True)
    conn = sqlite3.connect(DB_PATH, timeout=10)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA journal_mode=WAL")
    return conn


def init_db() -> None:
    with closing(_connect()) as conn:
        conn.execute(_CREATE_TABLE_SQL)
        conn.commit()
    os.makedirs(DOCS_DIR, exist_ok=True)


def _row_to_record(row: sqlite3.Row) -> dict:
    record = dict(row)
    try:
        record["items"] = json.loads(record.get("items_json") or "[]")
    except (TypeError, ValueError):
        record["items"] = []
    record["over_credit"] = bool(record.get("over_credit"))
    return record


def create_quotation(data: dict) -> str:
    now = datetime.now()
    created_at = now.strftime("%Y-%m-%d %H:%M:%S")
    prefix = f"Q{now.strftime('%Y%m%d')}"
    items_json = json.dumps(list(data["items"]), ensure_ascii=False)

    with closing(_connect()) as conn:
        today_count = conn.execute(
            "SELECT COUNT(*) FROM quotations WHERE quotation_id LIKE ?", (f"{prefix}%",)
        ).fetchone()[0]
        sequence = today_count + 1
        for _ in range(_MAX_ID_ATTEMPTS):
            quotation_id = f"{prefix}{sequence:03d}"
            try:
                conn.execute(
                    "INSERT INTO quotations (quotation_id, customer_code, customer_name, customer_level,"
                    " items_json, subtotal, combo_factor, total, credit_limit, over_credit, source,"
                    " status, odoo_order_no, download_url, created_at, reviewed_at, review_note)"
                    " VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, NULL, NULL, ?, NULL, NULL)",
                    (
                        quotation_id,
                        data["customer_code"],
                        data["customer_name"],
                        data["customer_level"],
                        items_json,
                        str(data["subtotal"]),
                        str(data["combo_factor"]),
                        str(data["total"]),
                        str(data["credit_limit"]),
                        1 if data.get("over_credit") else 0,
                        data.get("source") or "workflow",
                        STATUS_PENDING,
                        created_at,
                    ),
                )
                conn.commit()
                return quotation_id
            except sqlite3.IntegrityError:
                sequence += 1
        raise sqlite3.Error(f"生成报价单号失败：{prefix} 当日单据过多")


def get_quotation(quotation_id: str) -> dict | None:
    with closing(_connect()) as conn:
        row = conn.execute(
            "SELECT * FROM quotations WHERE quotation_id = ?", (quotation_id,)
        ).fetchone()
    return _row_to_record(row) if row is not None else None


def list_quotations(status: str | None = None) -> list[dict]:
    sql = "SELECT * FROM quotations"
    params: tuple = ()
    if status and status != "全部":
        sql += " WHERE status = ?"
        params = (status,)
    sql += " ORDER BY created_at DESC, quotation_id DESC"
    with closing(_connect()) as conn:
        rows = conn.execute(sql, params).fetchall()
    return [_row_to_record(row) for row in rows]


def update_quotation(quotation_id: str, fields: dict) -> None:
    if not fields:
        return
    for key in fields:
        if key not in _COLUMNS:
            raise KeyError(key)

    assignments = ", ".join(f"{key} = ?" for key in fields)
    values = [int(value) if key == "over_credit" and isinstance(value, bool) else value
              for key, value in fields.items()]
    with closing(_connect()) as conn:
        conn.execute(
            f"UPDATE quotations SET {assignments} WHERE quotation_id = ?",
            (*values, quotation_id),
        )
        conn.commit()