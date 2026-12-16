# CLI 使用与积分

使用 `node /path/to/skilltoai.mjs` 或 Windows 的同目录 `skilltoai.cmd` 运行。

```text
skilltoai auth login --no-wait --json
skilltoai auth resume
skilltoai auth status
skilltoai auth setup
skilltoai doctor
skilltoai tools:list --toolset drawing
skilltoai models list --args-json '{"type":"video"}'
skilltoai collect platforms
skilltoai collect capabilities --filter douyin.posts
skilltoai collect invoke --args-file collection.json --quote-only
skilltoai collect search --args-file search.json
skilltoai tools:call drawing_create_project --args-file drawing.json
skilltoai mcp stdio --toolset workflow
```

生产凭据为 SKILLTO_CREATOR_API_KEY，测试显式加 --env test 并使用 SKILLTO_WSL2_TEST_CREATOR_API_KEY 和 SKILLTO_WSL2_TEST_BASE_URL。现有凭据命令和生成专用脚本入口兼容。Windows 隐藏输入通过只读工具发现验证。为缩小可访问范围，stdio 选择实际需要的工具集，收费调用走 CLI。

## 工作台绑定

Windows 和 macOS 首次运行 `auth login --no-wait --json`。CLI 尝试打开默认浏览器，返回本次 `connect_url`、`verification_code` 和失效时间。把链接与验证码都显示在创作会话里，浏览器无法打开时可点链接继续。可用 `--no-open` 只获取链接。用户在官网登录或注册，核对验证码并确认绑定后，运行 `auth resume` 接续兑换，运行 `doctor` 验证调用权限。交互终端中直接运行 `auth login` 也可等待授权。

