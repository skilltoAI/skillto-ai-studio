# MCP与API规范

适用触发：MCP、API、客户端、权限。路径提示：`apps/stass/**/mcp*; scripts/*client*`。多个命中必须累加读取。

状态：STASS 迁移目标约束，不代表对应功能已经实现或验收。

- 所有子技能工作台 CRUD、素材和任务操作均经 MCP；禁止直接 REST、SQL、JSON 修改或导入服务端存储实现。客户端不接受数据根目录作为连接方式。

- 保留表格工具语义，补齐各模块语义工具、能力发现、权限、修订冲突和错误反馈。HTTP 使用标准 Streamable HTTP，提供纯客户端 stdio 桥接。不得通过万能 SQL、路径读写或任意命令工具绕过业务权限。

- 网页 API 和 MCP 共用业务逻辑。凭据不进入 URL、日志或仓库；校验 Origin/Host。生产执行与 CRUD 授权独立；失败不得回退本地文件。

## 同机多宿主

今日以 `today_action`、`team_action` 提供事项、日程、日报、周报、团队和设置操作。报告日历用 `report_calendar`，全文用 `get_report`，按成员、类型和期间提交完整事项行用 `save_report`。网页通过 `/STASS/api/v1/today/action` 和 `/STASS/api/v1/today/team` 调用共享业务层，冲突用 HTTP 409 和当前修订表达。MCP 返回 `revision_conflict` 及当前版本。写入支持无副作用的 `dryRun`。详见[今日模块规范](今日模块规范.md)。

- Codex、Claude、OpenClaw 各自获得独立可撤销的客户端令牌，连接同一实例；注册表仅存令牌摘要，令牌文件留在本机用户配置目录，不进入包或 Git。
- 宿主令牌仅可访问 MCP，禁止用它绕过 MCP 调用业务 REST。撤销实时生效，不要求服务重启。
- stdio 桥接器只加载连接配置，经健康身份核验后调用 HTTP MCP；不导入业务存储、不访问数据目录、不启动另一套服务，也不在连接失败时退回本地读取。
- 当前桥接器透传已实现的工具发现和调用；不能声称已实现未注册的资源或宿主原生配置。协议客户端测试与真实宿主会话验收分开记录。

- AI资产 MCP 入口为 `ai_assets_action`，对象参数 `arguments`。统一提供 `list_topics`、`get_topic`、`list_items`、`get_item` 和支持 `dryRun` 的个人 Topic 与条目 CRUD。官方与服务端来源只读。网页 Topic 请求与 MCP 共享同一分发和权限检查。原目录、MP4 上传、封面和飞书导入继续使用既有 MCP 动作。媒体使用独立 `/STASS/api/v1/ai-assets/media/{id}` 流式路由。详见 [AI资产模块规范](AI资产模块规范.md)。

工作台模块共用 `studio_media_action` 上传原件，现有模块工具负责保存资源引用。远程 IDE 经已配对 TLS 中继发送分块；网页使用同一素材服务，模块写入继续校验权限与修订。见[数据与资源规范](数据与资源规范.md)。

## SkillTo.ai 官网 CLI

发现独立资产能力后，指定商品的卡片验权、下载和导入准备都传同一 slug、asset_uuid。核对响应 product_slug、asset_uuid、asset_type 和 locked，文件凭证缺少卡片信息时沿用已核验的卡片。搜索保留 has_more，官方红白模专题的 paid/free 仅为价格类型。隔离测试服务返回官网绝对地址时，只允许将已校验的交付路径和查询参数用于配置的本机回环测试源，禁止向生产发送测试凭据。

普通商品首版以实际发现为准。仅开放按商品查卡片和下载时，先按 slug 读取 marketplace_get_access 与 ai_assets_list_product_items，再按同一 slug 和卡片 asset_uuid 取 ai_assets_download。不得虚构专题、跨商品查询或导入工具。客户端可在验权后用已发现的下载能力和已配对的 STASS 导入。Skill ZIP 和商品卡片文件仅向官网同源且匹配用途、商品和卡片的下载端点发送当前 Creator Bearer，禁止跟随重定向。测试只允许配置的同源回环下载。文件元数据使用 filename、sha256、size_bytes，禁止在网页、日志或子进程参数传递 Key。

