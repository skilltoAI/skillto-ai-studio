# 视频模型与 CLI 请求

[共用 CLI 参数、报价和任务回读](../../skillto-ai-studio-cli/references/generation.md)

## 模型目录

2026-12-09 官网 Creator 账号目录快照。每次调用以当前凭据返回的模型、能力、输入规格与枚举为准。引用数量是型号级限制，具体能力或所选线路可再要求必需素材。将目录的 `frontend_model_schema_uuid` 作为 `request.frontend_model_id`。

| 官网模型及 ID | 能力 | 提示词字符 | 文 / 图 / 视频 / 音频输入条数 |
| --- | --- | --- | --- |
| Seedance2.0-廉价版<br>`seedance-2-0-cheap-video-v1` | `video.first_last_frame_to_video`、`video.image_to_video`、`video.multimodal_to_video` | 1–5000 | 0–1 / 0–9 / 0–3 / 0–3 |
| SD2.5 廉价版<br>`seedance-2-5-cheap-video-v1` | `video.first_last_frame_to_video`、`video.image_to_video`、`video.multimodal_to_video` | 1–5000 | 0–1 / 0–30 / 0–10 / 0–10 |
| L sd 2.5<br>`l-sd-2-5-video-v1` | `video.multimodal_to_video` | 1–5000 | 0–1 / 0–30 / 0–10 / 0–10 |
| SD-2.5-长时廉价版<br>`sd-2-5-long-cheap-video-v1` | `video.multimodal_to_video` | 1–5000 | 0–1 / 0–30 / 0–10 / 0–10 |
| H3 角色迁移<br>`rw-h3-character-transfer-video-v1` | `video.multimodal_to_video` | 1–20480 | 0–1 / 1–7 / 1 / 0 |
| SD-2.0-长时廉价版<br>`sd-2-0-long-cheap-video-v1` | `video.multimodal_to_video` | 1–5000 | 0–1 / 1–9 / 0–3 / 0–3 |
| Minimax H3<br>`minimax-h3-video-v1` | `video.multimodal_to_video` | 1–5000 | 0–1 / 0–9 / 0–3 / 0–3 |
| Google Omni<br>`suchuang-google-omni-v1` | `video.multimodal_to_video` | 1–20000 | 0 / 0–9 / 0–1 / 0 |
| Grok Imagine<br>`suchuang-grok-imagine-v1` | `video.multimodal_to_video` | 1–20000 | 0 / 0–7 / 0 / 0 |

## 生成选项

