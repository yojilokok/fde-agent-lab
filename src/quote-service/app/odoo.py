"""Odoo JSON-RPC 客户端（C-ODOO@1）。"""

from __future__ import annotations

import threading
from typing import Any

import httpx

from .config import ODOO_DB, ODOO_PASSWORD, ODOO_URL, ODOO_USER

_TIMEOUT = 30.0

_uid: int | None = None
_uid_lock = threading.Lock()


class OdooError(Exception):
    """Odoo 调用失败；message 为中文说明。"""

    def __init__(self, message: str):
        super().__init__(message)
        self.message = message


def _detail_of(error: Any) -> str:
    if isinstance(error, dict):
        data = error.get("data")
        if isinstance(data, dict):
            message = data.get("message")
            if message:
                return str(message)
        message = error.get("message")
        if message:
            return str(message)
    return ""


def _rpc(service: str, method: str, args: list[Any]) -> Any:
    """发送一次 JSON-RPC 调用并返回 result；任何故障包装为 OdooError。"""
    if not ODOO_URL:
        raise OdooError("Odoo 服务不可用：未在 config.json 中配置 odoo.url")

    payload = {
        "jsonrpc": "2.0",
        "id": None,
        "method": "call",
        "params": {"service": service, "method": method, "args": args},
    }

    try:
        response = httpx.post(f"{ODOO_URL}/jsonrpc", json=payload, timeout=_TIMEOUT)
        response.raise_for_status()
        body = response.json()
    except httpx.HTTPStatusError as exc:
        raise OdooError(f"Odoo 服务不可用：HTTP {exc.response.status_code}") from exc
    except (httpx.HTTPError, ValueError) as exc:
        raise OdooError(f"Odoo 服务不可用：{exc}") from exc

    if not isinstance(body, dict):
        raise OdooError("Odoo 服务不可用：响应不是合法的 JSON-RPC 结构")

    error = body.get("error")
    if error:
        detail = _detail_of(error)
        raise OdooError(f"Odoo 调用失败：{detail}" if detail else "Odoo 调用失败")

    return body.get("result")


def get_uid() -> int:
    """登录并返回 uid；成功后进程内缓存。"""
    global _uid
    if _uid is not None:
        return _uid

    with _uid_lock:
        if _uid is None:
            result = _rpc("common", "login", [ODOO_DB, ODOO_USER, ODOO_PASSWORD])
            if not isinstance(result, int) or isinstance(result, bool):
                raise OdooError("Odoo 登录失败：数据库、用户名或密码不正确")
            _uid = result
        return _uid


def execute_kw(model: str, method: str, args: list[Any], kwargs: dict[str, Any] | None = None) -> Any:
    """调用 object/execute_kw 并返回 result。"""
    uid = get_uid()
    return _rpc(
        "object",
        "execute_kw",
        [ODOO_DB, uid, ODOO_PASSWORD, model, method, args, kwargs or {}],
    )


def search_read_all(
    model: str, domain: list[Any], fields: list[str], batch: int = 3
) -> list[dict[str, Any]]:
    """按 offset 分页循环 search_read，直到取满全部记录。"""
    if batch <= 0:
        raise ValueError("batch 必须为正整数")

    records: list[dict[str, Any]] = []
    offset = 0
    while True:
        page = execute_kw(
            model,
            "search_read",
            [domain],
            {"fields": fields, "limit": batch, "offset": offset},
        )
        page = page or []
        records.extend(page)
        if len(page) < batch:
            return records
        offset += batch


def read(model: str, ids: list[int], fields: list[str]) -> list[dict[str, Any]]:
    """按 id 批量读取；ids 为空时不发起 RPC。"""
    if not ids:
        return []
    return execute_kw(model, "read", [list(ids), fields]) or []


def create(model: str, values: dict[str, Any]) -> int:
    """创建一条记录并返回新记录 id。"""
    result = execute_kw(model, "create", [values])
    try:
        return int(result[0] if isinstance(result, list) else result)
    except (TypeError, ValueError, IndexError) as exc:
        raise OdooError("Odoo 创建记录失败：返回结果异常") from exc