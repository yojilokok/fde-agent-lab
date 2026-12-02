---
name: quote-workflow
description: 计算云产品整单报价，返回实付合计、报价状态、报价单号与详情链接。当客户询问具体金额、要求报价、比价，或需要判断信用额度是否够用时使用。
version: 1.1.0
---

# 云产品报价

调用报价服务，取得整单实付合计与审核单号。**所有金额只能来自本技能返回结果，不得自行计算。**

## 何时使用

- 客户询问具体金额、要求报价、比价
- 需要判断信用额度是否够用、要不要给降级方案

## 何时不要使用

- 只问产品配置、规格参数、计费模式说明
- 只问政策条款、合同条款、发票问题

## 调用方法

```bash
python scripts/quote.py --customer-code <客户编号> --items '<产品明细 JSON 数组>'
```

参数由客户的实际需求决定，下面仅是一组示例（客户 C002、包 3 年、s6.large.2.linux 1 台）：

```bash
python scripts/quote.py --customer-code C002 --items '[{"product_name":"s6.large.2.linux (cn-north-4)","period":"3y","quantity":1}]'
```

**参数说明**

| 参数 | 必填 | 取值说明 |
| --- | --- | --- |
| `--customer-code` | 是 | 客户编号，取产品库里已登记的客户编号（当前有 C001、C002、C003）。客户未提供时必须先询问，不得猜测或默认 |
| `--items` | 是 | 产品明细 JSON 数组文本，可含多个产品。每个元素三个字段：`product_name`（产品名称，须与产品库完全一致，区分大小写与括号）、`period`（`monthly` 包月 / `1y` / `2y` / `3y`）、`quantity`（正整数，ECS 为台数，容量型为 GiB 数） |

**多产品示例**（组合报价，三个不同产品会触发组合折扣）：

```bash
python scripts/quote.py --customer-code C002 --items '[{"product_name":"s6.large.2.linux (cn-north-4)","period":"3y","quantity":1},{"product_name":"极速型SSD V2 (容量)","period":"1y","quantity":500},{"product_name":"通用型SSD V2 (容量)","period":"1y","quantity":200}]'
```

**返回示例**

```json
{
  "ok": true,
  "total": "2712.20",
  "status": "已推送审核",
  "quotation_id": "Q20261116005",
  "detail_url": "/quotations/Q20261116005",
  "reply_text": ""
}
```

## 结果怎么用

| 字段 | 含义 | 怎么用 |
| --- | --- | --- |
| `ok` | 调用是否成功 | 为 false 时读 `error`，如实告知客户系统暂不可用 |
| `total` | 实付合计（元，2 位小数） | **唯一金额依据**，原样报给客户，不得四舍五入或二次计算 |
| `status` | 已推送审核 / 已降级 / 推送失败 | 分别对应：已提交审核、超信用额度被降级、推送失败 |
| `quotation_id` | 报价单编号 | 告知客户可用于查询 |
| `detail_url` | 详情与下载链接 | 审核通过后可提供下载 |
| `reply_text` | 降级或失败话术 | 非空时直接转述给客户 |

## 硬约束

1. 金额只引用 `total`，不得自行计算、估算或凭记忆报数。
2. `status` 为「已降级」时，必须先把 `reply_text` 转述给客户，再给降级建议。
3. 脚本报错或 `ok` 为 false 时，回答「系统暂时不可用，请稍后再试」，不得编造金额。
4. 客户编号与产品名称不在上述范围内时，如实说查不到并请客户确认，不得改写名称硬凑。
5. 不得把接口地址、密钥、原始 JSON 输出给客户。
