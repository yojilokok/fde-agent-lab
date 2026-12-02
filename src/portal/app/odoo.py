"""Odoo JSON-RPC 回写：审核通过时创建 draft 销售订单。"""

from __future__ import annotations

import itertools
from typing import Any, Iterator

import httpx

from app.config import load_odoo_config
from app.money import fmt_money

TIMEOUT_SECONDS = 20.0


class OdooError(Exception):
    """Odoo 回写失败；消息为中文，可直接展示给用户。"""


def create_sale_order(*, customer_code: str, combo_factor: str, items: list[dict]) -> dict:
    """按客户编码与产品名称精确匹配后建立销售订单，返回单号与未税金额。"""
    if not items:
        raise OdooError("报价明细为空，无法创建销售订单")

    try:
        discount = round((1 - float(combo_factor)) * 100, 2)
    except (TypeError, ValueError):
        raise OdooError(f"组合折扣系数不是有效数字：{combo_factor}") from None

    lines: list[dict] = []
    for item in items:
        product_name = str(item.get("product_name") or "").strip()
        if not product_name:
            raise OdooError("报价明细中存在产品名称为空的记录，无法创建销售订单")
        try:
            quantity = float(item["quantity"])
            amount = float(item["amount"])
        except (KeyError, TypeError, ValueError):
            raise OdooError(f"产品 {product_name} 的数量或行金额不是有效数字") from None
        if quantity <= 0:
            raise OdooError(f"产品 {product_name} 的数量必须大于 0")
        lines.append(
            {
                "product_name": product_name,
                "product_uom_qty": quantity,
                "price_unit": round(amount / quantity, 2),
                "discount": discount,
            }
        )

    cfg = load_odoo_config()
    url = cfg.url.rstrip("/") + "/jsonrpc"

    with httpx.Client(timeout=TIMEOUT_SECONDS) as client:
        rpc_ids: Iterator[int] = itertools.count(1)
        uid = _login(client, url, cfg, rpc_ids)

        partner_ids = _search(client, url, cfg, uid, rpc_ids, "res.partner", [("ref", "=", customer_code)])
        if not partner_ids:
            raise OdooError(f"未找到客户编码 {customer_code} 对应的客户记录")
        partner_id = partner_ids[0]

        order_lines: list[tuple] = []
        for line in lines:
            product_ids = _search(
                client, url, cfg, uid, rpc_ids, "product.product", [("name", "=", line["product_name"])]
            )
            if not product_ids:
                raise OdooError(f"未找到产品：{line['product_name']}")
            order_lines.append(
                (
                    0,
                    0,
                    {
                        "product_id": product_ids[0],
                        "product_uom_qty": line["product_uom_qty"],
                        "price_unit": line["price_unit"],
                        "discount": line["discount"],
                    },
                )
            )

        order_id = _call(
            client,
            url,
            "object",
            "execute_kw",
            [cfg.db, uid, cfg.password, "sale.order", "create", [{"partner_id": partner_id, "order_line": order_lines}]],
            next(rpc_ids),
        )
        if not _is_valid_id(order_id):
            raise OdooError("Odoo 未返回销售订单编号，创建销售订单失败")

        records = _call(
            client,
            url,
            "object",
            "execute_kw",
            [cfg.db, uid, cfg.password, "sale.order", "read", [[order_id], ["name", "amount_untaxed"]]],
            next(rpc_ids),
        )
        record = records[0] if isinstance(records, list) and records and isinstance(records[0], dict) else {}
        so_name = record.get("name")
        if not isinstance(so_name, str) or not so_name.strip():
            raise OdooError("Odoo 未返回销售订单号，创建销售订单失败")

        raw_amount = record.get("amount_untaxed")
        if raw_amount is None:
            extra = _call(
                client,
                url,
                "object",
                "execute_kw",
                [cfg.db, uid, cfg.password, "sale.order", "read", [[order_id], ["amount_untaxed"]]],
                next(rpc_ids),
            )
            if isinstance(extra, list) and extra and isinstance(extra[0], dict):
                raw_amount = extra[0].get("amount_untaxed")
        if raw_amount is None:
            raise OdooError("Odoo 未返回销售订单的未税金额，无法校验金额一致性")

        try:
            amount_untaxed = fmt_money(raw_amount)
        except ValueError:
            raise OdooError(f"Odoo 返回的未税金额不是有效数字：{raw_amount}") from None

    return {"so_name": so_name, "partner_id": partner_id, "amount_untaxed": amount_untaxed}


def _is_valid_id(value: Any) -> bool:
    return isinstance(value, int) and not isinstance(value, bool) and value > 0


def _login(client: httpx.Client, url: str, cfg, rpc_ids: Iterator[int]) -> int:
    result = _call(client, url, "common", "login", [cfg.db, cfg.user, cfg.password], next(rpc_ids))
    if not _is_valid_id(result):
        raise OdooError("Odoo 登录失败，请检查 config.json 中的数据库、账号与密码")
    return result


def _search(
    client: httpx.Client, url: str, cfg, uid: int, rpc_ids: Iterator[int], model: str, domain: list[tuple]
) -> list[int]:
    result = _call(
        client,
        url,
        "object",
        "execute_kw",
        [cfg.db, uid, cfg.password, model, "search", [domain]],
        next(rpc_ids),
    )
    if not isinstance(result, list):
        return []
    return [rid for rid in result if _is_valid_id(rid)]


def _call(client: httpx.Client, url: str, service: str, method: str, args: list, rpc_id: int) -> Any:
    payload = {
        "jsonrpc": "2.0",
        "method": "call",
        "params": {"service": service, "method": method, "args": args},
        "id": rpc_id,
    }
    try:
        response = client.post(url, json=payload)
    except httpx.TimeoutException:
        raise OdooError("连接 Odoo 超时（超过 20 秒），请稍后重试") from None
    except httpx.RequestError as exc:
        raise OdooError(f"无法连接 Odoo 服务：{exc}") from None

    if response.status_code < 200 or response.status_code >= 300:
        raise OdooError(f"Odoo 接口返回 HTTP {response.status_code}，请检查 Odoo 服务是否正常")

    try:
        data = response.json()
    except ValueError:
        raise OdooError("Odoo 返回内容不是合法 JSON，请检查 config.json 中的 Odoo 地址") from None
    if not isinstance(data, dict):
        raise OdooError("Odoo 返回内容格式异常，请检查 config.json 中的 Odoo 地址")

    error = data.get("error")
    if error:
        raise OdooError(f"Odoo 调用 {method} 失败：{_describe_rpc_error(error)}")

    return data.get("result")


def _describe_rpc_error(error: Any) -> str:
    if isinstance(error, dict):
        data = error.get("data")
        message = data.get("message") if isinstance(data, dict) else None
        text = message or error.get("message") or "未知错误"
    else:
        text = str(error)
    text = " ".join(str(text).split())
    return text[:200] if text else "未知错误"