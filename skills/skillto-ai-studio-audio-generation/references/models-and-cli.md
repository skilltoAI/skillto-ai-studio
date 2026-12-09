# 音频模型与 CLI 请求

[共用 CLI 参数、报价和任务回读](../../skillto-ai-studio-cli/references/generation.md)

## 模型目录

2026-12-09 官网 Creator 账号目录快照。每次调用以当前凭据返回的模型、能力、输入规格与枚举为准。引用数量是型号级限制，具体能力可再要求必需素材。将目录的 `frontend_model_schema_uuid` 作为 `request.frontend_model_id`。

| 官网模型及 ID | 能力 | 提示词字符 | 文 / 图 / 视频 / 音频输入条数 |
| --- | --- | --- | --- |
| 豆包 Seed Audio 1.5 音频生成<br>`rw-doubao-seed-audio-15-generation` | `audio.generate`、`audio.text_to_audio` | 1–5000 | 0–1 / 0–1 / 0 / 0–6 |
| 豆包 Seed Audio 1.5 音频分轨<br>`rw-doubao-seed-audio-15-separation` | `audio.audio_to_audio`、`audio.generate` | 1–5000 | 0–1 / 0 / 0 / 1 |
| Speech 2.8 HD<br>`minimax-speech-2-8-hd-audio-v1` | `audio.text_to_speech` | 1–20480 | 0–1 / 0 / 0 / 0 |

## 生成选项

| 适用模型 | `generation_options` 字段、取值与默认值 |
| --- | --- |
| 全部模型 | `generation_count` 1（默认 1） |

## Seed Audio 1.5 两个 API

| 用途 | Creator 模型与能力 | RunningHub 上游 |
| --- | --- | --- |
| 音频生成 | `rw-doubao-seed-audio-15-generation` · `audio.text_to_audio` | `POST /openapi/v2/bytedance/doubao-seed-audio-1.5/audio-generation` · [模型与计价](https://www.runninghub.cn/call-api/api-detail/2134112600000300001) |
| 音频分轨 | `rw-doubao-seed-audio-15-separation` · `audio.audio_to_audio` | `POST /openapi/v2/bytedance/doubao-seed-audio-1.5/audio-separation` · [模型页](https://www.runninghub.cn/call-api/api-detail/2134112600000300004) |

- 生成支持纯提示词，或另提供最多 6 段 WAV/MP3，每段 2–30 秒、最多 15 MB、总长最多 180 秒，或提供 1 张参考图。音频参考与参考图二选一。两项均接受 1–5000 字符的提示词。
- 生成返回 44.1 kHz WAV。想要 5 秒就在提示词写明，接口没有硬性的 `duration_seconds`，完成后核对实际时长。生成以成品时长计费，报价预占可能按 6 分钟上限计算。
- 分轨要求 1 段 2–360 秒的 WAV/MP3，最多 90 MB。提示词说明需要的声部，可能返回 1–6 条 WAV，并以源音频时长计费。`generation_count: 1` 代表一次任务。两个模型都用官网报价和回执确认实际积分。
- Speech 2.8 HD 用 `audio.text_to_speech`，从 `prompt_text` 读取待合成文案。当前目录只公开 `generation_count: 1`。

## 请求示例

将示例中的请求 ID 和幂等键换成此次任务的值。对同一任务的报价、提交与重试保持两者不变。示例中的 `example.com` 地址需替换为服务端能读取的已授权素材。

### 5 秒目标的音频生成

保存为 `audio-1.json`。

```json
{
  "idempotency_key": "audio-example-1-replace-with-your-key",
  "request": {
    "request_id": "audio-example-1",
    "frontend_model_id": "rw-doubao-seed-audio-15-generation",
    "capability": "audio.text_to_audio",
    "prompt_text": "生成仅 5 秒的轻柔雨声，第 3 秒响一次轻铃。不要配乐或说话，5 秒结束。",
    "connected_inputs": {
      "text_inputs": [],
      "image_inputs": [],
      "video_inputs": [],
      "audio_inputs": []
    },
    "generation_options": {
      "generation_count": 1
    }
  }
}
```

```sh
skilltoai generate audio --args-file audio-1.json --quote-only --json
```

### 已有音频分轨

保存为 `audio-2.json`。

```json
{
  "idempotency_key": "audio-example-2-replace-with-your-key",
  "request": {
    "request_id": "audio-example-2",
    "frontend_model_id": "rw-doubao-seed-audio-15-separation",
    "capability": "audio.audio_to_audio",
    "prompt_text": "分离人声和背景音乐，分别输出音轨。",
    "connected_inputs": {
      "text_inputs": [],
      "image_inputs": [],
      "video_inputs": [],
      "audio_inputs": [
        {
          "url": "https://example.com/voice-and-music.wav",
          "mime_type": "audio/wav"
        }
      ]
    },
    "generation_options": {
      "generation_count": 1
    }
  }
}
```

```sh
skilltoai generate audio --args-file audio-2.json --quote-only --json
```

确认本次任务已获授权并在会话展示报价后，执行 `skilltoai generate audio --args-file FILE --batch UUID --json`。将 `FILE` 和 `UUID` 换成原请求文件和原报价批次。
