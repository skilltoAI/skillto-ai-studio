# 图片模型与 CLI 请求

[共用 CLI 参数、报价和任务回读](../../skillto-ai-studio-cli/references/generation.md)

## 模型目录

2026-12-09 官网 Creator 账号目录快照。每次调用以当前凭据返回的模型、能力、输入规格与枚举为准。引用数量是型号级限制，具体能力可再要求必需素材。将目录的 `frontend_model_schema_uuid` 作为 `request.frontend_model_id`。

| 官网模型及 ID | 能力 | 提示词字符 | 文 / 图 / 视频 / 音频输入条数 |
| --- | --- | --- | --- |
| GPT image-2<br>`image-2-v1` | `image.image_to_image`、`image.text_to_image` | 1–5000 | 0 / 0–10 / 0 / 0 |
| GPT image-2.5 Sunburst<br>`gpt-image-2-5-sunburst-v1` | `image.image_to_image`、`image.text_to_image` | 1–5000 | 0 / 0–16 / 0 / 0 |
| GPT image-2.5 Flare<br>`gpt-image-2-5-flare-v1` | `image.image_to_image`、`image.text_to_image` | 1–5000 | 0 / 0–16 / 0 / 0 |
| Seedream 5.0 Pro<br>`seedream-v5-pro-image-v1` | `image.edit`、`image.image_to_image` | 5–5000 | 0 / 0–10 / 0 / 0 |
| Seedream 5.0 Lite<br>`seedream-v5-lite-image-v1` | `image.edit`、`image.image_to_image` | 5–2000 | 0 / 0–10 / 0 / 0 |
| Seedream 4.5<br>`seedream-v4-5-image-v1` | `image.edit`、`image.image_to_image` | 1–5000 | 0–1 / 0–10 / 0 / 0 |
| Nano Banana Pro<br>`nano-banana-pro-image-v1` | `image.edit`、`image.image_to_image`、`image.text_to_image` | 1–5000 | 0 / 0–10 / 0 / 0 |
| Nano Banana 2<br>`nano-banana-2-image-v1` | `image.edit`、`image.image_to_image`、`image.text_to_image` | 1–5000 | 0 / 0–10 / 0 / 0 |
| Midjourney 经典版<br>`midjourney-classic-image-v1` | `image.image_to_image`、`image.text_to_image` | 1–2000 | 0 / 0–3 / 0 / 0 |
| Midjourney 动漫版<br>`niji-anime-image-v1` | `image.image_to_image`、`image.text_to_image` | 1–2000 | 0 / 0–3 / 0 / 0 |
| Nano Banana Lite 2<br>`suchuang-nano-banana-lite-2-v1` | `image.image_to_image`、`image.text_to_image` | 1–5000 | 0 / 0–14 / 0 / 0 |
| Midjourney V8<br>`midjourney-v8-image-v1` | `image.image_to_image`、`image.text_to_image` | 1–2000 | 0 / 0–3 / 0 / 0 |

## 生成选项