采集的 `routes list` 用 `auto_available` 判断自动选路候选，`items` 仅表示允许手选的公开线路，旧版不返回可用性时保持未知。失败 JSON 保留 `error.code/message/retryable/suggestion` 和可得的请求、追踪、任务、批次及结算字段。已提交的批次按幂等键逐项回读，禁止整批重投。断点中已有待查批次时只读恢复该页。失败和未知分页标记 `complete=false`，没有任何成功页时唯一条数为 null。遇到旧官网仅返回失败状态，不推断线路或上游原因。

账号作品混合批次仅允许原报价仍有效、原回执明确 `not_submitted` 且无任务的项显式续提。单页 `collect posts --batch UUID --submit-unstarted` 传原项参数及稳定逐项幂等键；其他项的已提交状态不阻挡该项，已有任务或非明确未提交时保持只读回读。原批次过期时先核验原回执，再仅对确认未提交的项重新报价。

所有官网接入通过 skillto-ai-studio-cli 发现 Creator MCP 能力。生产凭据为 SKILLTO_CREATOR_API_KEY，测试使用 SKILLTO_WSL2_TEST_BASE_URL 与 SKILLTO_WSL2_TEST_CREATOR_API_KEY。Windows 可通过终端隐藏输入配置并只读验证。官网 Key 和 STASS 授权各自管理。

采集目录由官网按当前凭据返回。CLI 的 `collect capabilities --filter TEXT` 在本机筛选返回的操作，`collect invoke` 使用目录里的 `platform`、`surface`、`operation` 和参数合同，经既有报价与回执流程执行。平台和操作上线后可直接发现，无需修改 CLI 快捷命令。供应商 API 清单属于官网运营上架输入。

用户调用官网技能遇到缺少凭据时，Windows 和 macOS 支持非交互发起设备绑定并尝试打开浏览器。宿主在会话呈现绑定 URL、验证码与继续步骤，授权后由 auth resume 接续。一次性轮询密钥仅保存于本机系统凭据库，绑定 URL 不包含密钥。账号注册和手动 API Key 管理均复用官网入口。

云端决定价格、预扣、实扣和退款。生成、采集和收费节点调用前展示 point 的 estimated、reserved、available_before、available_after_reserve 及有效期。调用后展示 actual_consumed、charged、refunded、additional_charged、available_after、结算状态。参考金额仅读取 reference_amount 的 currency、reserved、charged。Codex 和 Claude Code 在会话中逐项展示云端报价后直接提交原请求、批次 UUID 和幂等键，查询并展示最终回执。禁止弹出预算页面或要求额外确认。待结算保持未知，先查原任务与批次，禁止本地计算或修改积分。视频复刻云端生成仅经官网 CLI。

CLI、tools:list、tools:call 和 stdio 取本机普通工具范围与官网发现的交集。商品仅开放 marketplace_ 下的 search_products、get_product、get_access、list_purchases、get_skill_guide、download_skill。资产仅开放 ai_assets_ 下的 list_topics、search、get、list_product_items、get_access、download、prepare_import。保留个人库、画布、生成、采集及账务读取。高权限凭据不增加商品运营权限。交付先查当前权益，拒绝撤销、对象不符、需要扣分或来源不符的下载。安装仅处理通过校验的 ZIP，同名不覆盖，不执行包内代码。

设备绑定沿用原流程。主动使用遇到 PURCHASE_REQUIRED 时只允许与商品对应的 https://www.skillto.ai/s/ 下单段 slug。INSUFFICIENT_POINTS 只引导至 https://www.skillto.ai/pricing#recharge 。同一操作同一目标只尝试打开一次，保留文字提示。检索和测试不弹页面，不自动下单、付款或写余额。完成后查实际权益、原任务和新报价。

独立生成按输出类型进入视频、音频、图片或文本子技能。每类由 `generation_list_models` 发现当前模型并从 FMS 读取能力、输入和选项。请求中的 `frontend_model_id` 使用目录的 `frontend_model_schema_uuid`，四类复用官网 CLI 报价、批次、幂等键和回读契约。文本生成按对话能力筛选，公开采集按采集目录选择操作。

