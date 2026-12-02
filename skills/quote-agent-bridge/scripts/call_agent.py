# AI生成
# -*- coding: utf-8 -*-
"""把客户需求转交给报价智能体（Managed Agent），取回最终答复。

用法：
    python scripts/call_agent.py --query "C002 买 3 年 s6.large.2.linux 1 台，多少钱"
    python scripts/call_agent.py --query "<结构化需求 JSON>" --session-id c002-001 --raw
    python scripts/call_agent.py --query "..." --url "https://..." --key "xxx"   # 临时覆盖

配置（环境变量，优先于默认值）：
    QUOTE_AGENT_URL        智能体对话接口完整地址（必填）
    QUOTE_AGENT_API_KEY    智能体自己的 API Key（必填）
    QUOTE_AGENT_SESSION_ID 可选，固定会话 ID；不设则每次随机

说明：
    1. 智能体接口为 SSE 流式返回，脚本会解析事件、取 chat.final 的最终答复；
    2. 响应结构以平台为准，脚本对多种字段名做了容错，拿不到就回退拼接文本；
    3. 若所在网络有代理，请先设置 HTTPS_PROXY 环境变量。
"""
import argparse
import json
import os
import ssl
import urllib.error
import urllib.request
import uuid

_TEXT_KEYS = ("text", "content", "answer", "reply", "response", "output", "message")

# 调用地址不内置默认值：网关域名与智能体名称统一由技能根目录 config.json 的
# quote_agent_url 提供（也可用环境变量 QUOTE_AGENT_URL 或参数 --url 覆盖）。
# 不内置的理由：一旦配置缺失或漏拷，内置的旧地址会让请求静默打到旧智能体，
# 表现为 404 或返回过期结果，排查成本很高。缺失时应直接报错并提示补配置。
DEFAULT_URL = ""

_URL_HELP = (
    "请先设置环境变量 QUOTE_AGENT_URL 与 QUOTE_AGENT_API_KEY。\n"
    "  URL：AgentArts → Managed Agents → 智能体详情 → 运行时/调用路径，"
    "形如 https://{网关}.cn-southwest-2.huaweicloud-agentarts.com"
    "/runtimes/managed-{智能体名称}/invocations/v1/chat/completions\n"
    "  Key：同一页面点 URN 获取（智能体自己的 Key，不是工作流的）\n"
    "  Windows PowerShell：$env:QUOTE_AGENT_URL=\"...\"; $env:QUOTE_AGENT_API_KEY=\"...\"\n"
    "  当前状态：URL=%s，KEY=%s"
)


def _load_config():
    """依次读技能根目录的 config.json、当前目录的 config.json。

    为什么要读文件：专家执行脚本时是独立子进程，拿不到用户在终端里临时设置的
    环境变量（$env:QUOTE_AGENT_API_KEY），所以配置要落到文件里。
    """
    here = os.path.dirname(os.path.abspath(__file__))
    for path in (os.path.join(here, "..", "config.json"),
                 os.path.join(here, "config.json"),
                 os.path.join(os.getcwd(), "config.json")):
        try:
            if os.path.isfile(path):
                with open(path, encoding="utf-8") as fh:
                    data = json.load(fh)
                if isinstance(data, dict):
                    return data
        except Exception:
            continue
    return {}


def _request(url, api_key, query, session_id):
    payload = json.dumps({"query": query}, ensure_ascii=False).encode("utf-8")
    req = urllib.request.Request(url, data=payload, method="POST")
    req.add_header("Content-Type", "application/json")
    req.add_header("Authorization", "Bearer " + api_key)
    req.add_header("X-Hw-Agentarts-Session-Id", session_id)

    ctx = ssl.create_default_context()
    ctx.check_hostname = False
    ctx.verify_mode = ssl.CERT_NONE
    with urllib.request.urlopen(req, timeout=180, context=ctx) as resp:
        return resp.read().decode("utf-8", "ignore")


def _parse_events(raw):
    """解析 SSE：兼容 data: / event: / id: 三行格式，也兼容裸 JSON 行。"""
    events = []
    for line in raw.splitlines():
        line = line.strip()
        if not line:
            continue
        if line.startswith("data:"):
            text = line[5:].strip()
        elif line.startswith("{") or line.startswith("["):
            text = line
        else:
            continue
        if text in ("", "[DONE]"):
            continue
        try:
            events.append(json.loads(text))
        except json.JSONDecodeError:
            continue
    return events


def _pick_text(node):
    """从事件数据里尽量捞出一段可读文本。"""
    if isinstance(node, str):
        return node
    if isinstance(node, dict):
        for key in _TEXT_KEYS:
            value = node.get(key)
            if isinstance(value, str) and value.strip():
                return value
        for value in node.values():
            got = _pick_text(value)
            if got:
                return got
    if isinstance(node, list):
        parts = [_pick_text(x) for x in node]
        parts = [p for p in parts if p]
        if parts:
            return "\n".join(parts)
    return ""


