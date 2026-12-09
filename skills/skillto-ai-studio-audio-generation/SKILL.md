---
name: skillto-ai-studio-audio-generation
description: 生成声音、配乐和语音，使用豆包 Seed Audio 1.5 生成或分轨，以及 MiniMax Speech 2.8 HD 语音合成。用户要求通过 SkillTo.ai 官网生成音频、查询模型或使用 Creator CLI 报价时使用。
---

# SkillTo.ai 音频生成

生成声音、配乐和语音，使用豆包 Seed Audio 1.5 生成或分轨，以及 MiniMax Speech 2.8 HD 语音合成。

1. 阅读 [本技能的模型和参数](references/models-and-cli.md) 及 [官网 CLI 生成操作](../skillto-ai-studio-cli/references/generation.md)。首次连接按 [官网 CLI](../skillto-ai-studio-cli/SKILL.md) 验证凭据。
2. 运行 `skilltoai models list --args-json '{"type":"audio"}' --json`，按当前模型权限、能力和输入规格准备请求。
3. 生成场景声、配乐或对白优先选择 Seed Audio 1.5 生成，以提示词描述声源、目标时长及起止。分轨选择 Seed Audio 1.5 分轨，提供一个音频及期望的音轨说明。纯文本合成语音选择 Speech 2.8 HD。
   - Seed Audio 两个模型的 `generation_count` 都填 `1`。提交前按模型核对参考文件长度、格式、大小和组合限制。
   - 跟踪到任务结束，逐个核对可播放文件和时长。分轨若返回多个音频，保留全部音轨和服务端实际返回的标签。
4. 使用 `skilltoai generate audio --args-file JOB.json --quote-only --json` 取报价。按共用指南在会话展示报价，再用原请求、幂等键及 `--batch UUID` 提交已获授权的任务。
5. 报告模型、结果、任务和积分回执。遇到超时或缺少结果，优先回读原任务及批次。