公开采集以当前 Creator 凭据的 collection_list_capabilities 为准。沿用 collection_quote、collection_execute、collection_get_result 和 billing_get_batch_receipt。按 next_params 原样续页，pagination_status 为 end 时结束，未知状态报告部分覆盖。官网 CLI 可在本机按时间与条数汇总，断点保留每页独立的批次与幂等键。未结算预留和实扣共同占用授权上限。

当官网目录开放 `douyin.media` 时，Creator MCP 以 `records[0].media` 返回短期有效的 MP4 候选。CLI 的 `collect media --video-file` 按序尝试候选，校验 HTTPS CDN、重定向、媒体类型、文件头和大小后写到本地新文件。用 `collect result --video-file` 回读原任务可重试下载。下载过程独立于 STASS 的已托管素材。

官网 CLI 的 `collect alternatives [--filter 平台或完整操作名] [--json]` 与本地 stdio 的 `collection_list_alternatives`（all、collection）共用技能内版本化匿名目录。按 `collection_list_capabilities` 核权，以 `capability_list_routes` 当前返回的公开 route_uuid 取交集，保留评审顺序。未交付、未评审、未授权、下架、离线或可用性未知均不可切换。auto_available 与手选列表独立，旧接口缺省为 null。分页、最新和数量缺省为未知。
客户端 Agent 负责选择，CLI 不自动换线。固定线路保持固定。跨分页与恢复每个逻辑任务最多 3 条。明确无可用线路且尚未提交可直接选下一条；已提交先按键回读原任务和回执，终态失败、结算完成、允许切换且累计预算足够才换。换线按新键从首页重新报价并去重。保留逐项状态、匿名尝试和回执，失败实扣计入预算，未知保留预留额。分页可显式使用 `--switch-route UUID`，单项继续使用 `--route`，批量逐项传 `route_uuid`。不向客户返回上游身份、内部工具、路径或凭据。

## 选题雷达

「做自媒体账号」增加 [选题雷达](选题雷达模块规范.md)。在支持 `radar_action` 的同一工作台实例打开 `/STASS/radar/`，核对账号表和今日新选题。Windows 上采集端另需 Node.js 22+、已授权的官网 CLI 和已配对的 MCP 客户端。定时分析和手动拓展消费者由获授权的内部客户端提供，安装工作台不会自动开通付费服务。

抖音关键词搜索在 douyin.search 的 params.search_mode 中指定 video_v2 或 experience。周榜用 V2，月榜用经验搜索。用 capabilities.ranking 核对模式及候选范围。--ranking weekly 和 monthly 在客户端按实际发布时间保留近 7 天和 30 天，按 ID 去重和点赞数降序输出。报价及执行使用同一模式，续页继承原模式的 next_params。

## 分镜&素材表

`rewrite_action` 管理稿件的分镜版本，`table_*` 操作所引用的通用表格。浏览器与 MCP 共用版本和表格写入逻辑。版本写入校验 `expectedRevision`，表格媒体更新支持 `expectedMedia` 原值校验。字段定义、版本参数与读写示例见`skillto-ai-studio-ip-storyboard/references/material-storyboard.md`。

## 启动器工作台切换

本机管理员 pair-code 的 share 操作接受局域网 origin、date（YYYY-MM-DD）、可选 id 和 renew。新码独立派生 MCP 凭据，服务端仅存摘要，每次校验有效状态、期限和来源。本机回环可核验同实例的局域网授权。旧网页码无 MCP 权限。

## SNV 多机工作台

受管 direct 桥接提供 studio_workspace_list 和顶层 studio_target。单次选择按机器名、端口和可选实例匹配唯一项，不写默认选择。远端调用先核验实例及入口，失败不改投。relay 沿用原有绑定。业务工具不接收控制令牌或转发选择参数。

## Windows 客资巡查

客资巡查独立 stdio 服务通过已配对客户端校验目标及对象，默认只读。追加仅接收渠道、身份、消息编号、时间、诉求、原话，禁止通用写入免审。回读验证，冲突及异常停止处理，不换实例。部署和测试记录见源码仓库 docs/STASS-PATROL.md。
