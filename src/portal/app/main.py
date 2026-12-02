"""FastAPI 路由与状态流转编排：待审核 → 已通过 / 已驳回。"""

from __future__ import annotations

import os
import sqlite3
import urllib.parse
from contextlib import asynccontextmanager
from datetime import datetime
from decimal import Decimal

from fastapi import FastAPI, Request
from fastapi.responses import FileResponse, HTMLResponse, JSONResponse, RedirectResponse

from app.config import ConfigError
from app.db import (
    ALL_STATUSES,
    STATUS_APPROVED,
    STATUS_PENDING,
    STATUS_REJECTED,
    create_quotation,
    get_quotation,
    init_db,
    list_quotations,
    update_quotation,
)
from app.docx_gen import docx_path, generate_docx
from app.models import chinese_error, validate_quotation
from app.money import fmt_money, to_decimal
from app.odoo import OdooError, create_sale_order
from app.views import render_detail_page, render_list_page, render_message_page

HTML_MEDIA_TYPE = "text/html; charset=utf-8"
DOCX_MEDIA_TYPE = "application/vnd.openxmlformats-officedocument.wordprocessingml.document"
AMOUNT_TOLERANCE = Decimal("0.02")
# 表单/JSON 之外的异常都来自这些模块，统一映射为中文提示
HANDLED_ERRORS = (ConfigError, OdooError, ValueError, KeyError, sqlite3.Error, OSError)


@asynccontextmanager
async def lifespan(_: FastAPI):
    init_db()
    yield


app = FastAPI(title="报价单审核与下载平台", lifespan=lifespan)


def _now() -> str:
    return datetime.now().strftime("%Y-%m-%d %H:%M:%S")


def _download_url(quotation_id: str) -> str:
    return f"/quotations/{quotation_id}/download"


def _detail_url(quotation_id: str, error: str | None = None) -> str:
    url = f"/quotations/{quotation_id}"
    if error:
        url = f"{url}?{urllib.parse.urlencode({'error': error})}"
    return url


def _html(content: str, status_code: int = 200) -> HTMLResponse:
    return HTMLResponse(content=content, status_code=status_code, media_type=HTML_MEDIA_TYPE)


def _not_found(quotation_id: str) -> HTMLResponse:
    return _html(render_message_page(f"报价单不存在：{quotation_id}"), 400)


def _friendly_error(exc: Exception) -> str:
    if isinstance(exc, (ConfigError, OdooError)):
        return str(exc) or "Odoo 交互失败"
    if isinstance(exc, sqlite3.Error):
        return f"数据库操作失败：{exc}"
    if isinstance(exc, OSError):
        return f"文件读写失败：{exc}"
    if isinstance(exc, KeyError):
        return f"数据缺少字段：{exc}"
    if isinstance(exc, ValueError):
        return str(exc) or "数据处理失败"
    return f"操作失败：{exc}"


def _form_fields(body: bytes) -> dict[str, str]:
    text = body.decode("utf-8", errors="replace")
    parsed = urllib.parse.parse_qs(text, keep_blank_values=True)
    return {key: values[0] for key, values in parsed.items() if values}


def _as_dict(model) -> dict:
    if hasattr(model, "model_dump"):
        return model.model_dump()
    return model.dict()


@app.post("/api/quotations")
async def api_create_quotation(request: Request):
    try:
        raw = await request.json()
    except ValueError:
        return JSONResponse(status_code=400, content={"detail": "请求体不是有效的 JSON"})
    if not isinstance(raw, dict):
        return JSONResponse(status_code=400, content={"detail": "请求体必须为 JSON 对象"})

    try:
        quotation = validate_quotation(raw)
    except ValueError as exc:
        return JSONResponse(status_code=400, content={"detail": chinese_error(exc)})

    try:
        quotation_id = create_quotation(_as_dict(quotation))
    except HANDLED_ERRORS as exc:
        return JSONResponse(status_code=400, content={"detail": _friendly_error(exc)})

    return JSONResponse(
        content={
            "quotation_id": quotation_id,
            "status": STATUS_PENDING,
            "detail_url": f"/quotations/{quotation_id}",
        }
    )


