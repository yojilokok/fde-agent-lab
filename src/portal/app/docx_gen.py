"""报价单 docx 生成（python-docx），正文宋体、标题黑体。"""

import os

from docx import Document
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml.ns import qn
from docx.shared import Pt

from app.db import DOCS_DIR
from app.money import fmt_money, rmb_upper, yuan

BODY_FONT = "宋体"
TITLE_FONT = "黑体"


def docx_path(quotation_id: str) -> str:
    """返回 docx 绝对路径，不建目录。"""
    return os.path.abspath(os.path.join(DOCS_DIR, f"{quotation_id}.docx"))


def _set_run_font(run, name: str, size: float | None = None, bold: bool | None = None) -> None:
    run.font.name = name
    run._element.get_or_add_rPr().get_or_add_rFonts().set(qn("w:eastAsia"), name)
    if size is not None:
        run.font.size = Pt(size)
    if bold is not None:
        run.font.bold = bold


def _apply_normal_style(doc: Document) -> None:
    style = doc.styles["Normal"]
    style.font.name = BODY_FONT
    style.font.size = Pt(10.5)
    style.element.get_or_add_rPr().get_or_add_rFonts().set(qn("w:eastAsia"), BODY_FONT)


def _set_cell(
    cell,
    text: str,
    *,
    font: str = BODY_FONT,
    bold: bool = False,
    center: bool = False,
) -> None:
    paragraph = cell.paragraphs[0]
    if center:
        paragraph.alignment = WD_ALIGN_PARAGRAPH.CENTER
    _set_run_font(paragraph.add_run(str(text)), font, bold=bold)


def _add_line(doc: Document, text: str, *, bold: bool = False) -> None:
    paragraph = doc.add_paragraph()
    _set_run_font(paragraph.add_run(text), BODY_FONT, bold=bold)


def _add_two_col_table(doc: Document, rows: list[tuple[str, str]]) -> None:
    table = doc.add_table(rows=len(rows), cols=2)
    table.style = "Table Grid"
    for row, (label, value) in zip(table.rows, rows):
        _set_cell(row.cells[0], label, font=TITLE_FONT, bold=True)
        _set_cell(row.cells[1], value)


def generate_docx(record: dict) -> str:
    """按 record（C-DB@1 get_quotation 出参）生成 docx 并返回绝对路径。"""
    items = record["items"]
    os.makedirs(DOCS_DIR, exist_ok=True)

    doc = Document()
    _apply_normal_style(doc)

    title = doc.add_paragraph()
    title.alignment = WD_ALIGN_PARAGRAPH.CENTER
    _set_run_font(title.add_run("产品报价单"), TITLE_FONT, size=22, bold=True)

    _add_two_col_table(
        doc,
        [
            ("客户名称", record["customer_name"]),
            ("客户号", record["customer_code"]),
            ("客户等级", record["customer_level"]),
            ("报价日期", str(record["created_at"])[:10]),
            ("报价单号", record["odoo_order_no"] or "审核通过后生成"),
        ],
    )

    headers = [
        "序号",
        "产品名称",
        "购买周期",
        "数量",
        "单价（元）",
        "原价（元）",
        "折扣系数",
        "行金额（元）",
    ]
    detail = doc.add_table(rows=1, cols=len(headers))
    detail.style = "Table Grid"
    for cell, text in zip(detail.rows[0].cells, headers):
        _set_cell(cell, text, font=TITLE_FONT, bold=True, center=True)
    for index, item in enumerate(items, start=1):
        cells = detail.add_row().cells
        values = [
            str(index),
            str(item.get("product_name", "")),
            str(item.get("period", "")),
            str(item.get("quantity", "")),
            yuan(item["unit_price"]),
            yuan(item["original_price"]),
            fmt_money(item.get("customer_factor", "0")),
            yuan(item["amount"]),
        ]
        for cell, value in zip(cells, values):
            _set_cell(cell, value)

    customer_factor = fmt_money(items[0]["customer_factor"]) if items else fmt_money("0")
    _add_line(
        doc,
        f"客户等级折扣（{record['customer_level']}）：{customer_factor} —— 按客户等级适用的折扣系数",
    )
    _add_line(doc, f"组合折扣：{fmt_money(record['combo_factor'])} —— {len(items)} 个不同产品组合折扣")

    _add_two_col_table(
        doc,
        [
            ("小计", yuan(record["subtotal"])),
            ("组合折扣后合计", yuan(record["total"])),
            ("大写金额", rmb_upper(record["total"])),
            ("信用额度", yuan(record["credit_limit"])),
            ("是否超额度", "是" if record["over_credit"] else "否"),
        ],
    )

    _add_line(doc, "报价有效期：自报价日起 30 天")
    _add_line(doc, "付款方式：按合同约定")
    _add_line(doc, "备注：价格含税，最终以合同为准")

    path = docx_path(record["quotation_id"])
    doc.save(path)
    return path