---
name: skillto-ai-studio-text-generation
description: 通过官网对话模型生成稿件、改写、摘要与结构化文本，可按模型使用多模态参考。用户要求通过 SkillTo.ai 官网生成文本、查询模型或使用 Creator CLI 报价时使用。
---

# SkillTo.ai 文本生成

通过官网对话模型生成稿件、改写、摘要与结构化文本，可按模型使用多模态参考。

1. 阅读 [本技能的模型和参数](references/models-and-cli.md) 及 [官网 CLI 生成操作](../skillto-ai-studio-cli/references/generation.md)。首次连接按 [官网 CLI](../skillto-ai-studio-cli/SKILL.md) 验证凭据。
2. 运行 `skilltoai models list --args-json '{"type":"text"}' --json`，按当前模型权限、能力和输入规格准备请求。
3. 使用目录中对应内容生成的 `llm.chat` 模型。采集项目也可能出现在 `type=text` 的目录里，公开数据采集交给父技能的多平台采集路由。
   - 在 `prompt_text` 说明任务、目标读者、引用资料和输出格式。按模型选择参考媒体，按任务调整 `max_output_tokens`。要求输出 JSON 时，请求中写明字段与格式，收到正文后再做解析校验。
   - CLI 的 `generation_text` 等待同步响应。保存返回的 `task_id`，正文缺失时回读原任务并核对结算。
4. 使用 `skilltoai generate text --args-file JOB.json --quote-only --json` 取报价。按共用指南在会话展示报价，再用原请求、幂等键及 `--batch UUID` 提交已获授权的任务。
5. 报告模型、结果、任务和积分回执。遇到超时或缺少结果，优先回读原任务及批次。
