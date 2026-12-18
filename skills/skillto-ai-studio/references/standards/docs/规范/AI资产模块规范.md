# AI资产模块规范

商品资产卡片可展示名称、封面、公开摘要及平台明确提供的公开规格。公开字段包括 public_summary 及 metadata 的 width、height、fps、duration_seconds、aspect_ratio、version、tags、themes、semantics、style、media_slots_summary、overlay 和 rating。禁止透传验收摘要、评分来源、内部文件标识和原始 metadata。锁定时隐藏完整提示词、私有说明、视频与模板包。实际使用时回查当前权益。普通 CLI 与 stdio 不开放录屏或创作者预览，录屏仅限官网授权的创建者及运营网页登录。不可见、未授权或请求失败不能当作清单为空。

商品清单、搜索、详情及权益查询统一过滤已购 StComp 字段。仅当平台明确解锁时，允许 keyframe_urls、metadata.media_slots 与 metadata.palette。关键帧最多 24 张，必须为同一官网商品、同一卡片从 frame-0 起连续编号的受控地址，不含查询参数。素材槽和色板各最多 32 项，仅保留契约内的类型化字段。锁定、拒绝或撤权时不返回私有明细。来源卡片和内部文件 UUID 不进入普通读取结果。网页播放 Cookie 仅限官网网页，普通客户端不签发、不转交。

未发现跨商品搜索时，先按商品名称查询并展示可选商品，再按该商品的 slug 列出指定库内卡片。locked 为 true 的卡片仅显示公开元数据。选用授权资产时要保留商品 slug 和卡片 asset_uuid，实际交付前复核权益。

红白模和 StComp 通过独立只读入口「官网商品与已购资产」查询当前权益，不改变原官方专题、服务端和本机库。仅本机浏览器可经工作台调用普通 CLI 搜索。锁定卡只显示公开封面、名称、类型、状态及核验过的商品链接，禁止缓存原件和私有提示词。浏览器不接触官网 Key。使用 asset_uuid 回查，权益失效停止交付。红白模先检查来源、大小和 SHA-256，再经已配对 ai_assets_action 预检、分块上传及回读摘要。画布仅引用契约支持的已授权 UUID 或上传资源。

适用：AI资产、AI红白模、剪映AI模版，`apps/stass/ai_asset*`、`assets/ai-assets.*`、`skills/skillto-ai-studio-assets/**`。