@app.get("/")
def list_page(request: Request):
    status_filter = request.query_params.get("status") or "全部"
    if status_filter not in ALL_STATUSES:
        status_filter = "全部"
    records = list_quotations(status_filter)
    return _html(render_list_page(records, status_filter, request.query_params.get("error")))


@app.get("/quotations/{quotation_id}")
def detail_page(quotation_id: str, request: Request):
    record = get_quotation(quotation_id)
    if record is None:
        return _not_found(quotation_id)
    return _html(
        render_detail_page(
            record,
            error=request.query_params.get("error"),
            notice=request.query_params.get("notice"),
        )
    )


@app.post("/quotations/{quotation_id}/approve")
def approve_quotation(quotation_id: str):
    record = get_quotation(quotation_id)
    if record is None:
        return _not_found(quotation_id)

    status = record.get("status")
    if status == STATUS_APPROVED:
        return RedirectResponse(
            url=_detail_url(quotation_id, "该报价单已通过审核，无需重复操作"), status_code=303
        )

    try:
        so_name = record.get("odoo_order_no")
        if not so_name:
            result = create_sale_order(
                customer_code=record["customer_code"],
                combo_factor=record["combo_factor"],
                items=record.get("items") or [],
            )
            gap = abs(to_decimal(result["amount_untaxed"]) - to_decimal(record["total"]))
            if gap > AMOUNT_TOLERANCE:
                return RedirectResponse(
                    url=_detail_url(
                        quotation_id,
                        f"Odoo 订单金额与报价单金额不一致（差 {fmt_money(gap)} 元），请检查产品与折扣配置",
                    ),
                    status_code=303,
                )
            so_name = result["so_name"]

        update_quotation(
            quotation_id,
            {
                "odoo_order_no": so_name,
                "status": STATUS_APPROVED,
                "reviewed_at": _now(),
                "download_url": _download_url(quotation_id),
            },
        )
        generate_docx(get_quotation(quotation_id) or record)
    except HANDLED_ERRORS as exc:
        return RedirectResponse(url=_detail_url(quotation_id, _friendly_error(exc)), status_code=303)

    return RedirectResponse(url=_detail_url(quotation_id), status_code=303)


@app.post("/quotations/{quotation_id}/reject")
async def reject_quotation(quotation_id: str, request: Request):
    record = get_quotation(quotation_id)
    if record is None:
        return _not_found(quotation_id)

    status = record.get("status")
    if status in (STATUS_APPROVED, STATUS_REJECTED):
        return RedirectResponse(
            url=_detail_url(quotation_id, f"当前状态为{status}，无法驳回"), status_code=303
        )

    note = _form_fields(await request.body()).get("review_note", "").strip()
    if not note:
        return RedirectResponse(url=_detail_url(quotation_id, "请填写驳回意见"), status_code=303)

    try:
        update_quotation(
            quotation_id,
            {"status": STATUS_REJECTED, "reviewed_at": _now(), "review_note": note},
        )
    except HANDLED_ERRORS as exc:
        return RedirectResponse(url=_detail_url(quotation_id, _friendly_error(exc)), status_code=303)

    return RedirectResponse(url=_detail_url(quotation_id), status_code=303)


@app.get("/quotations/{quotation_id}/download")
def download_quotation(quotation_id: str):
    record = get_quotation(quotation_id)
    if record is None:
        return _not_found(quotation_id)

    try:
        path = docx_path(quotation_id)
        if not os.path.exists(path):
            path = generate_docx(record)
    except HANDLED_ERRORS as exc:
        return _html(render_message_page(_friendly_error(exc)), 400)

    return FileResponse(path, media_type=DOCX_MEDIA_TYPE, filename=f"{quotation_id}.docx")