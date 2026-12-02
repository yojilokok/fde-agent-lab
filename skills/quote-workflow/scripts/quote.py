# AI生成
# -*- coding: utf-8 -*-
"""调用 AgentArts 报价工作流运行时接口，返回精简结果。

用法：
    python scripts/quote.py --customer-code C002 --items '[{"product_name":"...","period":"3y","quantity":1}]'

说明：
    1. 请求体必须包在 inputs 里，工作流开始节点的变量名要与 key 完全一致；
    2. 响应是 SSE 流式数据，最终结果在 workflow_finished 事件的 outputs.responseContent；
    3. 金额只取自返回的 total，脚本本身不做任何计算。
"""
import argparse
import json
import os
import ssl
import urllib.error
import urllib.request
import uuid

# ============ 配置区（部署时按实际情况替换）============
API_URL = ("https://defaultgw-xxxx.cn-southwest-2.huaweicloud-agentarts.com"
           "/runtimes/agent-arts-f58724a56e2f45829cc905f49f7a5a6c/invocations")
# 运行时「入站身份认证」选择 API Key 后，在运行时详情页 URN 处获取
# 密钥不入代码库：通过环境变量 QUOTE_WORKFLOW_API_KEY 注入
API_KEY = os.environ.get("QUOTE_WORKFLOW_API_KEY", "")
# =====================================================


def _post(payload):
    ctx = ssl.create_default_context()
    ctx.check_hostname = False
    ctx.verify_mode = ssl.CERT_NONE
    req = urllib.request.Request(
        API_URL,
        data=json.dumps(payload, ensure_ascii=False).encode("utf-8"),
        method="POST",
    )
    req.add_header("Content-Type", "application/json")
    req.add_header("Authorization", "Bearer " + API_KEY)
    # 会话 ID：同一用户的多轮对话可复用，这里每次生成一个合法值
    req.add_header("x-hw-agentarts-session-id", uuid.uuid4().hex[:32])
    with urllib.request.urlopen(req, timeout=180, context=ctx) as resp:
        return resp.read().decode("utf-8", "ignore")


def _parse_sse(raw):
    """从 SSE 流里取出工作流最终输出；失败时抛 ValueError 并带原因。"""
    chunks = []
    summary = ""
    error_msg = ""
    for line in raw.splitlines():
        line = line.strip()
        if not line.startswith("data:"):
            continue
        text = line[5:].strip()
        if text in ("", "[DONE]"):
            continue
        try:
            event = json.loads(text)
        except json.JSONDecodeError:
            continue
        kind = event.get("event")
        data = event.get("data") or {}
        if kind == "message":
            if isinstance(data.get("text"), str):
                chunks.append(data["text"])
            if isinstance(data.get("summary"), str):
                summary = data["summary"]
        elif kind == "workflow_finished":
            status = data.get("status") or {}
            if status.get("desc") not in (None, "succeeded"):
                error_msg = "工作流执行失败：%s" % status.get("desc")
            outputs = data.get("outputs") or {}
            content = outputs.get("responseContent")
            if isinstance(content, str):
                summary = content
        elif kind == "error":
            error_msg = data.get("message") or data.get("error_msg") or "工作流执行报错"

    if error_msg:
        raise ValueError(error_msg)
    raw_json = summary or "".join(chunks)
    if not raw_json.strip():
        raise ValueError("工作流未返回内容")
    try:
        return json.loads(raw_json)
    except json.JSONDecodeError:
        raise ValueError("工作流返回内容不是合法 JSON：%s" % raw_json[:200])


def main():
    parser = argparse.ArgumentParser(description="调用云产品报价工作流")
    parser.add_argument("--customer-code", required=True, help="客户编号，如 C002")
    parser.add_argument("--items", required=True, help="产品明细 JSON 数组文本")
    args = parser.parse_args()

    try:
        items = json.loads(args.items)
    except json.JSONDecodeError:
        print(json.dumps({"ok": False, "error": "items 不是合法的 JSON 数组文本"}, ensure_ascii=False))
        return
    if not isinstance(items, list) or not items:
        print(json.dumps({"ok": False, "error": "items 必须是非空数组"}, ensure_ascii=False))
        return

    payload = {"inputs": {"customer_code": args.customer_code.strip(), "items": items}}

    try:
        raw = _post(payload)
    except urllib.error.HTTPError as exc:
        detail = exc.read().decode("utf-8", "ignore")[:300]
        print(json.dumps({"ok": False, "error": "HTTP %s：%s" % (exc.code, detail)}, ensure_ascii=False))
        return
    except Exception as exc:
        print(json.dumps({"ok": False, "error": "调用失败：%r" % (exc,)}, ensure_ascii=False))
        return

    try:
        result = _parse_sse(raw)
    except ValueError as exc:
        print(json.dumps({"ok": False, "error": str(exc)}, ensure_ascii=False))
        return

    print(json.dumps({
        "ok": True,
        "total": result.get("total", ""),
        "status": result.get("status", ""),
        "quotation_id": result.get("quotation_id", ""),
        "detail_url": result.get("detail_url", ""),
        "reply_text": result.get("reply_text", ""),
    }, ensure_ascii=False))


if __name__ == "__main__":
    main()