- 顶部原 Motion 模版入口显示为「AI资产」，下设「Motion 模版」「AI红白模库」「剪映AI模版库」。内部保留 `section=motions` 与全部 `motion_*` 参数；新增 `assetLibrary=motion|red-white|jianying|stcomp|character`，缺省为 Motion，旧链接、筛选、标签、评分、生产任务及数据保持兼容。
- 五个资产库共用左侧两级 Topic 树。个人 Topic 可为空，飞书来源仍按文档 ID 分组，多来源卡片在每个对应 Topic 中可见。右上角筛选图标提供来源、Topic 搜索和时间正倒序。无日期的专题保留来源顺序。URL 的 `assetTopic` 记录选择并兼容旧链接。窄屏将导航置于内容上方。
- 用户可在本机个人 Topic 中新增、重命名、删除和调整父级，用上移或下移改同级顺序。删除 Topic 前先移出子 Topic 和条目。个人条目可新增、编辑、移动、移出和评分。统一接口支持半星，网页星钮按整星评分。移出后保留媒体和审计历史。官方与来自模块目录的服务端 Topic 可以打开，在统一管理入口中只读。
- 红白模每卡同时展示提示词和可播放视频、提示词复制 icon、视频下载 icon，包含可读名称、来源与状态。长提示词可滚动/展开，复制保留全部原文。可见卡片按需加载视频首帧，切换时释放媒体和轮询。键盘、窄屏、前进后退和刷新均可用。
- `ai_assets_action` 接收 `arguments`。录入本机视频使用 `create_topic`、`begin_upload`、`upload_chunk`、`finish_upload`，支持取消未提交上传。创建 Topic 和开始上传可 dryRun；使用稳定条目键、顺序字节偏移和 SHA-256 支持幂等与重试。MP4 完整校验后才入库到当前实例管理的数据根。服务只接收客户端发送的字节，禁止代读客户端指定的任意服务端路径。
- 通过 `set_cover` 指定已入库本机 MP4 的 `itemId` 和帧时间 `timeMs`。服务生成 960×540 居中裁切的 JPEG，沿用同源媒体权限，通过 `?cover=1` 展示为视频封面。目录用 `hasCover` 标记已生成的封面。原 MP4、提示词和播放画幅保持原样，旧条目使用原预览。
- 飞书是可选 `ingest` 入口，仅该入口接受 `https://my.feishu.cn/wiki/<token>` 或 `/docx/<token>`。先 dryRun，按来源和 block ID 幂等录入，保存来源证据、提示词和视频引用，远程视频不落盘。相同库/标题/完整提示词/文件名/视频摘要才聚合卡片；无摘要时按视频引用判断。
- 来源匿名可读与视频匿名可播放须分别验证。运行时使用全新访客浏览器上下文取得飞书匿名授权，不使用用户档案或登录凭据。仅内存短期缓存匿名请求头，禁止记录 Cookie；公开权限变化时返回明确错误，不绕过登录。
- 专用 `/STASS/api/v1/ai-assets/media/{id}` 流式路由在现有工作台会话边界内服务本机视频或转发飞书视频，支持 Range、206 和 `download=1` 附件下载。飞书代理仅访问固定 HTTPS 视频域，禁止重定向，检查 MIME/大小，断开或异常时关闭上游。
- 预览、复制和资产录入不授权运行提示词、付费生成或发布。Motion 下载与执行仍遵守 Motion 子技能原边界；剪映库无来源时真实为空。收集到的提示词、源响应和媒体不得提交 Git。
- 验收包括本机空 Topic、分块续传和摘要失败、视频播放/拖动/下载、复制原文、飞书重复录入与多来源去重、导航回归和窄屏。飞书导入不产生本地媒体文件。保留原表格和 Motion 数据。

- 官方红白模目录从 skillto.ai 服务端读取，内嵌 www.skillto.ai/red-white/embed/topics/ 专用页面；本机来源分组与离线浏览继续保留。首发十一月 10 条免费，九月去重后 12 条、人民币 9 元。浏览器只将公开挑战 ID 带往顶层，飞书链接由线上页面在用户权益验证后交付。

- 官方专题默认选中云端指定免费项，接入经验证的官方目录和打开描述符。旧链接按已知映射解析，刷新及前进后退恢复当前选择。生产嵌入限已登记的 `http://127.0.0.1:8080`，其他工作台地址显示官方独立页入口。

StComp库为独立子库并使用独立数据。工作台显示测试专题、可播放预览和人工评分。合同、入库及工程操作见 [StComp 模块规范](StComp模块规范.md)。

在「AI资产 → 角色库」使用默认选中的「缺省」Topic。每个 Topic 是表格，系统序列号列后依次为角色名、角色特征名、角色的三视图、角色的表情图和角色的声音参考文件。角色特征名为不超过 8 个字、描述可见特征的名称短语。三视图使用含正、侧、背视角的原图。表情图可省略，声音参考使用源音频。源目录没有音频时保留角色并显示「待补声音参考」。

通过 ai_assets_action 的 import_character 导入，传 title、featureName、稳定的 itemKey 和 media 对象。topicId 可省略，自动使用「缺省」。media 使用 turnaround（必填）、expressions、voice，每个字段传 filename、base64，可附 sha256。图片支持 PNG、JPEG、WebP，音频支持 MP3、WAV，每个角色合计至多 16 MiB。按每目录一条预检（dryRun:true），核对素材与角色的对应，再提交并以 list_items / stass_resolve 回读。媒体写入当前本机实例，没有云端发布。

替换已有角色的声音时，先用 stass_resolve 核对条目和旧声音 SHA-256。经 studio_media_action 上传 WAV 或 MP3 后，用 ai_assets_action 的 update_character_voice 传 library=character、itemId、mediaId 和 expectedVoiceSha256（原来没有声音时传 null）。先用 dryRun=true 预检，再提交并回读同一编号。保留原图、旧媒体与历史。旧实例未提供该动作时，不删除或重建角色。
