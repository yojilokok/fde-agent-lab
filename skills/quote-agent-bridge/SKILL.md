---
name: quote-agent-bridge
description: 把客户需求转交给报价智能体（Managed Agent）并取回报价结果。当客户询问云产品价格、要求报价、比价，或需要判断信用额度是否够用时使用。
version: 1.0.0
---

# 报价智能体桥接

把整理好的客户需求转给「云报价顾问」智能体，取回它计算出的报价结果。

**不要自己算价、不要自己猜型号** —— 这个技能负责把活交给智能体，金额与型号都由智能体那边的系统产出。

## 何时使用

- 客户在 IM 里问具体金额、要求报价、要比价
- 需求已整理成结构化内容（客户号、规格描述、周期、数量）
- 需要判断信用额度是否够用

## 何时不要使用

- 只问产品配置、计费方式、政策条款（直接回答或查资料）
- 客户需求还缺关键参数（先追问，凑齐再调）

## 配置（首次使用前必须做）

配置有三处来源，按优先级：**命令行参数 → 环境变量 → 技能目录的 `config.json`**。

**推荐用 `config.json`**——因为专家调用脚本时是独立子进程，拿不到你在终端里临时设置的 `$env:` 变量，用它最稳。在技能根目录（与 `SKILL.md` 同级）放一个 `config.json`：

```json
{
  "quote_agent_url": "https://{网关}.cn-southwest-2.huaweicloud-agentarts.com/runtimes/managed-{智能体名称}/invocations/v1/chat/completions",
  "quote_agent_api_key": "智能体自己的 API Key"
}
```

| 配置项 | 必填 | 怎么取 |
| --- | --- | --- |
| `quote_agent_url` | 否（有内置默认值） | AgentArts → Managed Agents → 智能体详情 → 运行时/调用路径 |
| `quote_agent_api_key` | 是 | 同一页面点 URN 获取（**智能体自己的 Key**，不是工作流的 Key） |
| `quote_agent_session_id` | 否 | 固定会话 ID；不设则每次随机 |

也支持环境变量（`QUOTE_AGENT_URL`、`QUOTE_AGENT_API_KEY`、`QUOTE_AGENT_SESSION_ID`）与临时参数 `--url` / `--key`。都未设置时脚本会提示缺哪一项，不会盲发请求。

## 调用方法

```bash
python scripts/call_agent.py --query "C002 买 3 年 s6.large.2.linux 1 台，多少钱"
```

参数说明：

| 参数 | 必填 | 说明 |
| --- | --- | --- |
| `--query` | 是 | 交给智能体的内容。可以直接传客户原话，也可以传整理好的 JSON 文本；两者智能体都能理解 |
| `--session-id` | 否 | 会话 ID，不传则自动生成。同一客户的多轮对话建议传同一个值 |
| `--raw` | 否 | 加上后额外输出原始流式事件，排障时用 |

## 返回结果

正常时输出一段 JSON：

```json
{"ok": true, "reply": "客户 C002 购买 s6.large.2.linux 包 3 年 1 台，实付合计 2440.98 元，报价单号 Q20261116020。"}
```

失败时：

```json
{"ok": false, "error": "具体原因"}
```

## 结果怎么用

| 字段 | 用法 |
| --- | --- |
| `ok` | 为 `false` 时读 `error`，如实告知客户系统暂不可用，**不得编造金额** |
| `reply` | 智能体给出的完整答复，可以原样转述或按 IM 语气润色，但**其中的金额、单号、链接不得改动** |

## 硬约束

1. 金额、单号、下载链接只能来自 `reply`，不得自己计算或改写。
2. `ok` 为 `false` 时，回复客户「系统暂时不可用，请稍后再试」，不得用估算值填空。
3. 不得把接口地址、API Key、原始事件流发给客户。
4. 客户需求缺客户号或产品规格时，先追问，不要带着空值去调。
