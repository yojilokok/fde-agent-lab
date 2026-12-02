"""列表页 / 详情页 / 提示页的手写 HTML 渲染（纯字符串拼接，不引入模板引擎）。"""

from __future__ import annotations

import html
from urllib.parse import quote

from app.db import STATUS_APPROVED, STATUS_PENDING, STATUS_REJECTED
from app.money import fmt_money, rmb_upper, yuan

FILTER_ALL = "全部"
FILTERS = (FILTER_ALL, STATUS_PENDING, STATUS_APPROVED, STATUS_REJECTED)

_BADGE_CLASS = {
    STATUS_PENDING: "badge badge-pending",
    STATUS_APPROVED: "badge badge-approved",
    STATUS_REJECTED: "badge badge-rejected",
}

_STYLE = """
* { box-sizing: border-box; }
body {
  margin: 0;
  background: #f4f6f9;
  color: #1f2937;
  font-family: "Microsoft YaHei", "PingFang SC", "Hiragino Sans GB", sans-serif;
  font-size: 14px;
  line-height: 1.6;
}
.page { max-width: 1120px; margin: 0 auto; padding: 0 20px 48px; }
.topbar {
  background: linear-gradient(135deg, #1f3a5f 0%, #2d5480 100%);
  color: #fff;
  margin: 0 -20px 24px;
  padding: 22px 32px;
  box-shadow: 0 2px 8px rgba(31, 58, 95, .22);
}
.topbar h1 { margin: 0; font-size: 21px; font-weight: 600; letter-spacing: .5px; }
.topbar .sub { margin-top: 4px; font-size: 12px; color: #c8d8ea; }
.topbar a.back { color: #fff; font-size: 13px; text-decoration: none; border: 1px solid rgba(255,255,255,.5); border-radius: 4px; padding: 3px 10px; }
.topbar a.back:hover { background: rgba(255,255,255,.14); }
.card {
  background: #fff;
  border: 1px solid #dde3ea;
  border-radius: 6px;
  padding: 18px 20px;
  margin-bottom: 18px;
  box-shadow: 0 1px 3px rgba(31, 58, 95, .06);
}
.card h2 {
  margin: 0 0 12px;
  font-size: 15px;
  font-weight: 600;
  color: #1f3a5f;
  border-left: 3px solid #2d5480;
  padding-left: 8px;
}
.filters { display: flex; align-items: center; gap: 8px; flex-wrap: wrap; margin-bottom: 14px; }
.filters .label { color: #6b7280; font-size: 13px; }
.filter {
  display: inline-block;
  padding: 4px 14px;
  border: 1px solid #cfd8e3;
  border-radius: 15px;
  color: #1f3a5f;
  background: #fff;
  text-decoration: none;
  font-size: 13px;
}
.filter:hover { border-color: #2d5480; background: #eef4fa; }
.filter.current { background: #1f3a5f; border-color: #1f3a5f; color: #fff; }
table { width: 100%; border-collapse: collapse; }
thead th {
  background: #1f3a5f;
  color: #fff;
  font-weight: 600;
  text-align: left;
  padding: 10px 12px;
  font-size: 13px;
  white-space: nowrap;
}
tbody td { padding: 10px 12px; border-bottom: 1px solid #e8edf3; vertical-align: middle; }
tbody tr:nth-child(even) { background: #fafcfe; }
tbody tr:hover { background: #f0f6fc; }
td.num, th.num { text-align: right; font-variant-numeric: tabular-nums; }
td.mono, .mono { font-family: Consolas, "Courier New", monospace; }
td.muted, .muted { color: #6b7280; }
.empty { text-align: center; color: #9aa3af; padding: 32px 0; }
a.link { color: #2d5480; text-decoration: none; }
a.link:hover { text-decoration: underline; }
.badge { display: inline-block; padding: 2px 10px; border-radius: 11px; font-size: 12px; font-weight: 600; white-space: nowrap; }
.badge-pending { background: #fff3e0; color: #b45309; border: 1px solid #f6c377; }
.badge-approved { background: #e7f6ec; color: #166534; border: 1px solid #8fd0a4; }
.badge-rejected { background: #fdeaea; color: #b91c1c; border: 1px solid #f0a6a6; }
.alert { padding: 10px 14px; border-radius: 5px; margin-bottom: 16px; font-size: 13px; }
.alert-error { background: #fdeaea; border: 1px solid #f0a6a6; color: #b91c1c; }
.alert-notice { background: #e7f6ec; border: 1px solid #8fd0a4; color: #166534; }
.alert-warn { background: #fff7e6; border: 1px solid #f6c377; color: #92400e; }
.kv { display: grid; grid-template-columns: repeat(4, minmax(0, 1fr)); gap: 10px 20px; }
.kv .k { color: #6b7280; font-size: 12px; }
.kv .v { font-weight: 600; word-break: break-all; }
.rows > .row { padding: 7px 0; border-bottom: 1px dashed #e5e9f0; }
.rows > .row:last-child { border-bottom: none; }
.total-row { font-size: 16px; font-weight: 700; color: #1f3a5f; }
.danger { color: #b91c1c; font-weight: 700; }
.btn {
  display: inline-block;
  padding: 8px 20px;
  border: 1px solid #1f3a5f;
  border-radius: 4px;
  background: #1f3a5f;
  color: #fff;
  font-size: 14px;
  text-decoration: none;
  cursor: pointer;
}
.btn:hover { background: #2d5480; }
.btn-approve { background: #166534; border-color: #166534; }
.btn-approve:hover { background: #1c7a40; }
.btn-reject { background: #fff; border-color: #b91c1c; color: #b91c1c; }
.btn-reject:hover { background: #fdeaea; }
form { margin: 0; }
.inline-form { display: inline-block; margin-right: 12px; }
.reject-form { margin-top: 16px; padding-top: 16px; border-top: 1px dashed #e5e9f0; }
.reject-form label { display: block; font-size: 13px; color: #6b7280; margin-bottom: 6px; }
.reject-form textarea {
  width: 100%;
  max-width: 520px;
  padding: 8px 10px;
  border: 1px solid #cfd8e3;
  border-radius: 4px;
  font-family: inherit;
  font-size: 13px;
  resize: vertical;
}
.reject-form textarea:focus { outline: none; border-color: #2d5480; }
.reject-form button { margin-top: 10px; }
.msg-page { max-width: 640px; margin: 90px auto; }
.msg-page .msg { font-size: 16px; color: #1f3a5f; font-weight: 600; }
"""


