"""HTTP 接口层：/health、/products、/quote、/report 与统一错误映射。"""

import logging

from fastapi import FastAPI, HTTPException, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from pydantic import BaseModel

from app.catalog import load_customers, load_products, search_products
from app.config import WRITE_BACK
from app.money import money
from app.odoo import OdooError, create, execute_kw
from app.pricing import QuoteError, build_quote
from app.report import ReportError, build_report

logger = logging.getLogger(__name__)

app = FastAPI(title="云产品报价服务")


class QuoteItemIn(BaseModel):
    product_name: str
    period: str
    quantity: int


class QuoteIn(BaseModel):
    customer_code: str
    items: list[QuoteItemIn]


@app.get("/health")
def health() -> dict:
    return {
        "status": "ok",
        "products": len(load_products()),
        "customers": len(load_customers()),
    }


@app.get("/products")
def list_products(keyword: str | None = None) -> dict:
    data = [
        {
            "product_name": product.name,
            "spec": product.spec,
            "billing": product.billing,
            "price": money(product.list_price),
            "unit": product.unit,
        }
        for product in search_products(keyword)
    ]
    return {"total": len(data), "data": data}


@app.post("/quote")
def post_quote(payload: QuoteIn) -> dict:
    products = load_products()
    customers = load_customers()
    items = [item.model_dump() for item in payload.items]
    quote = build_quote(payload.customer_code, items, products, customers)
    if WRITE_BACK:
        _write_back_quote(payload.customer_code, quote)
    return quote


@app.get("/report")
def get_report(start: str | None = None, end: str | None = None) -> dict:
    if not start or not end or not start.strip() or not end.strip():
        raise HTTPException(status_code=400, detail="start 与 end 不能为空")
    return build_report(start.strip(), end.strip(), load_products())


def _write_back_quote(customer_code: str, quote: dict) -> None:
    """把报价单回写为 Odoo sale.order；失败只记录日志，不影响 /quote 响应。"""
    try:
        partner_ids = execute_kw(
            "res.partner", "search", [[["ref", "=", customer_code]]], {"limit": 1}
        )
        if not partner_ids:
            logger.warning("回写跳过：Odoo 中未找到客户 %s", customer_code)
            return

        order_lines = []
        for item in quote["items"]:
            product_ids = execute_kw(
                "product.product", "search", [[["name", "=", item["product_name"]]]], {"limit": 1}
            )
            if not product_ids:
                logger.warning("回写跳过明细：Odoo 中未找到产品 %s", item["product_name"])
                continue
            order_lines.append(
                (
                    0,
                    0,
                    {
                        "product_id": product_ids[0],
                        "product_uom_qty": item["quantity"],
                        "price_unit": float(item["unit_price"]),
                    },
                )
            )
        if not order_lines:
            logger.warning("回写跳过：没有可用的报价明细")
            return

        order_id = create(
            "sale.order", {"partner_id": partner_ids[0], "order_line": order_lines}
        )
        logger.info("报价已回写为 sale.order id=%s", order_id)
    except OdooError as exc:
        logger.warning("回写报价单失败：%s", exc.message)


@app.exception_handler(QuoteError)
async def quote_error_handler(request: Request, exc: QuoteError) -> JSONResponse:
    return JSONResponse(status_code=400, content={"detail": exc.message})


@app.exception_handler(ReportError)
async def report_error_handler(request: Request, exc: ReportError) -> JSONResponse:
    return JSONResponse(status_code=400, content={"detail": exc.message})


@app.exception_handler(OdooError)
async def odoo_error_handler(request: Request, exc: OdooError) -> JSONResponse:
    return JSONResponse(status_code=502, content={"detail": exc.message})


@app.exception_handler(RequestValidationError)
async def validation_error_handler(
    request: Request, exc: RequestValidationError
) -> JSONResponse:
    errors = exc.errors()
    if errors:
        first = errors[0]
        location = ".".join(
            str(part) for part in first.get("loc", ()) if part not in ("body", "query")
        )
        detail = f"请求参数格式不正确：{location or '请求体'} {first.get('msg', '格式错误')}"
    else:
        detail = "请求参数格式不正确"
    return JSONResponse(status_code=400, content={"detail": detail})