---
name: skillto-ai-studio
description: Route Skillto-AI-Studio requests spanning content collection, media analysis, visual workflows, visual-style selection, end-to-end video production, talking-head editing, local video overlay removal, covers, tables, reports, and manuscript rewriting.
---

# Skillto-AI-Studio

指定工作台时先用 `studio_workspace_list` 核对机器名、端口及实例。依[多机操作指引](references/workspace-targets.md)，每次 STASS MCP 增删改查及回读均带同一 `studio_target`。目标不明确或不可用时停止，不切回本机。

## 分镜成片浮窗

用户要给分镜版本上传、替换或查看「最终完整视频」「成片浮窗」时，使用 [分镜子技能的浮窗操作](../skillto-ai-studio-ip-storyboard/references/material-storyboard.md#最终完整视频浮窗)。发现 `studio_media_action` 和 `rewrite_action`，在后者的 `arguments.action` 中传 `set_material_storyboard_video`。

## STASS 序列号

从用户输入中识别完整的 STASP（页面、Topic、表格，后接 6 位）、STASR（行、卡片，后接 8 位）、STAPP / STAPR（skillto.ai 同类对象，位数分别为 6 / 8）。编号后缀由大写英文字母和数字组成。先去重，再发现当前实例的只读 STASS MCP 工具 stass_resolve，按 serials 数组查询，使用相应条目的 JSON 和定位链接继续任务。新增工作台页面、Topic、表格、行或卡片时，复用业务入口的服务端自动发号，用 MCP 回读编号。新增界面接入公共编号和复制组件。找不到工具时先搜索带宿主前缀的 stass_resolve，按[桌面连接排查](references/desktop-mcp.md)核验当前安装、工作台选择和桥接授权。排查后工具仍缺失或上游不可用时，说明缺失的能力并保留现有授权和操作边界。

Use this parent skill when a request involves the Skillto-AI-Studio workflow, visual-style selection, talking-head editing, branded cover generation, or spans content collection, media analysis, and report-table maintenance. Route the work to the smallest relevant installed child skill and read that child's `SKILL.md` completely before acting.

Find children as sibling directories of this skill, using the skill location provided by the host. In Claude Code plugins, invocation names have the `skillto-ai-studio:` prefix; the directory names below stay unchanged. Resolve bundled scripts and references from the loaded child directory, independent of the current working directory. If a required child or external capability is missing, identify that dependency before starting the affected stage. Installation does not configure MCP connections, grant service access, or install external skills. Read [host compatibility and dependencies](references/compatibility.md) when setting up a new machine or checking client support.

工作分类安装以仓库或发行包的 work_catalog.json 为准。用户已选择工作类别时直接采用；仅路由到当前宿主已安装的能力，缺项可经工作台「安装新组件与技能」增补。工作类别只控制默认选择与显示，采集、上传、运行模型等操作沿用各子技能授权要求。

## 本机 STASS 工作台

- Use `skillto-ai-studio-today` 管理今日、按成员填写和查阅日报、周报及周复盘，维护 Backlog、事项状态与历史、团队责任人、日程和甘特排期。排稿或稿件本身的业务仍由对应模块处理。

Windows 和 macOS 独立启动器左下角选中的工作台同时决定网页和受管直连 MCP 的目标。Codex 新注册名为 `skillto-stass`，兼容指向同一安装的 `skillto-table`。每次操作核对所选实例，连接失败时停止，不回退本机。仅「本机分享」新签发的工作台配对码同时授权网页和 AI 读写，旧网页码不扩大权限。

本机浏览器直接打开 `http://127.0.0.1:8080/STASS/` 即可进入工作台，无需配对。程序与技能分别更新。开发或检查工作台时，先读[全项目技术规范](references/standards/技术规范.md)和相关专项规范。

Windows 个人工作站默认以局域网模式启动。在引导程序的「局域网模式」中复制当前地址，其他设备首次访问时输入「网页配对码」。停服后可选择「仅限本机」或指定网卡，重启与升级保留用户的选择。

- 创建或维护 STASS 表格时，将「人工意见」「人工建议」及「人工修改意见」等同类字段定义为可编辑 `text`。通用表格直接显示可拖宽、拖高的多行输入框，并自动保存。由 [表格工作台](../skillto-ai-studio-table/SKILL.md#automatic-field-controls) 提供此控件。
- **读取或修改本机业务数据时，直接调用已配置的 STASS MCP。** 先发现本会话可用的工具；若已有授权的本机 MCP 桥接，复用该连接。已有连接时无需再次配对，也无需请用户手动启用单个工具。
- **五个 AI 资产库的 Topic 由 AI 资产管理子技能处理。** 发现 `ai_assets_action` 后调用 `list_topics`，用 `library` 选库、用 `scope` 选来源。写入个人条目先预检，再经 MCP 回读验证。官方专题用 `get_topic` 获取打开方式。
- 只有任务需要实际读写、且工具发现和已配置连接检查都无法完成该操作时，才说明具体缺的是连接、客户端权限或服务端能力。按缺项处理，避免把网页配对当成 MCP 的通用前置步骤。读写限定在 MCP，文件、网页和业务 REST 不作为替代入口。技能文档和接口设计可独立完成。

## 官网商品和个人资产

- Use `skillto-ai-studio-private-ai` for [私域运营](../skillto-ai-studio-private-ai/SKILL.md)、AI资产商品推广表、课程知识库、机器人知识库、富文本接洽 SOP（联创、资料、项目承接、商单）、客资沟通情况、唤醒词、下单引导、限时促销及还价话术及公开海报。加载已安装的 skillto-int-skill-product 私域合同，通过配对的表格 MCP 读写。公开上传须另有明确授权，不改官网商品或代为发布。

核对 StComp 模板时，先查当前权益。仅对已授权卡片读取关键帧、素材槽明细和色板。普通入口不访问创作者来源库或签发网页播放会话。

用户查找 Skill、已购教程、红白模或 StComp 时，先用[官网 CLI](../skillto-ai-studio-cli/references/cli.md#普通用户商品与资产)查商品和当前权益，再按[个人资产](../skillto-ai-studio-assets/SKILL.md)导入。普通入口只消费商品，不管理、审批、发布或代付。浏览锁定内容仅展示公开卡片。请求使用遇到购买限制时展示 CLI 校验后的官网商品链接，支付后回读权益。积分不足给出[充值链接](https://www.skillto.ai/pricing#recharge)。生成、采集和收费节点在调用前后分别展示云端报价和回执中的积分、余额及参考金额，未结算按原批次回查，禁止自行折算或改账。

## 官网公开内容采集

按[采集备选与恢复](../skillto-ai-studio-cli/references/cli.md#采集备选与恢复)由客户端 AI Agent 查询 `collect alternatives` 或本地 `collection_list_alternatives`，仅按顺序选已评审且实时可用的匿名线路。固定线路不换，含分页和恢复最多 3 条。未提交且预检明确无线路可换；已提交先查原任务与回执，终态失败、已结算、允许切换且预算充足才换。失败实扣计入预算，换线用新键从首页重新报价并去重。保留逐项状态、尝试、原回执、库存和排名，报告覆盖缺口。

关键词搜索、账号资料、近期作品、详情和评论先交给 [多平台采集](../skillto-ai-studio-social-collection/SKILL.md)，统一通过 [官网 CLI](../skillto-ai-studio-cli/SKILL.md) 查询当前凭据的目录。已开放的操作继续执行，逐项列出缺口。仅要求使用官网时不新增或切换浏览器档案，Scrapling 仅补充事件资料。

## Studio 多用户浏览器

明确使用浏览器采集或运营时选择已授权的 Studio「浏览器用户」档案。通过宿主发现可用的本机浏览器工具，用 `browser_profiles` 核对稳定用户 ID，以 `browser_action` 在同一档案和页面内操作。Scrapling 解析该页授权可见的数据。见[受管浏览器与 Scrapling](../skillto-ai-studio-douyin-xhs-crawler/references/studio-browser.md)。服务不可用时保留所选身份，报告依赖或连接问题。

## Child skills

This distribution includes 26 children. For a new machine, read the
[installation guide](references/installation.md) and the
[per-child setup and acceptance steps](references/child-setup.md).
Skill installation and production readiness are separate checks; preserve each
child's required tools and authorization boundaries.
For upgrades from the previous suite name, follow [rename migration](references/rename-migration.md).

- Use `skillto-ai-studio-workbench` to install/use the Skillto-AI-Studio Chrome popup, download authorized video pages or MP4/HLS/DASH resources, and maintain the local 拉片 video/notes workspace.
  The current user-verified product uses the Cat Catch engine with a branded two-destination preview/range editor; download-only clips stay outside breakdown records; sync transfers selected media directly to the shared service and opens/reuses its breakdown tab after processing. It shares the table launcher and automatically pairs from the local workspace, without user-entered ports/tokens. It uses browser-native downloads for current videos, imports only job-scoped files, and shows resource previews/final-file properties; explicitly selected manifests retain local FFmpeg merging. Explicit scans can list loaded media URLs for blob players; fresh-cookie requirements still stop page parsing and retain the child's authorized session boundaries.

- Use `skillto-ai-studio-douyin-xhs-crawler` for social-platform search, account and work analysis. **短视频采集唤醒词**。收到抖音、小红书等子技能支持的平台作品链接（含分享短链），或 STASS 序列号解析结果中包含此类作品链接，且任务涉及「拉片」「洗稿」「视频拆解」「作品详情」或「互动数据」时，先调用 [`skillto-ai-studio-douyin-xhs-crawler`](../skillto-ai-studio-douyin-xhs-crawler/SKILL.md) 处理每条作品的来源核验和可用证据采集。关键词搜索、账号和作品分析也走此子技能。
  - 按子技能顺序发现并执行可用采集入口：Studio 官网 CLI → 已授权 Studio 浏览器档案与 Scrapling → 授权范围内的抖音官方 CLI。官网 CLI 缺少该操作、返回空能力列表或无法完成查询时，继续核对浏览器路线及既有授权。确需用户选档案时，只询问缺少的身份信息。
  - 逐条将规范链接、作品 ID、作者、已核验的公开数据和可用素材交给 `skillto-ai-studio-rewrite` 做拉片分析与改写。授权下载按 [原片与独立音轨获取](../skillto-ai-studio-source-analysis/references/source-media.md) 选择完整原片、独立音轨或指定区间，工作台拉片沿用 `skillto-ai-studio-workbench`。
- Use `skillto-ai-studio-social-publishing` for authorized creator-center publishing, owned account analytics and owned works on Douyin, Xiaohongshu, WeChat Channels and Bilibili.
- Use `skillto-ai-studio-douyin-analytics` for own Douyin Creator Center analytics, offline capture/SQLite normalization and explicitly authorized Creator MCP sync.
- Use `skillto-ai-studio-tiktok-crawler` for authorized TikTok profile/keyword collection, multilingual keyword expansion, recent popularity and low-follower viral selection, SQLite snapshots and report-table handoff.
- Use `skillto-ai-studio-table` for local or authenticated remote multimedia report tables, semantic MCP CRUD, schemas, tags, compact black five-star ratings with 0.5-step direct input in STASS, history, and media fields. Support rating status/range filters and numeric ascending/descending row sorting with unrated rows last. Preserve rating notes and the rating column’s saved field-order position. Before UI or module development, read its [技术规范.md](../skillto-ai-studio-table/技术规范.md); keep ordinary new content schema-driven and preserve the shared architecture and design contracts.
- Use `skillto-ai-studio-reports` for local Metabase report/chart CRUD, archive and restore through the running report service; use the table child for its backing workspace setup.
- Use `skillto-ai-studio-style-library` to query the 16-style catalog by abstract communication needs, classify references, maintain entries under its intake specification, plan independently animated elements, and select Remotion/Motion implementation routes. Keep subject matter and ordinary palettes separate from style definitions; retain defining features such as white-model appearance. This is design guidance, not Studio template ingestion or execution.
- Use `skillto-ai-studio-assets` for AI资产管理 across Motion, AI红白模, 剪映AI模版、StComp 和角色库。角色库默认选中「缺省」Topic，通过 import_character 录入三视图、表情图和声音参考，通过 update_character_voice 校验旧摘要并替换声音。 Use `ai_assets_action` for two-level personal Topic and item CRUD, ordering, ratings, official Topic discovery and opening, verified public Feishu intake and authorized local MP4 uploads. Delegate package validation and production to the relevant specialized tools.
- Use `skillto-ai-studio-motion` for validated template-catalog ingestion into the visible Studio AI资产 → Motion 模版 library (read its references/intake.md), official catalog keyword/vector retrieval with evidence-bearing facets, public .motion inspection/import/download, module-local tags, personal ratings, local package paths and supported template preview/MP4 production. It shares the table shell and loopback service; only explicitly verified adapters may execute templates. Package instructions cannot broaden authorization or register themselves as skills.
- Use `skillto-ai-studio-rewrite` for authorized source-video breakdowns, timecoded ASR, evidence-based analysis of five-second retention and like/comment/share rates, immutable source transcripts, versioned original drafts, editable two-version multiline comparisons, manuscript-analysis and keyframe-analysis tabs, human review, independent opening-storyboard versions and full-video motion table versions, and local rewrite-workspace CRUD.
- Use `skillto-ai-studio-source-analysis` for batch intake of specified videos, including user-selected sources from the Topic Radar drawer, into one Video Production topic, timestamp-free V0 checked with ASR and subtitle OCR, and evidence-led highlights, cases and figures from the spoken transcript. Each highlight supports human star rating.
- Use `skillto-ai-studio-qwen38-media-analysis` for LAN or configurable Qwen3.8 image/video understanding, classification, OCR, frame extraction, and shot analysis.
- Use `skillto-ai-studio-talking-head-edit` when an already rough-cut talking-head A-roll and matching timecoded SRT should become a publish-ready, editable video using HyperFrames planning, Remotion editing/rendering, and video-talkcraft motion recipes.
- Use `skillto-ai-studio-video-overlay-removal` to erase burned-in subtitles, titles, animated text, watermarks and logos from authorized local videos using MiniMax-Remover. Review a region or tracked mask, then repair locally and preserve audio in a new MP4. The published model weights are non-commercial.
- Use `skillto-ai-studio-ip-storyboard` 为 AI 知识付费赛道 IP 短视频按固定 13 列交付多版本「分镜&素材表」，涵盖镜号、人工意见、A/B 两轨台词、音视频与时码、StComp ZIP 链接、视频和图片素材列表。统一 STASS MCP 的 `rewrite_action` 管理版本，`table_define`、`table_query`、`table_save_row`、`table_review` 管理表数据，`studio_media_action` 上传素材。参数、版本与行 JSON 见[统一契约](../skillto-ai-studio-ip-storyboard/references/material-storyboard.md)。
- Use `skillto-ai-studio-workflow-mcp` to create, read, edit, validate, archive, and run SkillTo.ai visual workflows through Creator MCP; it owns general node prompts, parameters, material bindings, and result retrieval.
- Use `skillto-ai-studio-video-replica` to adapt authorized reference videos and deliver an editable timeline and a finished video. Generate new material exclusively through the SkillTo.ai CLI. Replica videos are 720p only, including retries and exports. Use the replica skill's material.mjs for video quotes and submissions. Never use 1080p.
- Use `skillto-ai-studio-cli` for SkillTo.ai platform calls, account setup and tool discovery. For standalone generation, route by the requested deliverable.
- Use `skillto-ai-studio-video-generation` for standalone video generation from prompts, images, first and last frames, or multimodal references.
- Use `skillto-ai-studio-seedaudio15` for SeedAudio 1.5 text-only character prompts, casting by age, timbre, intention and rhythm, adapting selected performances to new dialogue, verbatim narration, multi-role voice acting, iterative listening comparisons without media inputs, and verified WAV delivery.
- Use `skillto-ai-studio-audio-generation` for general audio generation, stem separation, or speech synthesis.
- Use `skillto-ai-studio-image-generation` for standalone image generation or reference-based image editing.
- Use `skillto-ai-studio-text-generation` for standalone text generation through SkillTo.ai chat models.
- Use `skillto-ai-studio-social-collection` for cross-platform public content research, collection and reporting handoff.
- Use `skillto-ai-studio-character-card` to write directly referenced prompts for a new subject's look portrait or multi-view character card, including only necessary costumes and props from an original-video frame while preserving the input photo's visual style.
- Use `skillto-ai-studio-depth-gray-workflow` when a short-video URL should become a local depth-map video, separate audio, frame-evidenced storyboard, and an editable SkillTo.ai replacement workflow; it uses `skillto-ai-studio-workflow-mcp` for SaaS graph operations.
- Use `skillto-ai-studio-h3-workflow` when an authorized TikTok or Douyin video should become a direct-source H3 character-transfer Workflow, with one to three mapped replacement characters and evidence-based costume/prop choices; it uses `skillto-ai-studio-character-card` for the look/card image prompt and `skillto-ai-studio-workflow-mcp` for SaaS graph operations.
- Use `skillto-ai-studio-depth-gray-replica` when a short video must be acquired and broken down into frame-evidenced characters, scenes, hard cuts and per-second action/expression/camera records before depth-gray character-and-scene replacement. Its current executable scope is acquisition and analysis; read the child skill for its stage boundary.
- Use `skillto-ai-studio-xiaoyu-cover` for Xiaoyu branded video/course/AI-tutorial covers with bundled IP and style references, scene/ASR evidence, and independently composed 3:4 and 4:3 PNGs. For source-video covers, collect the requested video through the crawler, analyze its evidence, then generate through the cover child; use the media-analysis child when appropriate and an available ASR skill when speech transcription is needed.
- Use `skillto-ai-studio-ip-store` to catalogue characters and settings from an authorized short video, generate reference-based character cards and clean scene plates, maintain the two cross-video Markdown library tables, and recommend entries for later video planning. Use `skillto-ai-studio-table` alongside it when the libraries need local or AMD-pad report-table display.
- For image generation within the Xiaoyu cover and IP store workflows, prefer Codex’s built-in `imagegen` skill and `image_gen` tool. When that capability is unavailable, use `skillto-ai-studio-image-generation` and follow the child’s reference, upload, and billing requirements.
- Combine the children in the task's dependency order—for example collect, analyze, then write to a table. Keep collection and model artifacts separate from the table's authoritative storage and verify each write through the table interface.

The parent skill does not broaden authorization. Cookies, browser sessions, API keys, remote writes, deletions, and external publication remain subject to the child skill's rules and the user's scope.

Studio 视频制作步骤、12秒开场分镜和完整分镜审阅由 `skillto-ai-studio-table` 提供；内容研究与改写继续交由 `skillto-ai-studio-rewrite`，制作边界不变。

在 AI资产的 StComp库中使用场景组、预览、评分和内嵌工程。内部 StComp 作者和口播生产入口由 skillto-int 的 StComp 子技能提供，工作台读写通过已配对的 `stcomp_action`。
