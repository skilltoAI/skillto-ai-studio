---
name: skillto-ai-studio-video-generation
description: 按提示词或参考素材生成视频，支持图生视频、首尾帧、多模态和 H3 角色转绘。用户要求通过 SkillTo.ai 官网生成视频、查询模型或使用 Creator CLI 报价时使用。
---

# SkillTo.ai 视频生成

按提示词或参考素材生成视频，支持图生视频、首尾帧、多模态和 H3 角色转绘。

1. 阅读 [本技能的模型和参数](references/models-and-cli.md) 及 [官网 CLI 生成操作](../skillto-ai-studio-cli/references/generation.md)。首次连接按 [官网 CLI](../skillto-ai-studio-cli/SKILL.md) 验证凭据。
2. 运行 `skilltoai models list --args-json '{"type":"video"}' --json`，按当前模型权限、能力和输入规格准备请求。
3. 文本或混合参考镜头先选 `video.multimodal_to_video`。明确首尾帧时选实际开放的 `video.first_last_frame_to_video`，按首帧、尾帧顺序提供两张图。图生视频选择 `video.image_to_video` 和图输入。
   - 提示词描述主体、动作、运镜、场景和声画要求。用 `duration_seconds` 控制此模型公开的目标秒数。按目录填写 `resolution`、`aspect_ratio`、`enable_audio` 和 `generation_count`。
   - 返回任务 ID 后跟踪完成，逐个核对视频文件和实际时长。参考片拆解、成片剪辑与 H3 画布搭建交给父技能相应的专题路由。
4. 使用 `skilltoai generate video --args-file JOB.json --quote-only --json` 取报价。按共用指南在会话展示报价，再用原请求、幂等键及 `--batch UUID` 提交已获授权的任务。
5. 报告模型、结果、任务和积分回执。遇到超时或缺少结果，优先回读原任务及批次。