def _esc(value: object) -> str:
    return html.escape("" if value is None else str(value))


def _money(value: object) -> str:
    try:
        return _esc(yuan(value))
    except (ValueError, ArithmeticError):
        return _esc(value)


def _factor(value: object) -> str:
    try:
        return fmt_money(value)
    except (ValueError, ArithmeticError):
        return _esc(value)


def _upper(value: object) -> str:
    try:
        return _esc(rmb_upper(value))
    except (ValueError, ArithmeticError, KeyError):
        return "—"


def _badge(status: object) -> str:
    text = "" if status is None else str(status)
    css = _BADGE_CLASS.get(text, "badge")
    return f'<span class="{css}">{_esc(text)}</span>'


def _alerts(error: str | None = None, notice: str | None = None) -> str:
    parts = []
    if error:
        parts.append(f'<div class="alert alert-error">{_esc(error)}</div>')
    if notice:
        parts.append(f'<div class="alert alert-notice">{_esc(notice)}</div>')
    return "".join(parts)


def _page(title: str, body: str) -> str:
    return (
        "<!DOCTYPE html>\n"
        '<html lang="zh-CN">\n<head>\n<meta charset="utf-8">\n'
        f"<title>{_esc(title)}</title>\n<style>{_STYLE}</style>\n</head>\n"
        f"<body><div class=\"page\">{body}</div></body>\n</html>"
    )


def _filter_bar(current: str) -> str:
    links = []
    for name in FILTERS:
        query = "/?status=" + quote(name, safe="")
        cls = "filter current" if name == current else "filter"
        links.append(f'<a class="{cls}" href="{query}">{_esc(name)}</a>')
    return '<nav class="filters"><span class="label">筛选：</span>' + "".join(links) + "</nav>"