| 适用模型 | `generation_options` 字段、取值与默认值 |
| --- | --- |
| `seedance-2-0-cheap-video-v1` | `aspect_ratio` 16:9 / 9:16 / 4:3 / 3:4 / 1:1（默认 16:9）<br>`duration_seconds` 5–15（默认 5）<br>`enable_audio` 布尔值（默认 true）<br>`generation_count` 1 / 2 / 4（默认 1）<br>`resolution` 720p（默认 720p） |
| `seedance-2-5-cheap-video-v1` | `aspect_ratio` 16:9 / 9:16 / 4:3 / 3:4 / 1:1（默认 16:9）<br>`duration_seconds` 4–30（默认 4）<br>`enable_audio` 布尔值（默认 true）<br>`generation_count` 1 / 2 / 4（默认 1）<br>`resolution` 480p / 720p / 1080p（默认 720p） |
| `l-sd-2-5-video-v1` | `aspect_ratio` 16:9 / 9:16 / 4:3 / 3:4 / 1:1 / 21:9（默认 16:9）<br>`duration_seconds` 4–30（默认 5）<br>`enable_audio` 布尔值（默认 true）<br>`generation_count` 1 / 2 / 4（默认 1）<br>`resolution` 480p / 720p / 1080p（默认 720p） |
| `sd-2-5-long-cheap-video-v1` | `aspect_ratio` 1:1 / 16:9 / 9:16 / 3:4 / 4:3 / 21:9（默认 16:9）<br>`duration_seconds` 4–30（默认 4）<br>`enable_audio` 布尔值（默认 true）<br>`generation_count` 1 / 2 / 4（默认 1）<br>`resolution` 720p（默认 720p） |
| `rw-h3-character-transfer-video-v1` | `aspect_ratio` 1:1 / 2:3 / 3:2 / 3:4 / 4:3 / 9:16 / 16:9 / 21:9（默认 3:4）<br>`duration_seconds` 1–15（默认 15）<br>`generation_count` 1（默认 1） |
| `sd-2-0-long-cheap-video-v1` | `aspect_ratio` 16:9 / 9:16 / 1:1 / 4:3 / 3:4（默认 16:9）<br>`duration_seconds` 15（默认 15）<br>`enable_audio` 布尔值（默认 true）<br>`generation_count` 1 / 2 / 4（默认 1）<br>`resolution` 480p / 720p（默认 720p） |
| `minimax-h3-video-v1` | `aspect_ratio` 16:9 / 9:16 / 4:3 / 3:4 / 1:1 / 21:9（默认 16:9）<br>`duration_seconds` 5–15（默认 5）<br>`enable_thinking` 布尔值（默认 false）<br>`frequency_penalty` -2–2（默认 0）<br>`generation_count` 1 / 2 / 4（默认 1）<br>`max_output_tokens` 1–8192（默认 2048）<br>`presence_penalty` -2–2（默认 0）<br>`repetition_penalty` 0–2（默认 1）<br>`resolution` 768p / 2k（默认 768p）<br>`temperature` 0–2（默认 1）<br>`top_k` 1–100（默认 50）<br>`top_p` 0–1（默认 1） |
| `suchuang-google-omni-v1` | `aspect_ratio` 16:9 / 9:16（默认 16:9）<br>`duration_seconds` 3–10（默认 10）<br>`generation_count` 1 / 2 / 4（默认 1）<br>`resolution` 720p（默认 720p） |
| `suchuang-grok-imagine-v1` | `aspect_ratio` 16:9 / 9:16（默认 16:9）<br>`duration_seconds` 6–10（默认 10）<br>`generation_count` 1 / 2 / 4（默认 1） |

## 模式与参数

- 表中参考数量是模型目录的整体范围。首尾帧、单图驱动和多模态分别按所选能力核对必需素材与顺序。
- H3 角色转绘 `rw-h3-character-transfer-video-v1` 要求 1 个授权参考视频和 1–7 张角色图，支持 1–15 秒，默认 15 秒。H3 通用模型的额外采样参数见目录表，只有所选能力确实需要时才传。
- `generation_count` 是一次请求的生成数量。改变数量、时长、画幅或路线后重新报价。

## 请求示例

将示例中的请求 ID 和幂等键换成此次任务的值。对同一任务的报价、提交与重试保持两者不变。

### 5 秒视频

保存为 `video-1.json`。

```json
{
  "idempotency_key": "video-example-1-replace-with-your-key",
  "request": {
    "request_id": "video-example-1",
    "frontend_model_id": "suchuang-google-omni-v1",
    "capability": "video.multimodal_to_video",
    "prompt_text": "固定镜头拍摄海边灯塔，暮色中浪花轻拍礁石。",
    "connected_inputs": {
      "text_inputs": [],
      "image_inputs": [],
      "video_inputs": [],
      "audio_inputs": []
    },
    "generation_options": {
      "duration_seconds": 5,
      "resolution": "720p",
      "aspect_ratio": "16:9",
      "generation_count": 1
    }
  }
}
```

```sh
skilltoai generate video --args-file video-1.json --quote-only --json
```

确认本次任务已获授权并在会话展示报价后，执行 `skilltoai generate video --args-file FILE --batch UUID --json`。将 `FILE` 和 `UUID` 换成原请求文件和原报价批次。
