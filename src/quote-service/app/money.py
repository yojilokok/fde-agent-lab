# AI生成
"""Decimal 金额工具（C-MONEY@1）。"""

from __future__ import annotations

from decimal import ROUND_HALF_UP, Decimal
from typing import Any

_CENT = Decimal("0.01")


def money(value: Decimal) -> str:
    """四舍五入到 2 位并格式化为 "2712.20" 形式的字符串。"""
    return str(value.quantize(_CENT, rounding=ROUND_HALF_UP))


def to_decimal(value: Any) -> Decimal:
    """宽松转换：None 与空白字符串视为 0；无法解析的字符串抛 ValueError。"""
    if value is None:
        return Decimal("0")
    if isinstance(value, bool):
        raise ValueError("布尔值不能作为金额或价格")
    if isinstance(value, str) and not value.strip():
        return Decimal("0")
    return Decimal(str(value))


def q2(value: Decimal) -> Decimal:
    """ROUND_HALF_UP 取整到 2 位，仍返回 Decimal。"""
    return value.quantize(_CENT, rounding=ROUND_HALF_UP)


def factor(value: Decimal) -> str:
    """折扣系数格式化为保留 2 位小数的字符串（如 "0.90"），不可用于金额计算。"""
    return str(value.quantize(_CENT, rounding=ROUND_HALF_UP))