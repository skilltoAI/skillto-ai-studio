# 官网 CLI 生成操作

`skilltoai` 表示本技能的 `scripts/skilltoai.mjs`，使用 Node.js 22+。Windows 可用 `scripts/skilltoai.cmd`。先执行 `auth status --json` 和 `doctor --json`。首次绑定和测试环境配置见 [CLI 指南](cli.md)。[Creator MCP 接口](api-contract.md) 给出工具、请求格式和 REST 兼容路径。

| 生成任务 | 子技能及模型参数 |
| --- | --- |
| 视频 | [视频模型与请求](../../skillto-ai-studio-video-generation/references/models-and-cli.md) |
| 音频 | [音频模型与请求](../../skillto-ai-studio-audio-generation/references/models-and-cli.md) |
| 图片 | [图片模型与请求](../../skillto-ai-studio-image-generation/references/models-and-cli.md) |
| 文本 | [文本模型与请求](../../skillto-ai-studio-text-generation/references/models-and-cli.md) |

## 发现模型和线路

```sh
skilltoai tools:list --toolset generation --json
skilltoai models list --args-json '{"type":"audio"}' --json
skilltoai routes list --args-json '{"frontend_model_id":"rw-doubao-seed-audio-15-generation","capability":"audio.text_to_audio"}' --json
```

请把 `audio` 换成 `video`、`image` 或 `text` 查询对应目录。选定目录条目的 `frontend_model_schema_uuid`、`capability_type_codes` 和 `input_schema`。路由可用性取决于账号与实际模型能力。文本目录中的公开采集条目由 [采集技能](../../skillto-ai-studio-social-collection/SKILL.md) 处理。

## 参数和请求文件

| 维度 | 约定 |
| --- | --- |
| 子命令 | `generate video`、`generate audio`、`generate image`、`generate text` |
| 参数来源 | `--args-file FILE` 读取 UTF-8 JSON。较短请求可用 `--args-json JSON`。二者选一。 |
| 模型 | `request.frontend_model_id` 使用模型目录返回的 `frontend_model_schema_uuid`。`--model ID` 可以覆盖。 |
| 能力与参数 | `request.capability` 选目录公开的能力，`generation_options` 遵循当前模型的字段、类型和枚举。 |
| 提示词与参考素材 | 写入 `request.prompt_text` 及 `request.connected_inputs`。媒体数组用 `{"url":"https://...","mime_type":"..."}`，`mime_type` 可省略。`text_inputs` 使用字符串数组。缺少某类素材时用空数组。 |
| 幂等键 | `idempotency_key` 在 JSON 外层。同一任务的报价、执行与恢复使用同一键。`request.request_id` 也随原请求一起保存。 |
| 线路 | 默认自动调度。`--strategy auto` 或 `--route UUID` 二选一。指定线路使用 `routes list` 返回的 UUID，映射到 `request.metadata.studio_route_uuid`。 |
| 报价与执行 | `--quote-only` 获取云端批次和预计积分。`--batch UUID` 提交原批次。两阶段使用相同请求和模型、线路参数。 |
| 环境与输出 | `--env production` 或 `--env test` 选择环境。`--json` 输出机器可读结果。 |

## 报价、执行与交付

1. 运行 `skilltoai generate <type> --args-file JOB.json --quote-only --json`。从 JSON 的 `structuredContent` 读取批次号和积分，在会话展示每项估价及批次合计。批量使用 `billing batch-quote --args-file BATCH.json`，文件中的 `items` 每项包含 `tool`、`request` 和 `idempotency_key`。终端上省略 `--quote-only` 及批次的生成命令可能在同一次调用中自动提交。
2. 对已获授权的任务，用 `skilltoai generate <type> --args-file JOB.json --batch UUID --json` 提交。报价过期、模型、线路或请求变化时重新报价。如提交响应中断，先查原批次和任务，重放使用原幂等键。
3. 图片、视频、音频返回异步任务 ID，用 `skilltoai task watch TASK_ID --json` 等待。读状态用 `task get`，中断续查用 `task resume`。文本工具同步返回，必要时同样可按任务 ID 查询。交付以任务实际输出和状态为准。
4. 执行 `skilltoai billing receipt --args-json '{"batch_uuid":"UUID"}' --json`，报告云端预估、实耗、实扣和退款。缺少回执时保持待结算或未知。