设备轮询凭据和完成绑定的 API Key 分开保存在本机系统凭据库。CLI 仅向官网传送本机 STASS 公开健康信息中的实例 UUID。独立安装 Skills 时可授权。已有环境变量优先。已有环境变量失效时先修正或移除它。手动创建访问[官网 API Key 管理](https://www.skillto.ai/account/creator/api-keys)，通过 Windows 终端 `auth setup` 或本机 `SKILLTO_CREATOR_API_KEY` 配置，切勿在聊天里粘贴。 `auth logout` 清理本机设备凭据与待绑定会话，云端撤销在 API Key 管理页完成。

## 四类生成

[生成命令、参数与模型入口](generation.md) 覆盖视频、音频、图片及文本的请求 JSON 和模型选项。

## 普通用户商品与资产

商品列表、跨商品搜索、单卡和权益查询共用卡片字段。已购 StComp 可读取 `keyframe_urls` 以及 `metadata.media_slots`、`metadata.palette`。仅接受同一官网商品和卡片按序返回的关键帧地址，最多 24 张。未提供时保留缺省，不拼接地址。锁定时仅显示公开规格及素材槽摘要。视频播放会话由官网网页签发，CLI 不申请播放 Cookie，不向网页传递 Key。

商品卡片使用 `title`、`cover_url`、`public_summary` 和 `metadata` 中公开的尺寸、帧率、时长、比例、模板版本、标签、风格、主题、语义、媒体槽摘要、叠加能力和评分。缺少规格时可用 `assets items --slug SLUG` 核对。锁定时不能提取完整提示词、私有说明、视频或模板包。即使使用创建者 Key，也不能从普通 CLI 或 stdio 发起录屏或创作者预览。录屏限创建者或运营人员在获授权的官网网页登录后使用。

通过 `tools:list` 或 `mcp stdio` 核对当前账号的 schema。商品工具集为 marketplace，资产为 ai_assets。个人库与画布沿用原入口。普通端不提供官网商品管理、审批、发布、代付或积分修改。

```text
skilltoai marketplace search --query 配音
skilltoai marketplace get --slug SLUG
skilltoai marketplace purchases
skilltoai marketplace access --slug SLUG
skilltoai skill guide --slug SLUG
skilltoai skill install --slug SLUG --host codex
skilltoai assets topics --library red-white
skilltoai assets list --library stcomp --query 片头
skilltoai assets items --slug SLUG
skilltoai assets list --slug SLUG --library red-white
skilltoai assets get --slug SLUG --asset-uuid UUID
skilltoai assets access --slug SLUG --asset-uuid UUID
skilltoai assets download --slug SLUG --asset-uuid UUID --save NEW_FILE
skilltoai assets import --slug SLUG --library red-white --asset-uuid UUID --studio-client CLIENT_PY --profile PROFILE
skilltoai stcomp import --slug SLUG --asset-uuid UUID --studio-client CLIENT_PY --profile PROFILE --reviewed-sha256 DIGEST --create-project
```

按实际发现选入口。已开放 ai_assets_search 时直接按库、名称查卡片，保留 product_slug 和 asset_uuid。has_more=true 表示结果不全，需缩小条件。使用指定商品时，独立的 ai_assets_get_access、ai_assets_download 和 ai_assets_prepare_import 始终携带相同的 slug 和 asset_uuid，不能用其他商品的权益。ai_assets_list_topics 的官方红白模描述沿用既有专题入口，paid 只表示专题收费。官方 StComp 以实际交付为准。

旧服务仅提供 marketplace 的六项工具、ai_assets_list_product_items 和 ai_assets_download 时，`assets list --query TEXT` 先列匹配商品，返回 kind=products。选定 slug 后再查卡片，列表接口只传 slug，CLI 本地按库或卡片筛选。未发现独立授权及 prepare_import 时，导入通过同商品权益、卡片和授权下载完成。下载文件须通过 CLI 的 `--save`、安装或导入流程，避免将需鉴权的地址直接交给浏览器或复制 Key。

检索只显示公开信息及当前获准的内容。需要使用时回读权益。PURCHASE_REQUIRED 仅接受匹配的官网 HTTPS 商品地址，每次操作同一商品最多尝试打开一次。展示可点击链接，不创建订单。INSUFFICIENT_POINTS 展示官网给出的所需、可用与缺口，提供[充值入口](https://www.skillto.ai/pricing#recharge)。无浏览器用文字链接，测试环境及 `--no-open` 不打开。到账后回查当前权益或原任务。

下载不带 `--save` 只取授权交付信息，不能把签名地址转发给第三方。保存仅写新文件。安装按官网文件大小、SHA-256、来源、ZIP 路径、技能名与说明检查。Python 3.11+，按当前宿主传 `--host codex|claude`。默认使用用户的 .agents/skills 或 Claude 配置目录下的 skills，可显式传 `--skills-dir`。同名保留原安装，核对返回的 README、依赖清单及目录回读。不要自动安装依赖或执行包中代码。宿主重载后再核验技能发现状态。

CLIENT_PY 指已信任的当前工作台客户端 client.py，PROFILE 指已配对的直连或中继配置。可用 `--topic ID` 指定个人红白模专题或 StComp 验收专题。StComp 首先下载、审阅并核准运行，再传审过的摘要。未要求建工程时省略 `--create-project`。返回 pending 时通过原 jobId 继续查询。导入后用个人库 ID 回读，画布按 schema 引用获准的资源。

## 会话内费用提示

生成、采集和画布收费节点均逐项读官网字段。调用前显示 point.estimated、reserved、available_before、available_after_reserve 及有效期。调用后显示 actual_consumed、charged、refunded、additional_charged、available_after 和结算状态。参考金额只显示官网 reference_amount 的 currency、reserved 和 charged，缺失写未知，零值按零展示。待结算、欠扣和未提交逐项保留，余额与账务只读。

在 Codex、Claude Code 内按以下顺序完成任务。报价与执行之间不弹网页、不要求用户额外确认。

1. 按 tools:list 的 schema 写请求，外层提供稳定的 idempotency_key。先运行 generate image|video|audio|text --args-file JOB.json --quote-only，或 billing batch-quote --args-file BATCH.json。批量文件包含 items，每项含 tool、request、idempotency_key。采集使用 collect detail 等命令加 --quote-only。
2. 在会话内逐项展示云端预估及合计，随后用同一参数和返回的 --batch UUID 发起执行。终端直接运行生成命令会先打印报价再执行。MCP stdio 首次调用只返回预估，宿主展示后传入 batch_uuid 自动继续。报价失效重新展示，禁止以本地金额替代。
3. 异步生成用 task watch TASK_ID 等待，最长 24 小时，中断后可用 task resume TASK_ID。用 billing receipt --args-json '{"batch_uuid":"..."}' 核对逐项实扣和总额并在同一会话告知用户。待结算和未知金额不得解释为免费。丢失响应时查询原批次，不创建新幂等键。
4. 先使用 `collect capabilities` 读取当前凭据已开放的操作。可用 `--filter` 按平台、分区和操作组成的名称筛选。用 `collect invoke` 时，在文件中传入目录返回的 `platform`、`operation` 和有值时的 `surface`，按该条目的 `fields` 和 `required` 填写 `params`，再附上稳定的 `idempotency_key`。既有 `collect posts` 等快捷命令也可继续使用。采集的每一页都必须报价。接口未开放、积分不足等情况明确说明，可提供[积分明细](https://www.skillto.ai/point-details)与[订阅](https://www.skillto.ai/pricing)链接。

## 下载抖音公开作品

先运行 `collect capabilities --filter douyin.media`。仅在当前凭据的目录返回该操作时调用。用公开作品页上的数字 ID 准备 `media.json`，并使用稳定幂等键：

```json
{"platform":"douyin","params":{"aweme_id":"1234567890123456789"},"idempotency_key":"douyin-media-1234567890123456789-1"}
```

```text
skilltoai collect media --args-file media.json --quote-only
skilltoai collect media --args-file media.json --batch UUID --video-file clip.mp4
skilltoai collect result --args-file task.json --video-file clip.mp4
```

第二条执行已展示的报价并将完整 MP4 写入当前电脑。输出目录须已存在，目标文件须为新文件。命令成功后返回绝对路径、字节数及采集任务。第三条以 `{"task_id":"原采集任务ID"}` 取回原结果后重试 CDN 下载，无需重复采集或扣同一笔积分。MCP 客户端用 `platform=douyin, operation=media` 调用既有采集工具，以 `records[0].media` 取回文件候选。候选地址短期有效。作品禁止下载、已删除或没有受支持的 CDN 地址时，返回 `media_status=unavailable`。地址失效且原任务无法重用时，重新报价后才发起新的采集。

下载时只向通过校验的抖音 CDN 发送固定的抖音首页 Referer。Creator Key 继续只用于官网 MCP 请求。

## 按抖音账号列作品

先运行 `collect capabilities --filter douyin.posts`，确认当前凭据有此操作。用目录要求的抖音账号 `sec_user_id`，准备 `posts.json`。

```json
{
  "platform": "douyin",
  "params": { "sec_user_id": "MS4w_example", "count": 10, "max_cursor": "0" },
  "idempotency_key": "account-check-page-1"
}
```

运行 `collect posts --args-file posts.json --quote-only`，在会话展示云端报价，再用同一文件和 `--batch UUID` 提交。每页的 `count` 为 1–20，`cursor` 原样作为下一页的字符串 `max_cursor`，每页使用新报价和独立的稳定幂等键。按 `aweme_id` 去重，按 `create_time` 降序取所需数量。置顶作品可能早于本页普通作品，处理最近 X 条时应继续翻到覆盖 X 条普通作品或自然结束。只有成功响应中的 `cursor: null` 表示没有下一页。失败或游标重复时报告已完成的覆盖范围。缺失的收藏数保留为 `null`。

## 切换模型和线路

采集线路返回的 `items` 只列手选项。`auto_available=false` 时停止自动提交，仍可核对开放的备选。`true` 只表示当前有候选，缺失时保持未知。

用 models list 发现已授权模型，生成时用 --model 指定前端模型 UUID。执行 routes list --args-json '{"frontend_model_id":"模型 UUID","capability":"video.generate"}' 查询匿名线路。采集用 routes list --args-json '{"collection_operation":"douyin.detail"}'。未指定线路默认由官网自动调度。指定 --route UUID 时，报价和执行都要携带相同参数。批量采集逐项传 route_uuid，MCP 生成使用 request.metadata.studio_route_uuid。切换后重新获取并展示报价。手选列表为空时省略线路参数，自动调度是否可用需另行核对。

## 采集备选与恢复

1. 先核对 `collect capabilities`。在已授权的操作上运行 `collect alternatives [--filter douyin.posts|douyin] [--json]`。本地 `mcp stdio --toolset collection` 与 `all` 提供相同只读工具 `collection_list_alternatives`，参数为可选的 `filter`。CLI 的 `--json` 读取 `structuredContent`。目录查询不报价、不执行。输出含 `version`、按操作分组的 `items`、每组的 `status`、`auto_available` 和有序 `items`。仅 `live` 且 `selectable=true` 的已评审公开 UUID 是备选，`unauthorized`、`unknown`、已下架及未评审均停用。分页、是否支持最新、单页上限缺省为 null，要求最新或分页时须先核实相应能力。空手选列表不代表自动不可用。
2. 默认由官网自动选首条。客户端 AI Agent 对每个逻辑任务（操作、账号或查询、目标窗口）记录首选、每次选择及回执，跨分页、批次、中断和恢复累计最多 3 条，不重复已试线路。用户固定 `--route` 或 `route_uuid` 时保持原线路。预检明确当前线路不可用且尚未提交时，可按目录顺序选下一条。权限、参数、账号、访问限制、限流或预算问题不得换线规避。
3. 已提交、响应丢失或待结算先按下节只读核实原任务和原回执。只有终态失败、允许切换的临时错误、结算完成且授权预算足够时才换。旧任务没有明确原因就保留缺口。累计预算包括成功与失败实扣，未决项保留预留额，退款不能再抵减实扣。逐项保留成功、失败、未提交和待结算，禁止整批重投。
4. Agent 为新线路生成新幂等键，从首页重新报价并展示，原请求的筛选条件、时间范围和搜索模式保持不变。单项报价和执行均传同一 `--route UUID`，批量与 MCP 逐项传 `route_uuid`。只续用该线路的下一页参数。跨尝试按平台和作品 ID 去重，已有结果继续保留；只用本线路核实覆盖，缺口如实报告，保留库存和排名。面向客户只展示公开标识及匿名信息。
5. 已授权分页任务可由 Agent 指定一次 `collect posts --resume run.json --switch-route UUID`。需有原 `--max-points` 和剩余页数。首次预检已确认自动不可用时可在初始 `--output run.json` 同时传此选项。一次指令只选择一条，CLI 复核实时名单，记录 `attempts`、原失败回执和每页 `billing`，不自行轮换。普通 `--resume` 保持原选择。不要另建断点重置次数或预算。无断点的单项、混合批次和 MCP 由 Agent 对每项维护同一规则。

[目录](collection-alternatives.json)由 Studio 随技能分发。官网分批交付且响应、费用、覆盖和匿名性验收通过后，将公开 UUID 字符串按评审顺序填入对应 `collection_operation` 的 `routes`，递增 `version`。未交付时留空，模拟 UUID 仅用于隔离测试。

## 采集失败与回读

用 `billing receipt --args-file batch.json` 查询含原 `batch_uuid` 的批次，用 `collect result --args-file task.json` 查询含原 `task_id` 的任务。已提交的混合批次按幂等键只读恢复，保留成功、失败、待结算及未提交项。不要重新提交全批。断点的待查页也只回读原批次。

执行和回读不完整时退出码为 2，`complete=false`。查看 `error.code/message/retryable/suggestion` 和可用的请求、追踪、任务及批次标识。`route_unavailable` 表示当前无可用线路，`upstream_rejected` 表示已选路后上游拒绝，`collection_failed` 表示原因未知。重试提示不授权重复扣费。没有成功页时 `coverage.unique=null`。未结算金额未知，退款或空游标不能证明覆盖完整。

## 多页采集与续采

```sh
skilltoai collect capabilities --filter douyin
skilltoai collect posts --args-file account.json --limit 20 --max-pages 4 --max-points 40 --output run.json
skilltoai collect posts --resume run.json --max-pages 6 --max-points 60
```

account.json 示例为 {"platform":"douyin","params":{"sec_user_id":"公开账号标识","count":20}}。search、posts、comments 支持 --since / --until（含边界的 Unix 秒或 ISO 日期）。用 --limit 取按发布时间排序的前 N 条。多页执行仅用于已授权预算的任务，每页在标准错误输出展示报价。需在会话中逐页单独报价时，使用单页 --quote-only，随后用原幂等键和 --batch 执行。

--output 新建断点，记录原请求、去重前后所需数据和回执，请保存在私有工作目录。--resume 使用原环境、原条件与同一文件，页数、积分均为从第一批起算的累计上限。未结算时按预留量占用。标准输出的 records 为筛选后结果，complete=false 或退出码 2 表示部分覆盖。报价过期或执行不明时先核对原批次，禁止直接新建重复收费任务。

每页回执保留 task_id、batch_uuid、estimated、reserved、charged、refunded 以及原幂等键。coverage 给出唯一条数、最早和最晚 Unix 秒以及缺失时间条数，pages[].new_records 是本页新增量。恢复时先回读未结算批次，报价或执行中断可从原文件继续检查。每个断点文件同一时间只运行一个进程。

| 入口 | 参数示例 |
| --- | --- |
| douyin.profile | profile_url 或 sec_uid、sec_user_id、uid 四选一 |
| douyin.search | keyword，可选 publish_time 为字符串 0、1、7、180，例如 7 表示一周 |
| xhs.detail | note_id，视频笔记另传 note_type=video |
| wechat.channel.search | platform 为 wechat，surface 为 channel。keyword 全站查找，增加 username 限定账号 |
| wechat.article.detail | url 使用 mp.weixin.qq.com 的 HTTPS 地址 |
| tiktok.posts | secUid，翻页保留返回的 cursor |
| twitter.posts | screen_name 或字符串 rest_id |
| youtube.posts | channel_id，续页使用 continuation_token |
| bilibili.detail | bv_id |
| reddit.comments | post_id 保留 t3_ 前缀 |

具体开放项以当前凭据目录为准。缺失精确播放量和发布时间时不要用相对描述推算精确数值。

## 抖音榜单和独立搜索

**周榜用 V2，月榜用经验搜索。** 两种模式共用官网 douyin.search，通过 params.search_mode 明确指定，线路目录显示 auto 也能选择。先查当前凭据目录，缺少目标模式时标明缺口。保留原调用方式，未传选项时按官网原逻辑调度。

| 目标 | CLI 参数 | 模式 | 上游候选条件 | CLI 本地复筛 |
| --- | --- | --- | --- | --- |
| 周榜 | --ranking weekly | video_v2 | sort_type="1"，publish_time="7" | 最近 7 天 |
| 月榜 | --ranking monthly | experience | sort_type="1"，publish_time="180" | 最近 30 天 |

search.json 示例

```json
{"platform":"douyin","params":{"keyword":"SeedAudio 1.5"},"idempotency_key":"seed-week-page1-unique"}
```

```sh
skilltoai collect capabilities --filter douyin.search
skilltoai collect search --ranking weekly --args-file search.json --quote-only
skilltoai collect search --ranking weekly --args-file search.json --batch <周榜批次UUID>
skilltoai collect search --ranking monthly --args-file monthly.json --quote-only
skilltoai collect search --ranking monthly --args-file monthly.json --batch <月榜批次UUID>
```

monthly.json 复用示例关键词并更换幂等键。每页独立报价并展示，执行时保留与报价一致的参数和选项。单页结果的 candidate_count 为复筛前条数。下一页将 next_params 合回原 params 并更换幂等键，保持关键词、模式及排序。显式模式不传 page 或 offset。不要看到某页筛完为空就跳过可用的下一页。

已获多页预算时可用 `skilltoai collect search --ranking monthly --args-file monthly.json --max-pages 3 --max-points 30 --output month.json`。用 `skilltoai collect search --resume month.json` 恢复原窗口。多页按第一次查询的时间固定区间，按作品 ID 去重和实际发布时间复筛，再按点赞数降序取前 N 条。达到页数和预算上限时只报告实际覆盖的候选。原始断点包含未筛选的记录，最终结果读取标准输出的 records。

单独指定搜索接口用 `--search-mode video_v2` 或 `--search-mode experience`，也可直接在文件的 params 内传 search_mode。这种用法由调用方提供 sort_type、publish_time 和时间复筛条件，便于用相同参数横向比较。经验搜索可能返回窗口外的作品。收藏数看 statistics.collect_count，缺失时标未知，不当作零。示例任务可在去重后筛视频、收藏至少 1000、标题或简介确认为教程或实操，并排除已知的原片 ID。上述业务条件由调用方按需筛选。
