---
name: skillto-ai-studio-source-analysis
description: 原文采集与分析。将用户指定的获授权短视频拉片，在 Skillto AI Studio 视频制作新建 Topic，逐片保存经 ASR 和字幕 OCR 核对的无时间码口播 V0，并从原话提炼可逐条人工打分的亮点及口述案例和数据。
---

# 原文采集与分析

指定工作台时先用 `studio_workspace_list` 核对机器名、端口及实例。依[多机操作指引](../skillto-ai-studio/references/workspace-targets.md)，每次 STASS MCP 增删改查及回读均带同一 `studio_target`。目标不明确或不可用时停止，不切回本机。

从 [skillto-ai-studio-rewrite](../skillto-ai-studio-rewrite/SKILL.md) 派生，沿用同一工作台的来源研究、只读 V0 和原文亮点。任务交付为原片、逐字稿及分析。二创、配音、分镜制作和发布由相应技能处理。

## 1. 核对来源并拉片

1. 接收用户指定的视频链接、作品 ID 或工作台行、表格或 Topic 编号。发现当前配对实例的 `stass_resolve`，核对编号返回的数据与定位，按平台和作品 ID 去重。一个独立作品对应一篇稿件。
2. 用户从「选题雷达」指定来源时，可在收藏榜单、原片发布分布或候选表点击选题。抽屉的「关联原片」和「拓展短视频」表提供作品标题、作者、发布时间、序列号与平台直链。经 MCP 用 `stass_resolve` 核对指定编号。只有选题定位时，从解析结果确认赛道与选题 ID，再发现 `radar_action`，用 `get` 传 `track`、`kind: topics`、`id`、`includeEvidence: true` 读取 `evidenceVideos`。拓展结果从同赛道的 `overview` 读取，通过选题的拓展表、搜索批次与视频行核对来源。用户明确选择的拓展视频才纳入任务。保留关联原片或拓展批次的出处，按平台和作品 ID 跨表去重。能打开作品直链仅表示有定位，仍需核对实际采集与下载授权。
3. 记录作品直链、作者、标题、发布时间、时长及带时区的采集时间。按 [原片与独立音轨获取](references/source-media.md) 复用或下载授权媒体。先用 `ffprobe` 核对画面、音轨和时长。抖音原片缺音轨时按作品 ID 补取完整独立源音轨给 ASR，视频轨仍可供字幕 OCR。仅有开头音频时记录实际覆盖，完整 V0 待补。逐条记录失败原因，继续处理其他获授权作品。
4. 使用 [数据与资源规范](../skillto-ai-studio/references/standards/docs/规范/数据与资源规范.md) 指定的统一素材 MCP 管理原片。已在工作台且可引用的原片优先复用。新增媒体经 `studio_media_action` 上传并关联稿件，记录可回看的链接。浏览器授权和下载权沿用实际选定的来源规则。

## 2. 用 ASR 与字幕 OCR 生成无时间码 V0

1. 对完整音轨执行 ASR，保留原始识别、段级或词级时间和低置信处作为分析证据。同时在整段视频抽取画面下方字幕区，按实际版式调整范围。字幕换行或滚动时合并连续重复结果，对关键数字、否定词、专有名词、多说话人和 0–5 秒开场加密核对。
2. 按画面时间对齐 OCR 与 ASR。以实际说出口的字句为准，字幕用于纠错及补证。区分口播字幕、标题、界面通话记录、弹幕和站内文字。无法判定的片段标记「〔听不清〕」，并在来源说明记录方法、覆盖和疑点。画面无字幕时记录 OCR 检查结果。音轨不可用时，只在实际字幕覆盖充分且可辨时保存 OCR 转录，说明覆盖范围。证据不足以支撑全文时，将该条列为待补，避免锁定残缺 V0。
3. V0 按口播原序保留自然段和标点。全文只写实际话语及必要的听辨标记。去除段级或词级时间码、时间区间、说话人标签和舞台描述。口播实际说出的日期、钟点、时长和数字照录。ASR/OCR 对齐时间另存为证据，引用写在原文亮点或来源说明里。

## 3. 逐条分析原文亮点

先核对数据，再从 V0 的实际口播梳理表达机制。按 [逐片分析格式](references/analysis.md) 逐条引用原话，单列口播提及的案例、操作与关键数据。亮点数量由独立证据决定，短稿保留最有价值的几条，每项均可少写或留空。OCR 用于辅助校对逐字稿。原视效分析另用对应入口。

## 4. 新建 Topic、入库及核验

1. 在当前已配对工作台发现 `rewrite_action`，用 `list` 核对「视频制作」中的知识库与项目。新批次按用户命名或主题新建一个 Topic，对应当前模块的项目对象，通过 `create_project` 传 `knowledgeBaseId` 和 `name`。用户未指定知识库时选用现有「内容研究」，缺失时通过 `create_kb` 创建。保存本次项目 ID。续跑核对项目 ID 及已有来源，复用本批次对象和已完成记录，避免重试生成重复稿件。首次操作遇同名项目时核对对象身份。
2. 对每条已得到完整逐字稿的作品，通过 `create` 传 `knowledgeBaseId`、`projectId` 和 `manuscript`。填入 `title`、`sourceUrl`、`sourceAuthor`、`sourcePublishedAt`、`videoDurationSeconds`、`sourceNotes` 和纯口播 `transcript`，状态使用 `research`。提交完整的 `sections`，包含 `claims`、`scenario`、`counterintuitive`、`value`、`traffic`、`audience`、`cases`、`similar` 八个键，每项为 `{"text":"","score":null,"scoreNote":""}` 或填入已有来源摘要的同结构对象。稿件顶层 `similar` 提交 `{"douyin":[],"xiaohongshu":[],"youtube":[],"x":[]}`。由服务生成只读 `v0`，保持它为选中版本并关联原片素材。创建后发现疑点应在分析注明，沿用工作台已有的 V0 只读保护。
3. 将逐片分析写入 `manuscriptAnalysis`。通过 `rewrite_action` 调用 `save_analysis`，传稿件 `id`、`analysisKey`、正文 `text`、刚读取的 `expectedRevision`。冲突时保留拟稿、回读差异并合并。业务写入经配对 MCP 完成。通过服务发号和 `stass_resolve` 回读已返回的编号，定位按实例实际返回结果。
4. 回读核对来源、素材、V0 正文无时间码、选中的版本、分析修订及原话引用。打开作品页面检查「文案版本」及「原文亮点」刷新可见，亮点逐条显示人工五星控件。评分由人工操作。若当前版本以「文案迭代」称呼同一区域，仍核对 `v0`。以实际实例基础地址生成 `?section=rewrites&manuscript=<稿件ID>&rewriteTab=script` 和 `rewriteTab=manuscriptAnalysis` 的定位链接。
5. 交付 Topic 名称和各稿件链接，逐条列出拉片、V0 和分析的完成情况、各片亮点数量及关键数据缺口。用户未提供视频清单时，先收集链接或可查询编号。
