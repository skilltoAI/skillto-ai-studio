
# StComp 模块规范

StComp 是口播中相对完整的语义场景组，常规时长 3–9 秒。组内可包含多层 composition。整片以实测口播时钟为基准，可跨模板重排、重复使用并在声明透明覆盖能力时分轨叠加。

## 发布包和公共引擎

官网商品导入以 asset_uuid 查询当前权益，核验授权 ZIP 大小、来源与 SHA-256。审阅包内容并获得执行授权后，指定该摘要再经已配对 stcomp_action 上传和本机验收。只读预检通过后提交本机任务，按原 jobId 回读。归档、不同摘要或验收失败均不得用于工程。显式要求建工程时用已验收 templateId 创建，以 projectId、revision 回读。本机验收不向官网发布商品。

- `stcomp.json` 和 `content.schema.json` 是包根必需文件。可执行入口为 `compositions/*.mjs`，实现 `mount({root,width,height,content,media,palette,fonts,assetUrl,stage})`，返回按组内局部秒数求值的 seek 函数。画面独立于上一次 seek。角色颜色为 `#RRGGBB`，字体族为受控字符串，未声明字段报错。标题等内容应使用 DOM 文本或正确转义。清单及时间线合同分别为程序内的 `stcomp.schema.json`、`timeline.schema.json`。
- 素材槽声明种类、数量、最小宽高、允许宽高比和复用方式。引擎校验输入文件类型、探测时长与尺寸并生成摘要。图库视频同时提供可复现的 12 fps 采样 URL 与原媒体引用。实例绑定报告记录所有独立素材及位置映射。可复用的资源、许可和选择性 demo 数据随包。
- 封装用密码学随机源生成独立 8 位字母数字目录和 ZIP。首位用小写字母。包内路径使用正斜线，不含主机路径、链接或可执行 CLI。完整性清单记录全部内容摘要。StComp 公共程序负责工程时钟、浏览器、动画求值、音效编排、FFmpeg 和导出。模板和输入在单次 HyperFrames 工程内渲染。
- 从 STASS 发行目录调用 `node <program>/modules/stcomp/cli.mjs`。运行环境需 Node.js 22+、FFmpeg/ffprobe、Chrome/Chromium。引擎依赖随带 StComp 的 Windows 发行包提供。开发目录使用 `npm ci --ignore-scripts`。离线构建使用同一锁文件下载并准备的依赖目录。
- `inspect` 核对文件和合同。`pack` 生成随机名目录和包。`validate --video` 渲染 PNG、完整 MP4 并出具摘要锁定的验收回执。`frame --at 30,90` 仅渲指定帧。`render` 输出 MP4。`timeline` 返回 HyperFrames 装配时间线。`derive --version ... --purpose ...` 复制已验收版本并记录父版本。默认的目录或 ZIP 渲染读取同名 .acceptance.json，时间线渲染从注册表读取验收回执。
- 调试、二调、微调可使用 `--review` 或派生目录明确预览作者稿。正常口播生成只接收已验收版本、合同参数、文件绑定和数据时间线。以独立版本绑定工程级副本，通过 MCP `project_accept_derivative` 提交工程 ID、包资源 ID 和调整原因。验收成功后在下一修订中绑定返回的版本。已发布版本和已有工程引用为不可变版本。

## 资产、工程和接口

- AI资产下的 `assetLibrary=stcomp` 显示 StComp库，默认专题 ID `test` 显示为「测试」。每版显示真实 demo、关键帧、主题、画幅、时间、源组、素材要求、缺省色板、包路径和人评。归档模板退出常规检索，保留旧工程复现。
- 模板库保留 Topic 侧栏，目录使用中性色、无边框卡片、16:9 关键帧封面、搜索、最低评分和结果数。小于 780px 时显示单列。页面、模板和详情抽屉沿用公共序列号与复制组件。
- 缩略图在鼠标悬停时才加载静音循环预览，移出、过滤或离开模块时释放媒体。点击或键盘激活缩略图打开右侧模态详情，窄屏占满宽度。详情展示原视频、规范参数、配色和关键帧，并保留创建工程、下载和来源。Esc 或点击遮罩关闭，回到触发控件。
- 「全部资产」中，StComp 模板卡片支持 0.5–5 星人工评分。点击或轻触星的左半边给半星，右半边给整星，再点当前分值可清除。方向键以半星调整，Home 或 Delete 清除，End 给满分。评分保存后按半星回显，服务端只读专题展示已存分值。S01 的初始人工评分为用户指定的 5 星。
- `stcomp_action` 是 STASS 的 MCP 入口。动作 `catalog/search/get/create_topic/update/archive` 管理条目和专题。通过 `begin_upload/upload_chunk/finish_upload` 按偏移和 SHA-256 分块传输。`publish` 先预检，再按真实渲染提交入库。`job` 回读进度和产物。模板仅从已审阅且有权执行的源码入库。
- 内嵌编辑器和 MCP 共用 `project_create/project_get/project_list/project_save/project_edit_template/project_plan/project_render`。保存检查 `expectedRevision`，各修订存独立时间线与受验收版本注册表。MP4 和 PNG 通过已有 STASS 会话访问。网页不加载包内脚本，预览使用引擎输出。
- 主画面实例用整数帧半开区间并保持顺序。透明实例可以独立叠加。渲染保证原声首尾和原速，项目产物记录媒体及版本摘要。只有口播文字时由内部渲染 skill 调用本机小与语音，按实际生成时长编排。四项枚举与三项上限冲突时，换模板或拆分。
- 数据保存在 STASS 数据根的 `stcomp/`。专项回归涵盖随机名、ZIP 安全性、验收、内容校验、未登记版本、并发修订、原声、实际输出、浏览器和原 AI资产导航。
