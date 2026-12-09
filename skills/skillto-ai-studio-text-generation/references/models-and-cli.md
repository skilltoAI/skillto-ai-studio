# 文本模型与 CLI 请求

[共用 CLI 参数、报价和任务回读](../../skillto-ai-studio-cli/references/generation.md)

## 模型目录

2026-12-09 官网 Creator 账号目录快照。每次调用以当前凭据返回的模型、能力、输入规格与枚举为准。引用数量是型号级限制，具体能力可再要求必需素材。将目录的 `frontend_model_schema_uuid` 作为 `request.frontend_model_id`。

| 官网模型及 ID | 能力 | 提示词字符 | 文 / 图 / 视频 / 音频输入条数 |
| --- | --- | --- | --- |
| Gemini 3.5 Flash Lite<br>`gemini-3-5-flash-lite-text-v1` | `llm.chat` | 1–5000 | 0–1 / 0–9 / 0 / 0 |
| Gemini 3.5 Flash<br>`gemini-3-5-flash-text-v1` | `llm.chat` | 1–5000 | 0–1 / 0–9 / 0 / 0–3 |
| Gemini 3.6 Flash<br>`gemini-3-6-flash-text-v1` | `llm.chat` | 1–5000 | 0–1 / 0–9 / 0–3 / 0–3 |
| GPT-5.6 Terra<br>`gpt-5-6-terra-text-v1` | `llm.chat` | 1–5000 | 0–1 / 0–3 / 0 / 0 |
| GPT-5.5<br>`gpt-5-5-text-v1` | `llm.chat` | 1–5000 | 0–1 / 0 / 0 / 0 |
| GPT-5.6 Sol<br>`gpt-5-6-sol-text-v1` | `llm.chat` | 1–5000 | 0–1 / 0–3 / 0 / 0 |

## 生成选项

| 适用模型 | `generation_options` 字段、取值与默认值 |
| --- | --- |
| 全部模型 | `enable_thinking` 布尔值（默认 false）<br>`frequency_penalty` -2–2（默认 0）<br>`max_output_tokens` 1–8192（默认 2048）<br>`presence_penalty` -2–2（默认 0）<br>`repetition_penalty` 0–2（默认 1）<br>`temperature` 0–2（默认 1）<br>`top_k` 1–100（默认 50）<br>`top_p` 0–1（默认 1） |

## 请求与返回

- 当前文本生成目录以 `llm.chat` 筛选。按模型检查 `image_inputs`、`audio_inputs`、`video_inputs`。纯文本请求可保持四个输入数组为空。
- `max_output_tokens` 是输出上限。`temperature`、`top_p`、`top_k`、`enable_thinking` 和惩罚项按模型目录设置。传整数或数字时使用 JSON 对应类型。优先只设置任务需要的选项。
- 目录中的交付协议 `sse` 描述对应平台模型。官方 CLI `generate text` 通过 Creator MCP 取得同步工具结果，保留其状态、任务 ID、实际返回的输出与积分。如果返回成功却缺少正文，回读原任务，注明正文缺失和结算状态。

## 请求示例

将示例中的请求 ID 和幂等键换成此次任务的值。对同一任务的报价、提交与重试保持两者不变。

### 生成摘要

保存为 `text-1.json`。

```json
{
  "idempotency_key": "text-example-1-replace-with-your-key",
  "request": {
    "request_id": "text-example-1",
    "frontend_model_id": "gpt-5-6-terra-text-v1",
    "capability": "llm.chat",
    "prompt_text": "把下面文案改写成两句中文摘要，保留明确的时间信息。原文：周四上午十点，团队将在海边灯塔采集海浪声。",
    "connected_inputs": {
      "text_inputs": [],
      "image_inputs": [],
      "video_inputs": [],
      "audio_inputs": []
    },
    "generation_options": {
      "max_output_tokens": 256
    }
  }
}
```

```sh
skilltoai generate text --args-file text-1.json --quote-only --json
```

确认本次任务已获授权并在会话展示报价后，执行 `skilltoai generate text --args-file FILE --batch UUID --json`。将 `FILE` 和 `UUID` 换成原请求文件和原报价批次。
