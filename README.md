# FDE 企业智能体综合实验 · 课程包

> 面向 FDE 培训的企业智能体综合实验课程材料仓库（私有，仅内部使用）。
> 四平台实验：码道 CodeArts / AgentArts 工作流 / AgentArts Managed Agents / OfficeAce。

## 目录结构

```
materials/    实验指导手册（V5.25）、学员部署指南、部署文档
skills/       quote-agent-bridge（Managed Agent 桥接技能）、quote-workflow（报价工作流技能）
docs/         团队协作文档（SOP、决策记录、Feature 路线）
src/          报价服务源码（如启用）
BACKLOG.md    Feature Roadmap
```

## 快速开始（学员视角）

1. 安装 Git 与 Python 3.13+。
2. `git clone <本仓库地址>`（需内部授权）。
3. 按 `materials/学员本机部署接入指南.docx` 完成本机接入。
4. 报价技能配置：`cp skills/quote-agent-bridge/config.example.json skills/quote-agent-bridge/config.json`，填入轮换后的 API Key（或设置环境变量 `QUOTE_AGENT_API_KEY`）。

## 版本

- `v5.25` —— 手册 V5.25（当前基线），见 Releases 下载学员包。

## 环境要求

- Windows 11 / PowerShell
- Python 3.13+
- ECS 上的报价服务与 Odoo ERP 依赖见 `materials/deploy-guide.md`

## 许可

内部培训用途，保留所有权利。未经授权不得外传。
