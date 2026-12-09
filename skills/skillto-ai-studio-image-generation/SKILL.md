---
name: skillto-ai-studio-image-generation
description: 按提示词生图、参考图生图和编辑图片，按模型选择画幅、分辨率、质量和张数。用户要求通过 SkillTo.ai 官网生成图片、查询模型或使用 Creator CLI 报价时使用。
---

# SkillTo.ai 图片生成

按提示词生图、参考图生图和编辑图片，按模型选择画幅、分辨率、质量和张数。

1. 阅读 [本技能的模型和参数](references/models-and-cli.md) 及 [官网 CLI 生成操作](../skillto-ai-studio-cli/references/generation.md)。首次连接按 [官网 CLI](../skillto-ai-studio-cli/SKILL.md) 验证凭据。
2. 运行 `skilltoai models list --args-json '{"type":"image"}' --json`，按当前模型权限、能力和输入规格准备请求。
3. 按用户目标从 `image.text_to_image`、`image.image_to_image`、`image.edit` 中选择实际可用的能力。图生图与编辑请求提供参考图，并注明修改区域及保留元素。
   - 画幅、分辨率、质量、张数均以该模型当前 `generation_options` 为准。纯文生图示例用 `image-2-v1`。
   - 跟踪到任务结束，核对图片数量和文件。小与封面、IP 商店、角色卡等具体业务仍遵循父技能对应的素材、品牌与交付流程。
4. 使用 `skilltoai generate image --args-file JOB.json --quote-only --json` 取报价。按共用指南在会话展示报价，再用原请求、幂等键及 `--batch UUID` 提交已获授权的任务。
5. 报告模型、结果、任务和积分回执。遇到超时或缺少结果，优先回读原任务及批次。