def render_list_page(records: list[dict], status_filter: str, error: str | None = None) -> str:
    current = status_filter if status_filter in FILTERS else FILTER_ALL
    rows = []
    for record in records:
        quotation_id = _esc(record.get("quotation_id"))
        rows.append(
            "<tr>"
            f'<td class="mono">{quotation_id}</td>'
            f"<td>{_esc(record.get('customer_name'))}</td>"
            f'<td class="num">{_money(record.get("total"))}</td>'
            f"<td>{_badge(record.get('status'))}</td>"
            f'<td class="muted">{_esc(record.get("created_at"))}</td>'
            f'<td><a class="link" href="/quotations/{quotation_id}">查看</a></td>'
            "</tr>"
        )
    if not rows:
        rows.append('<tr><td colspan="6" class="empty">暂无报价单</td></tr>')

    body = (
        '<header class="topbar"><h1>报价单审核与下载平台</h1>'
        '<div class="sub">售前提交 · 审核通过后生成 Odoo 销售订单与报价单</div></header>'
        + _alerts(error=error)
        + '<section class="card">'
        + _filter_bar(current)
        + "<table><thead><tr>"
        "<th>编号</th><th>客户</th><th class=\"num\">金额</th><th>状态</th><th>创建时间</th><th>操作</th>"
        "</tr></thead><tbody>"
        + "".join(rows)
        + "</tbody></table></section>"
    )
    return _page("报价单审核与下载平台", body)


def _detail_header(record: dict) -> str:
    quotation_id = _esc(record.get("quotation_id"))
    return (
        '<header class="topbar">'
        f"<h1>报价单 {quotation_id} {_badge(record.get('status'))}</h1>"
        '<div class="sub"><a class="back" href="/">返回列表</a></div></header>'
    )


def _detail_customer(record: dict) -> str:
    # 未生成 Odoo 销售订单前，报价单号固定显示占位文案，与 docx 规范一致
    order_no = record.get("odoo_order_no")
    order_no_text = _esc(order_no) if order_no else "审核通过后生成"
    return (
        '<section class="card"><h2>客户信息</h2><div class="kv">'
        f'<div><div class="k">客户名称</div><div class="v">{_esc(record.get("customer_name"))}</div></div>'
        f'<div><div class="k">客户号</div><div class="v mono">{_esc(record.get("customer_code"))}</div></div>'
        f'<div><div class="k">客户等级</div><div class="v">{_esc(record.get("customer_level"))}</div></div>'
        f'<div><div class="k">创建时间</div><div class="v">{_esc(record.get("created_at"))}</div></div>'
        f'<div><div class="k">报价单号</div><div class="v mono">{order_no_text}</div></div>'
        "</div></section>"
    )


def _detail_items(record: dict) -> str:
    items = record.get("items") or []
    rows = []
    for index, item in enumerate(items, start=1):
        rows.append(
            "<tr>"
            f'<td class="num">{index}</td>'
            f"<td>{_esc(item.get('product_name'))}</td>"
            f"<td>{_esc(item.get('period'))}</td>"
            f'<td class="num">{_esc(item.get("quantity"))}</td>'
            f'<td class="num">{_money(item.get("unit_price"))}</td>'
            f'<td class="num">{_money(item.get("original_price"))}</td>'
            f'<td class="num">{_factor(item.get("customer_factor"))}</td>'
            f'<td class="num">{_money(item.get("amount"))}</td>'
            "</tr>"
        )
    if not rows:
        rows.append('<tr><td colspan="8" class="empty">暂无明细</td></tr>')

    return (
        '<section class="card"><h2>报价明细</h2><table><thead><tr>'
        '<th class="num">序号</th><th>产品名称</th><th>购买周期</th><th class="num">数量</th>'
        '<th class="num">单价（元）</th><th class="num">原价（元）</th>'
        '<th class="num">客户系数</th><th class="num">行金额（元）</th>'
        "</tr></thead><tbody>"
        + "".join(rows)
        + "</tbody></table></section>"
    )


