"""Odoo 连接配置加载（项目根目录 config.json）。"""

from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent
CONFIG_PATH = PROJECT_ROOT / "config.json"

_CONFIG_ERROR_MESSAGE = "未找到有效的 config.json 中的 odoo 配置（需要 url/db/user/password）"


class ConfigError(Exception):
    """配置缺失或非法，消息为中文，可直接展示给用户。"""


@dataclass(frozen=True)
class OdooConfig:
    url: str
    db: str
    user: str
    password: str


def load_odoo_config() -> OdooConfig:
    try:
        raw = json.loads(CONFIG_PATH.read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        raise ConfigError(_CONFIG_ERROR_MESSAGE) from exc

    odoo = raw.get("odoo") if isinstance(raw, dict) else None
    if not isinstance(odoo, dict):
        raise ConfigError(_CONFIG_ERROR_MESSAGE)

    values: dict[str, str] = {}
    for key in ("url", "db", "user", "password"):
        value = odoo.get(key)
        if not isinstance(value, (str, int)) or not str(value).strip():
            raise ConfigError(_CONFIG_ERROR_MESSAGE)
        values[key] = str(value).strip()

    return OdooConfig(**values)