---
name: skillto-ai-studio-seedaudio15
description: 为豆包 SeedAudio 1.5 编写带时间码、分角色声线和逐词表演指导的音频提示词，按需经 SkillTo.ai 生成并校验 WAV。适合短剧对话、一人多角、情绪配音和分时声音设计。
---

# SeedAudio 1.5 分时音频

只要提示词时直接交付可复制的完整文本，离线完成。要求音频时一并交付实际提交的提示词与音频文件。分轨或其他语音模型用[通用音频生成](../skillto-ai-studio-audio-generation/SKILL.md)。

## 写出能直接录制的提示词

- 先辨认用户指定的台词、时长与格式示例。沿用定稿原句、顺序和角色，示例里的性别、朝代、语句不带进新剧。缺时长时按试读估算，说明选定的目标。时长紧张先缩短非必要间隔，保留关键停顿；需要改词时尊重原稿约束。
- 首行写“生成N秒”、内容类型、语言、口音、收音距离与声场。为每个角色选择能听出来的音区、音质与说话习惯。同一角色多次出场复用称呼与声线，情绪随情境变化。一人多角写清换声位置，单个角色的情绪转折保留同一声线。
- 每行一个连续时间段，格式为 `[MM:SS-MM:SS]角色台词：“原句”表演指导`。从零排到目标秒数。根据字数、呼吸和潜台词分配时间，快速争辩与迟疑耳语分别试读。把重音、停连和尾音落实到原句中的词，指出转折前后为什么改变力度。对白外的重音提示只引用短词。纯声音段可写 `[MM:SS-MM:SS]近处一声轻响，尾音消失`。需要叠音时在同一时段写清主次。
- 末行规定轮次、是否允许重叠、朗读范围和伴奏。干声只读台词，排除旁白、说明、拟音和配乐。画面动作转换成听得见的表演变化。

示例（按情境调整时长和词句）：

```text
生成7秒现代母女对白，普通话，近距离干声。
[00:00-00:03]女儿台词：“妈，你怎么把我的床拆了？”年轻清亮，开口像在开玩笑，到“我的床”笑意消失，最后两字抬高追问。
[00:03-00:07]母亲台词：“你上回说……过年也不回来了。”中低音略哑，压低声音解释，“说”后迟疑半拍，轻压“也”，末尾把委屈咽回去。
两人轮流说话，只读各自台词一次，不读时间和说明，无额外人声、音乐或音效。
```

## 生成与核验

先读[音频生成](../skillto-ai-studio-audio-generation/SKILL.md)与[官网 CLI 生成约定](../skillto-ai-studio-cli/references/generation.md)，沿用其鉴权、授权、素材范围和结算规则。用 Node.js 22+。下列 SKILL 是本文件所在目录，CLI 是同级技能 `../skillto-ai-studio-cli/scripts/skilltoai.mjs`，把占位符替换为绝对路径。将任务文件放在独立工作目录，JSON 使用 UTF-8。

1. 依官网 CLI 核验账号、工具和音频模型，确认 `rw-doubao-seed-audio-15-generation` 支持 `audio.text_to_audio`。只在指定线路时选择已开放的线路。当前接口通过提示词指定时长，按输出实测。模型或权限不符时说明缺口，保留用户指定的模型。
2. 纯文本请求用下列命令生成一次。脚本校验首尾、连续时间码和提示词长度，使用新文件防止覆盖任务。参考音频或图片按[模型输入规则](../skillto-ai-studio-audio-generation/references/models-and-cli.md)在报价前补入已授权引用。服务端规格变化时以实查结果为准。

```sh
node "SKILL/scripts/prepare.mjs" prompt.txt job.json
node "CLI" generate audio --args-file job.json --quote-only --json
```

3. 从 `structuredContent` 或 `content` 中的 JSON 文本读取批次与预计积分。先在会话展示逐项报价、合计和预占口径，再对已授权生成提交原请求。保留原始 job、批次和任务 ID。中断先查批次或任务，重放沿用相同幂等键。请求或价格变化须重新报价展示，避免重复付费。

```sh
node "CLI" generate audio --args-file job.json --batch BATCH_UUID --json
node "CLI" task watch TASK_ID --json
node "CLI" task get TASK_ID --json > task.json
node "CLI" billing receipt --args-file receipt-query.json --json
node "SKILL/scripts/save-wav.mjs" task.json result.wav
```

4. `receipt-query.json` 写入 `{"batch_uuid":"BATCH_UUID"}`。只将 task get 的 JSON 标准输出以 UTF-8 存入 task.json，诊断信息另存。下载脚本适用于生产环境单条 WAV，需 PATH 中可用的 FFprobe 和 FFmpeg。它校验文件头、可用的字节数、音轨、时长及完整解码，成功才写到新路径。链接失效回读原任务，多输出逐一核对。不要向媒体地址传送 Creator 凭据。
5. 对白用试听或可用的本地 ASR 核对漏句、错字、角色顺序、末句截断和实际换角时间。转写只能检查文字和估计时点，声线差异、情绪与杂音按可听证据报告。发现偏差先定位，避免截断台词或自动多次收费重抽。交付提示词、可用文件、实测规格、任务 ID 和官网预估、实耗、实扣、退回；未结算字段标为待结算。
