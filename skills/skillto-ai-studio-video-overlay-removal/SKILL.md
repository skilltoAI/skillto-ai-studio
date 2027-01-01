---
name: skillto-ai-studio-video-overlay-removal
description: Remove burned-in subtitles, titles, animated text, watermarks and logos from authorized local videos using MiniMax-Remover. Use for 视频去字幕、去标题、擦花字、去水印、去 Logo and video mask preview or inpainting.
---

# 视频叠字擦除

指定工作台时先用 `studio_workspace_list` 核对机器名、端口及实例。依[多机操作指引](../skillto-ai-studio/references/workspace-targets.md)，每次 STASS MCP 增删改查及回读均带同一 `studio_target`。目标不明确或不可用时停止，不切回本机。

使用本机 MiniMax-Remover 修复被叠字或图形遮挡的区域。只处理用户有权编辑的素材。官方权重采用 CC BY-NC 4.0，公开版本用于非商业任务，商业用途需先取得适用授权。模型在本地运行。工作台素材仅经已配对的 STASS MCP 读取授权副本或上传结果，按用户要求关联业务记录。

按本技能目录解析 `scripts/runtime.py` 和 `scripts/remove.py`。从[运行说明](references/runtime.md)取得安装及命令示例。遇到环境或权重错误时报告具体缺项，并修复选定的 MiniMax-Remover 环境。

1. 检查视频开头、镜头切换、动效极值和结束位置，定位要去掉的叠加层及出现帧。视频内真实招牌、服装文字和同屏需要保留的字幕由用户目标决定。
2. 固定角标、Logo 或标题用 `--rect`。时隐时现的花字用带起止帧的多个 `--rect`。位移、缩放、变色及描边复杂时，以关键帧标注加跟踪、已有剪辑蒙版或人工修正生成对齐的 `--mask-video`。蒙版覆盖描边、阴影、发光和转场尾帧。静态不规则图形也可用 `--mask-image`。
3. 用 `preview` 检查实际送入的红色蒙版覆盖。用户已经给出清晰目标时先自行修正漏帧或误遮。只在遮挡目标有歧义时请用户定位。多个硬切和较长素材可先按镜头切开，避免同一个生成窗口跨越切点。
4. 用 `run` 输出新 MP4。显存不足可缩小 `--window` 或 `--max-edge`。抽查连续播放、人脸、直线、擦除边缘和跨窗口闪烁，并核对尺寸、帧率、帧数和音轨。被持续挡住的画面是模型估计；涉及可辨认身份、读数、纹理的遮挡，明确说明验收结果。
