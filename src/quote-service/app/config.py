"""config.json 加载与配置常量（C-CONFIG@1）。"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

CONFIG_PATH: Path = Path(__file__).resolve().parent.parent / "config.json"

_config_cache: dict[str, Any] | None = None


def load_config() -> dict[str, Any]:
    """读取并解析 config.json；结果模块级缓存，重复调用返回同一对象。"""
    global _config_cache
    if _config_cache is not None:
        return _config_cache

    try:
        raw = CONFIG_PATH.read_text(encoding="utf-8")
    except FileNotFoundError as exc:
        raise RuntimeError(f"配置文件缺失：{CONFIG_PATH}") from exc
    except OSError as exc:
        raise RuntimeError(f"配置文件无法读取：{CONFIG_PATH}（{exc}）") from exc

    try:
        parsed = json.loads(raw)
    except json.JSONDecodeError as exc:
        raise RuntimeError(f"配置文件不是合法 JSON：{CONFIG_PATH}（{exc}）") from exc

    if not isinstance(parsed, dict):
        raise RuntimeError(f"配置文件顶层必须是 JSON 对象：{CONFIG_PATH}")

    _config_cache = parsed
    return _config_cache


CONFIG: dict[str, Any] = load_config()


def _odoo_value(key: str) -> str:
    odoo = CONFIG.get("odoo")
    if not isinstance(odoo, dict):
        return ""
    value = odoo.get(key)
    return "" if value is None else str(value)


ODOO_URL: str = _odoo_value("url").rstrip("/")
ODOO_DB: str = _odoo_value("db")
ODOO_USER: str = _odoo_value("user")
ODOO_PASSWORD: str = _odoo_value("password")
WRITE_BACK: bool = bool(CONFIG.get("write_back", False))