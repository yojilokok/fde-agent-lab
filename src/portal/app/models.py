# AI生成
"""报价 JSON 入参校验与中文错误说明（C-VALIDATE@1）。"""

from __future__ import annotations

from decimal import Decimal, InvalidOperation
from typing import Any, List

from pydantic import (
    BaseModel,
    ConfigDict,
    ValidationError,
    ValidationInfo,
    field_validator,
    model_validator,
)

from app.money import to_decimal

_VALUE_PREFIXES = ("Value error, ", "Assertion failed, ")


def _money(value: Any, field: str, kind: str = "金额") -> str:
    try:
        return format(to_decimal(value), ".2f")
    except (ValueError, TypeError, ArithmeticError):
        raise ValueError(f"字段 {field} 不是有效{kind}：{value}") from None


def _required_text(value: Any, field: str) -> str:
    text = "" if value is None else str(value).strip()
    if not text:
        raise ValueError(f"字段 {field} 不能为空")
    return text


def _positive_quantity(value: Any) -> int:
    if isinstance(value, bool):
        raise ValueError("字段 quantity 必须大于 0")
    if isinstance(value, Decimal):
        number = value
    elif isinstance(value, int):
        number = Decimal(value)
    else:
        try:
            number = Decimal(str(value).strip())
        except (InvalidOperation, ValueError, TypeError):
            raise ValueError(f"字段 quantity 不是有效数字：{value}") from None
    if not number.is_finite() or number != number.to_integral_value():
        raise ValueError(f"字段 quantity 必须为正整数：{value}")
    quantity = int(number)
    if quantity <= 0:
        raise ValueError("字段 quantity 必须大于 0")
    return quantity


def _over_credit(value: Any) -> bool:
    if isinstance(value, bool):
        return value
    text = "" if value is None else str(value).strip().lower()
    if text in ("true", "1", "是", "yes"):
        return True
    if text in ("false", "0", "否", "no"):
        return False
    raise ValueError(f"字段 over_credit 必须为布尔值：{value}")


class ItemIn(BaseModel):
    model_config = ConfigDict(extra="ignore")

    product_name: str
    period: str
    quantity: int
    unit_price: str
    original_price: str
    customer_factor: str
    amount: str

    @field_validator("product_name", "period", mode="before")
    @classmethod
    def _check_text(cls, value: Any, info: ValidationInfo) -> str:
        return _required_text(value, info.field_name)

    @field_validator("quantity", mode="before")
    @classmethod
    def _check_quantity(cls, value: Any) -> int:
        return _positive_quantity(value)

    @field_validator("unit_price", "original_price", "amount", mode="before")
    @classmethod
    def _check_money(cls, value: Any, info: ValidationInfo) -> str:
        return _money(value, info.field_name)

    @field_validator("customer_factor", mode="before")
    @classmethod
    def _check_customer_factor(cls, value: Any) -> str:
        return _money(value, "customer_factor", kind="数字")


class QuotationIn(BaseModel):
    model_config = ConfigDict(extra="ignore")

    customer_code: str
    customer_name: str
    customer_level: str
    items: List[ItemIn]
    subtotal: str
    combo_factor: str
    total: str
    credit_limit: str
    over_credit: bool
    source: str = "workflow"

    @field_validator("customer_code", "customer_name", "customer_level", mode="before")
    @classmethod
    def _check_text(cls, value: Any, info: ValidationInfo) -> str:
        return _required_text(value, info.field_name)

    @field_validator("subtotal", "total", "credit_limit", mode="before")
    @classmethod
    def _check_money(cls, value: Any, info: ValidationInfo) -> str:
        return _money(value, info.field_name)

    @field_validator("combo_factor", mode="before")
    @classmethod
    def _check_combo_factor(cls, value: Any) -> str:
        return _money(value, "combo_factor", kind="数字")

    @field_validator("over_credit", mode="before")
    @classmethod
    def _check_over_credit(cls, value: Any) -> bool:
        return _over_credit(value)

    @field_validator("source", mode="before")
    @classmethod
    def _check_source(cls, value: Any) -> str:
        text = "" if value is None else str(value).strip()
        return text or "workflow"

    @model_validator(mode="after")
    def _check_items(self) -> "QuotationIn":
        if not self.items:
            raise ValueError("items 不能为空数组")
        return self


def validate_quotation(raw: dict) -> QuotationIn:
    if not isinstance(raw, dict):
        raise ValueError("请求体必须为 JSON 对象")
    return QuotationIn.model_validate(raw)


def _strip_prefix(message: str) -> str:
    text = message.strip()
    for prefix in _VALUE_PREFIXES:
        if text.startswith(prefix):
            return text[len(prefix):].strip()
    return text


def chinese_error(exc: Exception) -> str:
    if isinstance(exc, ValidationError):
        return _validation_message(exc)
    if isinstance(exc, ValueError):
        return _strip_prefix(str(exc)) or "参数校验失败"
    return "参数校验失败"


def _validation_message(exc: ValidationError) -> str:
    errors = exc.errors()
    if not errors:
        return "参数校验失败"
    first = errors[0]
    loc = ".".join(str(part) for part in first.get("loc", ()) if part != "body")
    if first.get("type") == "missing":
        if loc == "items":
            return "缺少必填字段：items（报价明细不能为空）"
        return f"缺少必填字段：{loc}" if loc else "参数校验失败"
    message = _strip_prefix(str(first.get("msg", "")))
    if message.startswith(("字段 ", "items ")):
        return message
    if loc and message:
        return f"字段 {loc} 校验失败：{message}"
    if loc:
        return f"字段 {loc} 校验失败"
    return message or "参数校验失败"