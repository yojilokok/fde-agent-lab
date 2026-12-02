"""报价计算：报价算法的唯一实现处（C-PRICING@1）。"""

from __future__ import annotations

from decimal import Decimal

from app.catalog import CustomerInfo, ProductInfo
from app.money import factor, money, q2

PERIODS: tuple[str, ...] = ("monthly", "1y", "2y", "3y")

PERIOD_LABELS: dict[str, str] = {
    "monthly": "包月",
    "1y": "包1年",
    "2y": "包2年",
    "3y": "包3年",
}

CUSTOMER_FACTORS: dict[str, tuple[str, Decimal]] = {
    "C001": ("普通", Decimal("0.95")),
    "C002": ("VIP", Decimal("0.90")),
    "C003": ("战略", Decimal("0.85")),
}

COMBO_FACTOR: Decimal = Decimal("0.92")
COMBO_THRESHOLD: int = 3


class QuoteError(Exception):
    def __init__(self, message: str):
        super().__init__(message)
        self.message = message


def _validate_item(item: dict, products: dict[str, ProductInfo]) -> tuple[str, str, int, Decimal]:
    period = item.get("period")
    if period not in PERIODS:
        raise QuoteError("周期无效，可选：monthly、1y、2y、3y")

    quantity = item.get("quantity")
    if isinstance(quantity, bool) or not isinstance(quantity, int) or quantity <= 0:
        raise QuoteError("数量必须大于 0 的整数")

    product_name = item.get("product_name")
    product = products.get(product_name) if isinstance(product_name, str) else None
    if product is None:
        raise QuoteError(f"产品不在报价清单内：{product_name}")

    unit_price = product.prices.get(period)
    if unit_price is None:
        available = "、".join(PERIOD_LABELS[p] for p in PERIODS if p in product.prices)
        raise QuoteError(
            f"{product_name} 无 {PERIOD_LABELS[period]} 价，可选周期：{available}"
        )

    return product_name, period, quantity, unit_price


def build_quote(
    customer_code: str,
    items: list[dict],
    products: dict[str, ProductInfo],
    customers: dict[str, CustomerInfo],
) -> dict:
    if customer_code not in CUSTOMER_FACTORS:
        raise QuoteError("客户号无效，仅支持 C001、C002、C003")

    customer = customers.get(customer_code)
    if customer is None:
        raise QuoteError(f"客户不存在：{customer_code}")

    if not items:
        raise QuoteError("报价明细不能为空")

    lines = [_validate_item(item, products) for item in items]

    customer_level, customer_factor = CUSTOMER_FACTORS[customer_code]
    distinct = len({line[0] for line in lines})
    combo = COMBO_FACTOR if distinct >= COMBO_THRESHOLD else Decimal("1")

    subtotal = Decimal("0")
    out_items = []
    for product_name, period, quantity, unit_price in lines:
        original = unit_price * quantity
        subtotal += original
        out_items.append(
            {
                "product_name": product_name,
                "period": period,
                "quantity": quantity,
                "unit_price": money(unit_price),
                "original_price": money(original),
                "customer_factor": factor(customer_factor),
                "amount": money(q2(original * customer_factor * combo)),
            }
        )

    total = q2(subtotal * customer_factor * combo)

    return {
        "customer_code": customer_code,
        "customer_name": customer.name,
        "customer_level": customer_level,
        "items": out_items,
        "subtotal": money(subtotal),
        "combo_factor": factor(combo),
        "total": money(total),
        "credit_limit": money(customer.credit_limit),
        "over_credit": total > customer.credit_limit,
    }