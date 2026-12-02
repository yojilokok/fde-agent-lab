"""产品目录与客户主数据（读取 Odoo，解析 description_sale 四档周期价）。"""

from __future__ import annotations

import re
import threading
import time
from dataclasses import dataclass
from decimal import Decimal

from .money import to_decimal
from .odoo import search_read_all

PRODUCT_NAMES: tuple[str, ...] = (
    "s6.small.1.linux (cn-north-4)",
    "s6.medium.2.linux (cn-north-4)",
    "s6.large.2.linux (cn-north-4)",
    "s6.xlarge.2.linux (cn-north-4)",
    "c7.2xlarge.2.linux (cn-north-4)",
    "极速型SSD V2 (容量)",
    "通用型SSD V2 (容量)",
    "超高IO (容量)",
    "通用型SSD (容量)",
    "高IO (容量)",
)

CUSTOMER_CODES: tuple[str, ...] = ("C001", "C002", "C003")

PERIOD_ORDER: tuple[str, ...] = ("monthly", "1y", "2y", "3y")

_PERIOD_KEY_ALIASES: dict[str, str] = {
    "MONTHLY_1": "monthly",
    "包月": "monthly",
    "Y1": "1y",
    "包1年": "1y",
    "Y2": "2y",
    "包2年": "2y",
    "Y3": "3y",
    "包3年": "3y",
}

_NUMBER_RE = re.compile(r"-?\d+(?:\.\d+)?")
_VARIANT_SUFFIX_RE = re.compile(r"\s*\([^)]*\)\s*$")

_CAPACITY_SUFFIX = " (容量)"
_CACHE_TTL_SECONDS = 60.0

_cache_lock = threading.Lock()
_products_cache: dict[str, "ProductInfo"] | None = None
_products_cached_at = 0.0
_customers_cache: dict[str, "CustomerInfo"] | None = None
_customers_cached_at = 0.0


@dataclass(frozen=True)
class ProductInfo:
    name: str
    spec: str
    billing: str
    unit: str
    list_price: Decimal
    prices: dict[str, Decimal]


@dataclass(frozen=True)
class CustomerInfo:
    code: str
    name: str
    credit_limit: Decimal


def _split_segments(description_sale: str | None) -> dict[str, str]:
    segments: dict[str, str] = {}
    for segment in (description_sale or "").split(";"):
        if "=" not in segment:
            continue
        key, value = segment.split("=", 1)
        segments.setdefault(key.strip().upper(), value.strip())
    return segments


def parse_period_prices(description_sale: str | None) -> dict[str, Decimal]:
    prices: dict[str, Decimal] = {}
    for key, value in _split_segments(description_sale).items():
        period = _PERIOD_KEY_ALIASES.get(key)
        if period is None or period in prices:
            continue
        match = _NUMBER_RE.search(value)
        if match is None:
            continue
        prices[period] = to_decimal(match.group(0))
    return {period: prices[period] for period in PERIOD_ORDER if period in prices}


def _parse_spec(description_sale: str | None) -> str:
    spec = _split_segments(description_sale).get("SPEC", "")
    return "" if spec in ("", "--") else spec


def _strip_variant_suffix(name: str) -> str:
    return _VARIANT_SUFFIX_RE.sub("", name)


def _build_product_info(name: str, description_sale: str | None, list_price) -> ProductInfo:
    if name.endswith(_CAPACITY_SUFFIX):
        spec, billing, unit = "容量", "按容量", "元/GiB/月"
    else:
        spec = _parse_spec(description_sale) or _strip_variant_suffix(name)
        billing, unit = "按台", "元/台/月"
    return ProductInfo(
        name=name,
        spec=spec,
        billing=billing,
        unit=unit,
        list_price=to_decimal(list_price),
        prices=parse_period_prices(description_sale),
    )


def load_products() -> dict[str, ProductInfo]:
    global _products_cache, _products_cached_at

    with _cache_lock:
        if _products_cache is not None and time.monotonic() - _products_cached_at < _CACHE_TTL_SECONDS:
            return dict(_products_cache)

    rows = search_read_all(
        "product.template",
        [["name", "in", list(PRODUCT_NAMES)]],
        ["name", "list_price", "description_sale"],
    )
    found = {
        row["name"]: _build_product_info(row["name"], row.get("description_sale"), row.get("list_price"))
        for row in rows
        if row.get("name")
    }
    ordered = {name: found[name] for name in PRODUCT_NAMES if name in found}

    with _cache_lock:
        _products_cache = ordered
        _products_cached_at = time.monotonic()
    return dict(ordered)


def load_customers() -> dict[str, CustomerInfo]:
    global _customers_cache, _customers_cached_at

    with _cache_lock:
        if _customers_cache is not None and time.monotonic() - _customers_cached_at < _CACHE_TTL_SECONDS:
            return dict(_customers_cache)

    rows = search_read_all(
        "res.partner",
        [["ref", "in", list(CUSTOMER_CODES)]],
        ["ref", "name", "credit_limit"],
    )
    found = {
        row["ref"]: CustomerInfo(
            code=row["ref"],
            name=row.get("name") or "",
            credit_limit=to_decimal(row.get("credit_limit")),
        )
        for row in rows
        if row.get("ref")
    }
    ordered = {code: found[code] for code in CUSTOMER_CODES if code in found}

    with _cache_lock:
        _customers_cache = ordered
        _customers_cached_at = time.monotonic()
    return dict(ordered)


def search_products(keyword: str | None) -> list[ProductInfo]:
    products = load_products()
    ordered = [products[name] for name in PRODUCT_NAMES if name in products]
    if keyword is None or not keyword.strip():
        return ordered
    needle = keyword.strip().lower()
    return [
        product
        for product in ordered
        if needle in product.name.lower() or needle in product.spec.lower()
    ]


def resolve_report_product_name(variant_name: str) -> str:
    if not variant_name:
        return variant_name
    prefix = f"{variant_name} ("
    matches = [name for name in PRODUCT_NAMES if name.startswith(prefix)]
    return matches[0] if len(matches) == 1 else variant_name