| 适用模型 | `generation_options` 字段、取值与默认值 |
| --- | --- |
| `image-2-v1`<br>`gpt-image-2-5-sunburst-v1`<br>`gpt-image-2-5-flare-v1` | `aspect_ratio` 16:9 / 9:16 / 4:3 / 3:4 / 1:1（默认 16:9）<br>`generation_count` 1 / 2 / 4（默认 1）<br>`resolution` 1k / 2k / 4k（默认 1k） |
| `seedream-v5-pro-image-v1` | `aspect_ratio` 16:9 / 9:16 / 4:3 / 3:4 / 3:2 / 2:3 / 1:1 / 21:9（默认 16:9）<br>`generation_count` 1 / 2 / 4（默认 1）<br>`resolution` 1k / 2k（默认 2k） |
| `seedream-v5-lite-image-v1` | `aspect_ratio` 16:9 / 9:16 / 4:3 / 3:4 / 3:2 / 2:3 / 1:1（默认 16:9）<br>`generation_count` 1 / 2 / 4（默认 1）<br>`resolution` 2k / 3k（默认 2k） |
| `seedream-v4-5-image-v1` | `aspect_ratio` 16:9 / 9:16 / 4:3 / 3:4 / 3:2 / 2:3 / 1:1（默认 16:9）<br>`generation_count` 1 / 2 / 4（默认 1）<br>`resolution` 2k（默认 2k） |
| `nano-banana-pro-image-v1`<br>`nano-banana-2-image-v1` | `aspect_ratio` 16:9 / 9:16 / 4:3 / 3:4 / 3:2 / 2:3 / 1:1（默认 16:9）<br>`generation_count` 1 / 2 / 4（默认 1）<br>`resolution` 1k / 2k / 4k（默认 1k） |
| `midjourney-classic-image-v1`<br>`niji-anime-image-v1`<br>`midjourney-v8-image-v1` | `aspect_ratio` 16:9 / 9:16 / 4:3 / 3:4 / 1:1（默认 16:9）<br>`generation_count` 1（默认 1）<br>`quality` standard / high（默认 standard） |
| `suchuang-nano-banana-lite-2-v1` | `aspect_ratio` 16:9 / 9:16 / 4:3 / 3:4 / 3:2 / 2:3 / 1:1（默认 16:9）<br>`generation_count` 1 / 2 / 4（默认 1）<br>`resolution` 1k（默认 1k） |

## 模式与参数

- 纯提示词生成使用 `image.text_to_image` 并保持 `image_inputs` 为空。图生图、编辑时按顺序提供参考图，按提示词标明各张用途。
- Seedream 三款在本次目录开放 `image.edit` 和 `image.image_to_image`。Midjourney Classic、V8 和 Niji Anime 提供 `quality`，值为 `standard` 或 `high`。
- 分辨率字符串按目录原值传，例如 `1k`。出多张使用模型允许的 `generation_count`，按实际返回的文件列表交付。

## 请求示例

将示例中的请求 ID 和幂等键换成此次任务的值。对同一任务的报价、提交与重试保持两者不变。示例中的 `example.com` 地址需替换为服务端能读取的已授权素材。

### 文生图

保存为 `image-1.json`。

```json
{
  "idempotency_key": "image-example-1-replace-with-your-key",
  "request": {
    "request_id": "image-example-1",
    "frontend_model_id": "image-2-v1",
    "capability": "image.text_to_image",
    "prompt_text": "制作横幅图，清晨的海面和一座白色灯塔，画面留出右侧空间，画面中不放文字。",
    "connected_inputs": {
      "text_inputs": [],
      "image_inputs": [],
      "video_inputs": [],
      "audio_inputs": []
    },
    "generation_options": {
      "resolution": "1k",
      "aspect_ratio": "16:9",
      "generation_count": 1
    }
  }
}
```

```sh
skilltoai generate image --args-file image-1.json --quote-only --json
```

### 参考图编辑

保存为 `image-2.json`。

```json
{
  "idempotency_key": "image-example-2-replace-with-your-key",
  "request": {
    "request_id": "image-example-2",
    "frontend_model_id": "nano-banana-2-image-v1",
    "capability": "image.edit",
    "prompt_text": "保留参考图的灯塔轮廓和构图，仅将背景改为晨雾。",
    "connected_inputs": {
      "text_inputs": [],
      "image_inputs": [
        {
          "url": "https://example.com/reference.png",
          "mime_type": "image/png"
        }
      ],
      "video_inputs": [],
      "audio_inputs": []
    },
    "generation_options": {
      "resolution": "1k",
      "aspect_ratio": "16:9",
      "generation_count": 1
    }
  }
}
```

```sh
skilltoai generate image --args-file image-2.json --quote-only --json
```

确认本次任务已获授权并在会话展示报价后，执行 `skilltoai generate image --args-file FILE --batch UUID --json`。将 `FILE` 和 `UUID` 换成原请求文件和原报价批次。
