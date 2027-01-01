---
name: skillto-ai-studio-cli
description: 使用 SkillTo.ai 官网 CLI 和 Creator MCP 查商品和已购资产、安装 Skill、导入红白模与 StComp、绑定账号、发现模型及采集线路、报价、生成图片视频音频文本、操作画布与工作流、采集公开内容、跟踪任务和读取积分回执。
---

# SkillTo.ai 官网 CLI

指定工作台时先用 `studio_workspace_list` 核对机器名、端口及实例。依[多机操作指引](../skillto-ai-studio/references/workspace-targets.md)，每次 STASS MCP 增删改查及回读均带同一 `studio_target`。目标不明确或不可用时停止，不切回本机。

Studio 子技能的官网入口。用 Node.js 22 或以上运行本技能的 `scripts/skilltoai.mjs`，下文以 `skilltoai` 代称。Windows 也可从此目录运行 `scripts/skilltoai.cmd`。各宿主以已安装技能目录定位脚本。读取 [CLI 指南](references/cli.md)。独立生成使用 [生成命令、参数与模型入口](references/generation.md)，原始接口见 [Creator MCP 契约](references/api-contract.md)。

## 普通用户入口

按工具发现结果选择查询方式。未开放跨商品搜索时，先选商品，再按 slug 列卡片。首版下载、导入要同时传 `--slug` 与 `--asset-uuid`。仅通过 CLI 内置下载器向核验过的官网交付地址附加同账号凭据。

先按[商品与资产操作](references/cli.md#普通用户商品与资产)查询商品、已购记录、教程及资产。按当前权益交付，禁止代购、自动执行包内代码或代为管理官网商品。购买和充值由用户在官网完成。CLI 尝试打开网页后，会话中仍提供返回的有效链接。退款、撤销或下架时停止新交付。付款后重新核验，不能依据浏览器跳转推定成功。

## 抖音关键词周榜与月榜

**周榜用 V2，月榜用经验搜索。** 先用 `collect capabilities --filter douyin.search` 核对 capabilities.search_mode。周榜用 `collect search --ranking weekly`，按最多点赞、最近一周查视频 V2，复筛近 7 天。月榜用 `collect search --ranking monthly`，经验搜索按最多点赞、最近半年取候选，按作品真实发布时间复筛近 30 天。两者都要传入关键词参数文件。见 [榜单和独立搜索](references/cli.md#抖音榜单和独立搜索)。

对比同一条件下的结果用 `--search-mode video_v2` 和 `--search-mode experience` 分别报价，不自动切换。每种模式独立保存批次、幂等键、游标和断点。按作品 ID 去重，再按用户要求核对标题、简介、收藏门槛和原片排除项。样例推荐不保证所有关键词效果相同。

## 采集失败与恢复

抖音作品混合批次可显式续提仍在原报价有效期内、回执明确 `not_submitted` 且没有任务的单项。用 `collect posts --args-file FILE --batch UUID --submit-unstarted`，文件传原平台、操作、参数及逐项幂等键。已有任务和未知状态继续按原批次回读。过期报价仅给已核验未提交的项重新询价。

按[采集备选与恢复](references/cli.md#采集备选与恢复)执行。由客户端 AI Agent 用 `collect alternatives --filter douyin.posts --json` 或本地只读 MCP `collection_list_alternatives` 查询[版本化匿名目录](references/collection-alternatives.json)与官网实时权限的交集。固定线路不切换。每个逻辑任务跨分页和恢复最多 3 条（首选加 2 条）。CLI 不自动轮换。失败先回读原批次和任务，保留逐项状态、诊断与结算，禁止将退款或未知分页解释成零作品或已覆盖。

## 第一次在本机使用

1. 用户要求使用官网 CLI 时，先运行 `auth status`。若返回 `auth_required`，或官网返回凭据失效，立即引导绑定。Windows 和 macOS 运行 `auth login --no-wait --json`，让 CLI 尝试打开默认浏览器，并取得本次绑定链接和验证码。用已配置的有效 Key 时直接运行 `doctor`。
2. 在同一条会话消息中给出 CLI 返回的可点击绑定链接及验证码。即使浏览器已尝试打开，也保留链接。可直接告诉用户：“请打开下方链接登录或注册 SkillTo.ai，核对验证码，再点确认绑定。完成后告诉我，我会继续。” 用本次 URL 创建名为“登录或注册并绑定 SkillTo.ai”的链接。发不出本次链接时给[官网绑定入口](https://www.skillto.ai/studio/connect)及[创建 Creator API Key](https://www.skillto.ai/account/creator/api-keys)备用入口。其他系统或用户选择手动配置时，从官网 API Key 页面创建 Key，在本机配置 `SKILLTO_CREATOR_API_KEY`。Windows 终端也可运行 `auth setup` 隐藏输入。
3. 用户在网页确认后运行 `auth resume`，再用 `doctor` 和 `tools:list` 验证。若仍在等待，继续使用同一绑定链接。链接过期或授权取消时重新发起。不要让用户把 Key 发到聊天里。

若有已获授权的备用来源，可以交付其部分结果，同时把官网绑定动作和链接留在同一条回复。账号绑定只授权已开放的官网能力，按 `collect capabilities` 核对采集范围。
- 先读 `tools:list` 的实际 schema。图片、视频、音频与文本选实际可用的 FMS。素材、画布和工作流使用已发现的 Creator MCP 工具；工作台业务操作仍走 STASS MCP。
- 收费操作先读取云端报价并在聊天中展示。批量列出每项和云端合计，在 Codex 或 Claude Code 会话展示后，用原请求、batch_uuid 及稳定幂等键直接执行，不要求确认或弹网页。价格上涨或路线变动时重新报价并提示。回执缺失时先查询，重放沿用原幂等键。
- 生成、采集、收费节点按[会话内费用提示](references/cli.md#会话内费用提示)展示云端预计、预扣、可用余额、实耗、实扣、退补及参考金额。缺字段显示未知或待结算，不能折算、修改余额或重复提交。积分不足给出[充值入口](https://www.skillto.ai/pricing#recharge)并在到账后查原回执及报价。
- 用 `collect capabilities` 发现当前凭据可用的平台和操作，按目录返回的字段调用 `collect invoke` 或现有快捷命令。仅采集可使用的公开内容。上游通道由官网选择，用户可在云端提供匿名路线时锁定线路。

- 多平台采集先读 [采集技能](../skillto-ai-studio-social-collection/SKILL.md)。关键词、账号作品与评论支持 --limit、--since、--until、--max-pages、--max-points、--output 和 --resume。逐页展示报价，读取原批次回执。覆盖不完整时保留断点和原因。
- 下载公开抖音作品先发现 `douyin.media`，按 [MP4 下载流程](references/cli.md#下载抖音公开作品) 报价并执行。CDN 下载失败时先以原任务回读重试。
