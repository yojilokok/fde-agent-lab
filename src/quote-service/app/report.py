"""订单流水报表聚合（C-REPORT@1）。"""

from __future__ import annotations

import datetime
import re
from decimal import Decimal

from .catalog import ProductInfo, resolve_report_product_name
from .money import money, q2, to_decimal
from .odoo import read, search_read_all

_DATE_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")

_ORDER_FIELDS = ["name", "date_order", "amount_untaxed", "state", "order_line"]
_LINE_FIELDS = [
    "order_id",
    "product_id",
    "product_uom_qty",
    "price_unit",
    "price_subtotal",
]


class ReportError(Exception):
    def __init__(self, message: str):
        super().__init__(message)
        self.message = message


def _parse_date(value: str) -> datetime.date:
    text = value.strip() if isinstance(value, str) else ""
    if not _DATE_RE.match(text):
        raise ReportError("日期格式应为 YYYY-MM-DD")
    try:
        return datetime.date.fromisoformat(text)
    except ValueError:
        raise ReportError("日期格式应为 YYYY-MM-DD") from None


def _many2one_id(value) -> int | None:
    """Odoo many2one 返回 [id, name]，未设置时为 False。"""
    if isinstance(value, bool):
        return None
    if isinstance(value, (list, tuple)) and value:
        return int(value[0])
    if isinstance(value, int):
        return value
    return None


def _line_net(line: dict) -> Decimal:
    subtotal = line.get("price_subtotal")
    if subtotal is None or subtotal == "" or isinstance(subtotal, bool):
        return to_decimal(line.get("price_unit")) * to_decimal(line.get("product_uom_qty"))
    return to_decimal(subtotal)


def build_report(start: str, end: str, products: dict[str, ProductInfo]) -> dict:
    """按 date_order 区间聚合销售订单行，products 为目录快照，用于保持调用方一致的名称空间。"""
    start_date = _parse_date(start)
    end_date = _parse_date(end)
    if start_date > end_date:
        raise ReportError("开始日期不能晚于结束日期")

    orders = search_read_all(
        "sale.order",
        [
            ["date_order", ">=", f"{start_date.isoformat()} 00:00:00"],
            ["date_order", "<=", f"{end_date.isoformat()} 23:59:59"],
        ],
        _ORDER_FIELDS,
    )

    total_amount = sum((to_decimal(order.get("amount_untaxed")) for order in orders), Decimal("0"))

    line_to_order: dict[int, int] = {}
    line_ids: list[int] = []
    for order in orders:
        order_id = order.get("id")
        for line_id in order.get("order_line") or []:
            line_to_order[int(line_id)] = int(order_id)
            line_ids.append(int(line_id))

    lines = read("sale.order.line", line_ids, _LINE_FIELDS) if line_ids else []

    product_ids = list(
        dict.fromkeys(
            pid
            for pid in (_many2one_id(line.get("product_id")) for line in lines)
            if pid is not None
        )
    )
    variants = read("product.product", product_ids, ["name"]) if product_ids else []
    variant_names = {int(row["id"]): row.get("name") or "" for row in variants}

    stats: dict[str, dict] = {}
    for line in lines:
        order_id = _many2one_id(line.get("order_id"))
        if order_id is None:
            order_id = line_to_order.get(line.get("id"))
        product_id = _many2one_id(line.get("product_id"))
        if order_id is None or product_id is None:
            continue
        name = resolve_report_product_name(variant_names.get(product_id, ""))
        if not name:
            continue
        entry = stats.setdefault(name, {"order_ids": set(), "net": Decimal("0")})
        entry["order_ids"].add(order_id)
        entry["net"] += _line_net(line)

    rows = []
    for name, entry in stats.items():
        count = len(entry["order_ids"])
        net_raw = entry["net"]
        rows.append((name, count, q2(net_raw), q2(net_raw / count) if count else Decimal("0")))
    rows.sort(key=lambda row: (-row[2], row[0]))

    return {
        "start": start,
        "end": end,
        "order_count": len(orders),
        "total": money(total_amount),
        "by_product": [
            {
                "product_name": name,
                "orders": count,
                "net_amount": money(net),
                "avg_amount": money(avg),
            }
            for name, count, net, avg in rows
        ],
    }