def _detail_discounts(record: dict) -> str:
    items = record.get("items") or []
    customer_factor = _factor(items[0].get("customer_factor")) if items else "—"
    return (
        '<section class="card"><h2>折扣</h2><div class="rows">'
        f'<div class="row">客户等级折扣（{_esc(record.get("customer_level"))}）：'
        f"{customer_factor} —— 按客户等级适用的折扣系数</div>"
        f'<div class="row">组合折扣：{_factor(record.get("combo_factor"))} —— '
        f"{len(items)} 个不同产品组合折扣</div>"
        "</div></section>"
    )


def _detail_totals(record: dict) -> str:
    over_credit = bool(record.get("over_credit"))
    over_text = (
        '<span class="danger">是</span> <span class="muted">（原始值 '
        f"{_esc(record.get('over_credit'))}）</span>"
        if over_credit
        else "否"
    )
    return (
        '<section class="card"><h2>合计</h2><div class="rows">'
        f'<div class="row">小计：{_money(record.get("subtotal"))}</div>'
        f'<div class="row total-row">组合折扣后合计：{_money(record.get("total"))}</div>'
        f'<div class="row">大写金额：{_upper(record.get("total"))}</div>'
        f'<div class="row">信用额度：{_money(record.get("credit_limit"))}</div>'
        f'<div class="row">是否超额度：{over_text}</div>'
        "</div></section>"
    )


def _detail_review_record(record: dict) -> str:
    note = record.get("review_note")
    return (
        '<section class="card"><h2>审核记录</h2><div class="rows">'
        f'<div class="row">审核时间：{_esc(record.get("reviewed_at") or "—")}</div>'
        f'<div class="row">审核意见：{_esc(note) if note else "—"}</div>'
        "</div></section>"
    )


def _detail_actions(record: dict) -> str:
    quotation_id = _esc(record.get("quotation_id"))
    status = record.get("status")

    if status == STATUS_APPROVED:
        download_url = _esc(record.get("download_url") or f"/quotations/{quotation_id}/download")
        return (
            '<section class="card"><h2>审核通过</h2><div class="rows">'
            f'<div class="row">Odoo 销售订单号：<strong class="mono">{_esc(record.get("odoo_order_no"))}</strong></div>'
            f'<div class="row"><a class="btn" href="/quotations/{quotation_id}/download">下载报价单</a></div>'
            f'<div class="row muted">下载地址：<span class="mono">{download_url}</span></div>'
            "</div></section>"
        )

    if status == STATUS_REJECTED:
        note = record.get("review_note")
        return (
            '<section class="card"><h2>审核结果</h2>'
            '<div class="alert alert-warn">该报价单已被驳回，请售前修改后重新提交</div>'
            f'<div class="row">驳回意见：{_esc(note) if note else "—"}</div>'
            "</section>"
        )

    return (
        '<section class="card"><h2>审核操作</h2>'
        f'<form method="post" action="/quotations/{quotation_id}/approve" class="inline-form">'
        '<button type="submit" class="btn btn-approve">审核通过</button></form>'
        f'<form method="post" action="/quotations/{quotation_id}/reject" class="reject-form">'
        '<label for="review_note">驳回意见</label>'
        '<textarea id="review_note" name="review_note" rows="3" placeholder="请填写驳回原因"></textarea>'
        '<p class="muted">驳回后可由售前重新提交</p>'
        '<button type="submit" class="btn btn-reject">驳回</button>'
        "</form></section>"
    )


def render_detail_page(record: dict, error: str | None = None, notice: str | None = None) -> str:
    quotation_id = _esc(record.get("quotation_id"))
    body = (
        _detail_header(record)
        + _alerts(error=error, notice=notice)
        + _detail_customer(record)
        + _detail_items(record)
        + _detail_discounts(record)
        + _detail_totals(record)
        + _detail_review_record(record)
        + _detail_actions(record)
    )
    return _page(f"报价单 {quotation_id}", body)


def render_message_page(message: str) -> str:
    body = (
        '<header class="topbar"><h1>报价单审核与下载平台</h1></header>'
        '<div class="card msg-page">'
        f'<p class="msg">{_esc(message)}</p>'
        '<p><a class="btn" href="/">返回列表</a></p>'
        "</div>"
    )
    return _page("提示 - 报价单审核与下载平台", body)