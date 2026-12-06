---
name: skillto-ai-studio-cli
description: 使用 SkillTo.ai 官网 CLI 和 Creator MCP 连接账号、发现模型及采集线路、报价、生成图片视频音频文本、操作画布与工作流、采集公开内容、跟踪任务和读取积分回执。
---

# SkillTo.ai 官网 CLI

Studio 子技能的官网入口。用 Node.js 22 或以上运行本技能的 `scripts/skilltoai.mjs`，下文以 `skilltoai` 代称。Windows 也可从此目录运行 `scripts/skilltoai.cmd`。各宿主以已安装技能目录定位脚本。读取 [CLI 指南](references/cli.md)。

- 运行 `auth status` 和 `doctor`。使用 SkillTo.ai Creator Key，通过现有官方 Key 页面创建，或在 Windows 终端运行 `auth setup` 隐藏输入。首次使用优先运行 auth login 绑定工作台。凭据只由运行时读取。
- 先读 `tools:list` 的实际 schema。图片、视频、音频与文本选实际可用的 FMS。素材、画布和工作流使用已发现的 Creator MCP 工具；工作台业务操作仍走 STASS MCP。
- 收费操作先读取云端报价并在聊天中展示。批量列出每项和云端合计，在 Codex 或 Claude Code 会话展示后，用原请求、batch_uuid 及稳定幂等键直接执行，不要求确认或弹网页。价格上涨或路线变动时重新报价并提示。回执缺失时先查询，重放沿用原幂等键。
- 返回结果后继续查询实际结算。展示云端预计、实耗、实扣及退款。缺字段显示未知或待结算。CLI、工作台及技能只负责展示，积分计算和余额变更全部由官网执行。
- 八平台采集按官网发现的能力执行。仅采集可使用的公开内容。上游通道由官网选择，用户可在云端提供匿名路线时锁定线路。
