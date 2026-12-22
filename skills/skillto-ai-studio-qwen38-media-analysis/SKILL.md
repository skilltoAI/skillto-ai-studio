---
name: skillto-ai-studio-qwen38-media-analysis
description: Use the LAN AMD-PAD Qwen3.8 service for multimodal image or video understanding, content classification, frame extraction, shot-by-shot breakdowns, OCR, and structured media analysis. Use when local media must be inspected or classified; do not use for downloading protected media or ordinary text-only questions.
---

# skillto-ai-studio-qwen38-media-analysis

指定工作台时先用 `studio_workspace_list` 核对机器名、端口及实例。依[多机操作指引](../skillto-ai-studio/references/workspace-targets.md)，每次 STASS MCP 增删改查及回读均带同一 `studio_target`。目标不明确或不可用时停止，不切回本机。

## STASS 序列号

从用户输入中识别完整的 STASP（页面、Topic、表格，后接 6 位）、STASR（行、卡片，后接 8 位）、STAPP / STAPR（skillto.ai 同类对象，位数分别为 6 / 8）。编号后缀由大写英文字母和数字组成。先去重，再发现当前实例的只读 STASS MCP 工具 stass_resolve，按 serials 数组查询，使用相应条目的 JSON 和定位链接继续任务。新增工作台页面、Topic、表格、行或卡片时，复用业务入口的服务端自动发号，用 MCP 回读编号。新增界面接入公共编号和复制组件。工具缺失或上游不可用时，说明缺失的能力并保留现有授权和操作边界。

Use the fixed internal AMD-PAD OpenAI-compatible Responses endpoint `http://192.168.3.188:8080/v1` with model `qwen3.8-35b-a3b-q6`. These non-secret deployment constants are intentionally embedded in the scripts because this skill is for the stable internal environment. Supply credentials through `QWEN38_API_KEY`, never in this skill or source files. Keep source media local unless the user explicitly requests another destination.

## Route The Task

- Single image, a small frame set, OCR, or classification: use cross-platform `scripts/invoke_qwen38.py`. Windows users may use `scripts/invoke-qwen38.ps1`.
- Video sampling: run cross-platform `scripts/extract_frames.py`, then analyze the resulting manifest and frames with `scripts/invoke_qwen38.py`. Windows PowerShell wrappers remain available.
- Full shot breakdown: read `references/shot-analysis.md` before extracting frames.
- AMD-PAD CLI operations (`status`, `chat`, `json-chat`, `vision`, `ocr`): use cross-platform `scripts/qwen38_cli.py`. On Windows, `scripts/qwen38-remote-cli.ps1` also supports these commands; its extra `native` mode is only for authorized SSH maintenance.
- Large batches: start with a coarse pass, then sample densely only around transitions or uncertain segments. Avoid sending near-duplicate frames.

## Required Behavior

1. Confirm the input paths and requested deliverable. Do not modify the source media.
2. For video, record duration and sampling policy. Prefer interval sampling for general understanding and scene sampling for editing analysis.
3. Ask Qwen for JSON when results will be merged, sorted, filtered, or exported. Treat model JSON as untrusted and validate it before downstream use.
4. Separate direct observations from interpretation. Preserve timestamps and frame filenames so every claim is traceable.
5. Report sampling gaps and uncertainty. Do not claim a full-video review when only sampled frames were inspected.
6. Do not bypass DRM, paywalls, authentication, or other access controls.

## Common Commands

Resolve the skill directory from the host's loaded skill location. The following
paths illustrate Codex defaults; for Claude Code use its loaded personal,
project, or plugin skill directory instead.

macOS/Linux:

```sh
skill_root="${CODEX_HOME:-$HOME/.codex}/skills/skillto-ai-studio-qwen38-media-analysis"

python3 "$skill_root/scripts/qwen38_cli.py" status
python3 "$skill_root/scripts/qwen38_cli.py" vision ./frame.jpg \
  "Describe the scene, visible text, people, actions, and safety risks."
python3 "$skill_root/scripts/qwen38_cli.py" json-chat \
  "Return a JSON taxonomy for these labels: tutorial, interview, ad."
python3 "$skill_root/scripts/extract_frames.py" ./input.mp4 ./input-frames \
  --interval 5 --max-frames 120
```

Windows PowerShell:

```powershell
$codexHome = if ($env:CODEX_HOME) { $env:CODEX_HOME } else { Join-Path $HOME '.codex' }
$skill = Join-Path $codexHome 'skills\skillto-ai-studio-qwen38-media-analysis'

& "$skill\scripts\invoke-qwen38.ps1" -ImagePath 'E:\media\frame.jpg' `
  -Prompt 'Describe the scene, visible text, people, actions, and safety risks.'

& "$skill\scripts\invoke-qwen38.ps1" -ImagePath 'E:\media\frame.jpg' `
  -Prompt 'Classify this frame. Return JSON with category, confidence, evidence, and alternatives.' -Json

& "$skill\scripts\extract-frames.ps1" -VideoPath 'E:\media\input.mp4' `
  -OutputDirectory 'E:\media\input-frames' -IntervalSeconds 5 -MaxFrames 120

& "$skill\scripts\qwen38-remote-cli.ps1" status
& "$skill\scripts\qwen38-remote-cli.ps1" json-chat 'Return a JSON taxonomy for these labels: tutorial, interview, ad.'
```

The Python entrypoints use only the standard library for HTTP and image requests. Frame extraction prefers `ffmpeg`/`ffprobe`; on macOS install them with `brew install ffmpeg`. If FFmpeg is unavailable, `extract_frames.py` falls back to `extract_frames_cv.py`, which requires the `opencv-python` package.

## Outputs

For a shot breakdown, default to a UTF-8 JSONL or Markdown table containing: time range, frame evidence, shot scale, camera movement, subject/action, setting, dialogue or visible text, audio notes when separately available, narrative function, content labels, confidence, and uncertainty.

The vision model receives images, not the audio track. Never invent speech, music, or sound effects from silent frames. Use a transcription/audio tool when audio analysis is requested, then align those results by timestamp.
