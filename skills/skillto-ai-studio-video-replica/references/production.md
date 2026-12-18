# 本地制作工程

需要 Node.js 22、FFmpeg 和 FFprobe。用以下命令初始化工程，PROJECT 代表本技能 scripts/project.mjs 的绝对路径。

```sh
node PROJECT init my-edit reference.mp4
node PROJECT analyze reference.mp4
node PROJECT plan my-edit
node PROJECT render my-edit final.mp4
node PROJECT snapshot final.mp4 review.png
```

project.json 保存项目 UUID、尺寸和帧率。script.json 和 storyboard.json 保存台词与分镜。timeline.json 的 clips 按成片顺序排列，每段包含 uuid、source（工程内相对路径）、start（源秒数）和 duration。captions 包含成片里的 start、end 和 text。init 后先更新 clips 引用实际生成或保留的镜头。render 支持统一画幅、带声及静音片段混接，字幕同时嵌入 MP4 并另存 SRT。preview 可以导出独立文件供本机审片。调整字幕与轨道后使用不同文件名再次导出。

已有工程保留原文件，在新目录按其时间窗、基础图文字幕和媒体轨重建。自定义组件需逐项比对；交接时附原片时间码、镜头差异、源媒体和生成回执。

## 镜头证据与审片

运行 node PROJECT analyze INPUT PROJECT_DIR 生成 analysis.json 和按源哈希管理的关键帧，记录镜头起止时间与时长。场景切分依据画面变化，语义、台词、角色需单独核对。timeline.json 中 clips 支持 speed 0.5 到 2、volume 0 到 4，audio 轨包含项目相对 source、起点 at 秒和 volume。init、preview、render、export 和 variants 统一按短边 720 像素等比输出，长边取最近偶数。旧工程仅在渲染时换算，不改原文件。自定义合成遵守同一限制，严禁输出 1080P，review PROJECT_DIR 生成本地 review.html，可按时间码添加意见、跳转、导出 feedback.json。审片意见不会上传。

## 分镜与多版本

用 node PROJECT storyboard DIR [TRANSCRIPT.json] 将素材切分与可选的官网转录结果对齐，输入 segments 项含 start、end、text，选填 speaker、words。跨镜头台词关联两个镜头。分别输出 storyboard.draft.json 和 timeline.draft.json，核对后再采用，不覆盖原工程。

用 node PROJECT variants DIR 读取 variants.json。每个版本按原镜头 UUID 覆盖不同素材、时长、音量或速度，可单独替换 captions 和 audio。版本文件为数组，例如 [{"name":"A","clips":{"原镜头UUID":{"source":"assets/new.mp4","start":0,"duration":2}}},{"name":"B","captions":[]} ]。导出目录 exports 包含每个 MP4、字幕及使用的时间线。此步骤只做本地渲染，不请求云端模型。