def _extract_reply(events):
    """只取正式答复，跳过思考过程与工具事件。

    平台事件类型（event_type 字段）：
      chat.reasoning  模型思考过程（可能中英混杂，不能给客户看）
      chat.delta      正式答复增量（要的就是这个）
      chat.tool_*     工具调用与结果
      chat.final      终态
      chat.usage_* / context.usage  用量统计
    """
    final_text = ""
    error_text = ""
    chunks = []

    for ev in events:
        if not isinstance(ev, dict):
            continue
        # 平台用 event_type；兼容 event / type 旧写法
        etype = str(ev.get("event_type") or ev.get("event") or ev.get("type") or "").lower()
        data = ev.get("data") if isinstance(ev.get("data"), dict) else ev

        if "error" in etype:
            error_text = _pick_text(data) or error_text
            continue

        if etype.startswith("chat.final") or etype in ("final", "done", "completed", "end"):
            content = data.get("content") if isinstance(data, dict) else None
            final_text = _pick_text(content) or final_text
            continue

        # 跳过思考、工具调用、用量统计
        if (etype.startswith("chat.reasoning") or etype.startswith("chat.tool")
                or etype.startswith("chat.usage") or etype.startswith("context.")):
            continue

        # 正式答复增量
        if etype.startswith("chat.delta") or etype in ("delta", "message", ""):
            text = ""
            if isinstance(data, dict):
                for key in ("content", "delta", "text"):
                    value = data.get(key)
                    if isinstance(value, str) and value.strip():
                        text = value
                        break
            elif isinstance(data, str):
                text = data
            chunks.append(text)

    if final_text.strip():
        return final_text.strip(), error_text
    joined = "".join(c for c in chunks if c).strip()
    return joined, error_text


def main():
    parser = argparse.ArgumentParser(description="把需求转给报价智能体并取回结果")
    parser.add_argument("--query", required=True, help="客户原话或结构化需求 JSON")
    parser.add_argument("--session-id", default="", help="会话 ID，可选")
    parser.add_argument("--url", default="", help="临时覆盖 QUOTE_AGENT_URL")
    parser.add_argument("--key", default="", help="临时覆盖 QUOTE_AGENT_API_KEY")
    parser.add_argument("--raw", action="store_true", help="额外输出原始事件流")
    args = parser.parse_args()

    cfg = _load_config()
    url = (args.url or os.environ.get("QUOTE_AGENT_URL", "")
           or str(cfg.get("quote_agent_url") or "") or DEFAULT_URL).strip()
    api_key = (args.key or os.environ.get("QUOTE_AGENT_API_KEY", "")
               or str(cfg.get("quote_agent_api_key") or "")).strip()
    if not url or not api_key:
        print(json.dumps({"ok": False,
                          "error": _URL_HELP % (url or "未设置", "已设置" if api_key else "未设置")},
                         ensure_ascii=False))
        return

    session_id = (
        args.session_id.strip()
        or os.environ.get("QUOTE_AGENT_SESSION_ID", "").strip()
        or str(cfg.get("quote_agent_session_id") or "").strip()
        or uuid.uuid4().hex[:32]
    )

    try:
        raw = _request(url, api_key, args.query, session_id)
    except urllib.error.HTTPError as exc:
        detail = exc.read().decode("utf-8", "ignore")[:300]
        hint = ""
        if exc.code == 401:
            hint = "（API Key 无效或不是该智能体的 Key）"
        elif exc.code == 404:
            hint = "（调用地址不存在：检查智能体名称与域名是否变更）"
        print(json.dumps({"ok": False, "error": "HTTP %s %s%s" % (exc.code, detail, hint)},
                         ensure_ascii=False))
        return
    except Exception as exc:
        print(json.dumps({"ok": False, "error": "调用失败：%r；若网络有代理请设置 HTTPS_PROXY" % (exc,)},
                         ensure_ascii=False))
        return

    if "<title>HIS Proxy" in raw or "Proxy Notification" in raw:
        print(json.dumps({"ok": False,
                          "error": "响应是企业网络代理的拦截页，请求未到达平台；请换网络或配置 HTTPS_PROXY"},
                         ensure_ascii=False))
        return

    events = _parse_events(raw)
    reply, error_text = _extract_reply(events)

    if error_text and not reply:
        print(json.dumps({"ok": False, "error": error_text[:300]}, ensure_ascii=False))
        return

    if not reply.strip():
        print(json.dumps({"ok": False,
                          "error": "未从响应中解析出答复，请加 --raw 查看原始事件流",
                          "raw_sample": raw[:500]}, ensure_ascii=False))
        return

    result = {"ok": True, "reply": reply}
    if args.raw:
        result["events"] = events[:50]
    print(json.dumps(result, ensure_ascii=False))


if __name__ == "__main__":
    main()
