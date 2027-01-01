---
name: skillto-ai-studio-talking-head-edit
description: Turn rough-cut 口播 A-roll, timecoded SRT, and optional B-roll into a publish-ready, editable video with HyperFrames planning, Remotion editing/rendering, and video-talkcraft motion recipes.
---

# skillto-ai-studio-talking-head-edit

指定工作台时先用 `studio_workspace_list` 核对机器名、端口及实例。依[多机操作指引](../skillto-ai-studio/references/workspace-targets.md)，每次 STASS MCP 增删改查及回读均带同一 `studio_target`。目标不明确或不可用时停止，不切回本机。

## STASS 序列号

从用户输入中识别完整的 STASP（页面、Topic、表格，后接 6 位）、STASR（行、卡片，后接 8 位）、STAPP / STAPR（skillto.ai 同类对象，位数分别为 6 / 8）。编号后缀由大写英文字母和数字组成。先去重，再发现当前实例的只读 STASS MCP 工具 stass_resolve，按 serials 数组查询，使用相应条目的 JSON 和定位链接继续任务。新增工作台页面、Topic、表格、行或卡片时，复用业务入口的服务端自动发号，用 MCP 回读编号。新增界面接入公共编号和复制组件。工具缺失或上游不可用时，说明缺失的能力并保留现有授权和操作边界。

Use this workflow when the user supplies an already rough-cut A-roll and a matching timecoded SRT, with optional B-roll or other visual assets. Keep the rough cut and SRT as the timing source of truth. The output is a finished video plus an editable Remotion project.

## Tool roles

- Read `hyperframes` and its relevant creative guidance for visual planning. Use HyperFrames to develop the visual concept, shot list, and final storyboard. In this workflow, Remotion owns the editable timeline and final render.
- Read `remotion-best-practices` and the relevant Remotion skills for captions, composition, preview, and render. Use Remotion Agent Skills for SRT-aligned subtitles, basic packaging, timeline, editable workbench, and export.
- Read `video-talkcraft` when a shot needs a complex motion effect. Find a matching recipe and inspect its actual source and dependencies before adapting it into the Remotion project. Record the recipe used. Do not substitute an approximate effect merely because its name sounds similar.

The supplied A-roll and SRT replace video-talkcraft's script-to-voiceover, voice trimming, and ASR stages. Do not re-trim the user's pauses, regenerate timing, or alter the rough cut unless the user asks. If the SRT and video disagree, identify the affected intervals and resolve them before building timed overlays.

## Production gates

1. Inspect the A-roll, SRT, and supplied assets. Verify duration, frame rate, aspect ratio, SRT coverage, and which B-roll is relevant. Preserve the source files.
2. Build a storyboard on the SRT timeline before implementation. For each shot, give the SRT start/end, spoken idea, main picture, exact asset path or A-roll fallback, captions/text, motion recipe or basic treatment, and sound treatment. Use HyperFrames for visual planning and the final shot design.
3. Present the storyboard for the user's confirmation. Do not proceed to full production until the storyboard is confirmed.
4. Build representative keyframes and a short preview in Remotion. Show the actual proposed type, layout, caption treatment, and complex motion before asking the user to confirm the look. Do not proceed to full production until the keyframes/style are confirmed.
5. Implement the confirmed storyboard in Remotion. Align captions and motion strictly to the SRT timebase. Use video-talkcraft's real recipe source for selected complex effects. When a B-roll asset does not match the spoken point or timing, keep A-roll visible and record the omission; never force the asset into the cut.
6. Render and inspect the finished video. Check caption timing, legibility, safe areas, asset correspondence, audio continuity, and representative transitions. Deliver the final MP4, editable Remotion project/workbench, final SRT, and a shot-to-asset map; summarize any remaining QA issues.

## Default sound rule

Do not add background music by default. Retain the A-roll's speech and intentional room tone. Add BGM only when the user explicitly requests it. Use sound effects only when they serve a confirmed shot and do not mask speech.

## Source projects

- HyperFrames: https://github.com/heygen-com/hyperframes
- Remotion: https://github.com/remotion-dev/remotion
- video-talkcraft: https://github.com/Vincentwei1021/video-talkcraft
