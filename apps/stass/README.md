# STASS 程序迁移工作区

## Windows x64 完整版与最小版

完整版随包提供 Beam、StComp Node 依赖、Playwright、FFmpeg、yt-dlp 和离线 WebView2。最小版保留工作台、MCP、全部 Skills 和 HEIC 封面解码所需的 FFmpeg 与 Pillow，省去 Beam、StComp Node 依赖、Playwright、yt-dlp 和离线 WebView2，使用微软签名的 WebView2 Evergreen 在线引导程序。只有 WebView2 未安装时才需要联网安装运行时。

最小版构建沿用下文的 Go 启动器、嵌入式 Python 和锁定 wheels。构建离线目录时选择以下参数，再使用同一清单摘要生成安装器。最小版 EXE 超过 120 MB 时构建失败。

```powershell
python apps/stass/build_offline.py --edition minimal --version 0.4.66 --output runtime/windows-minimal `
  --python-zip <官方Python压缩包> --wheels <wheel目录> `
  --launcher 'runtime/Skillto.ai Studio.exe' --webview2 <微软WebView2在线引导程序>
```

在最小版触发缺少的能力时，可按提示在 Codex、Claude Code 或 WorkBody 打开项目目录，用固定发行标签的官方源码构建完整版，也可使用同标签已发布且通过摘要校验的完整版。等后台任务结束并停止工作台后安装。WorkBody 提供提示词交接。

两种安装器都从各自的离线目录和清单摘要生成。

维护端按下文从固定提交构建离线目录，再用同一份清单摘要生成安装 EXE：

```powershell
python apps/stass/build_setup.py --package <离线包目录> --manifest-sha256 <清单摘要> --output <输出目录>/Setup.exe
```

安装 EXE 默认安装 Codex Skills，并尝试打开桌面窗口。带 `--result-file <路径>` 获取机器可读回执，包含版本、提交、清单摘要、启动入口、配置绑定命令、服务 URL 和各步骤状态。显式授权本机 Codex MCP 配置时可加 `--register-mcp`。已有实例升级应先确认后台任务完成并从原工作台停止服务。发行说明公开安装器 SHA-256、签名状态及实机验收范围。

当前状态：开发中，不能替换生产入口。程序源码已集中到 modules，保留原实现作为迁移测试基线；旧技能副本尚未移除。

已实现：标准 Streamable HTTP MCP、12项语义工具、共享业务API、身份/令牌/Host/Origin检查、独立MCP客户端、短ID存储、不可变视图、SQLite一致性快照与文件校验。

尚未完成：网页与短路由的完整集成、浏览器本机工具接入新MCP、素材分块MCP、资源引用转换、启动器切换、技能客户端替换、生产切换与完整新入口端到端验收。不得把旧模块测试通过描述为新工作台已交付。

## 局域网打开整个工作台

Windows 个人工作站默认以局域网模式启动，每次启动时优先选择已连接的物理 Wi-Fi 或以太网。打开引导程序，点击「局域网模式」并复制工作台地址。在同一网络的浏览器打开该地址，输入引导程序「网页配对码」签发的局域网配对码，即可进入同一实例的表格、稿件等页面。签发时填写名称并选择小时、天或月，最长 12 个月（360 天）。同一码可在有效期内供多个浏览器使用，重启后继续有效。直接打开稿件链接也会在配对后回到该稿件。

服务为选定地址、程序和端口配置 Windows 专用网络的本地子网入站规则。若系统权限不足，引导程序在网络设置中提示。要更改模式，先在主窗口关闭服务，点击当前网络模式，选择「仅限本机」或指定网卡，保存后启动服务。选择会保留到下次手动更改。

## 开发运行

Windows 已安装实例的兼容源码修复可用 `apps/stass/local_update.py --root <安装根> --repo <源码工作树> --version <当前版本> --commit <已验证提交>` 原位部署。用当前安装包的 `python.exe -B` 执行该命令。目标工作树须包含当前安装提交，且更新应继续使用现有运行依赖与数据 schema。更新中断时用同一脚本加 `--root <安装根> --recover` 恢复。

开发「今日」前，在 `apps/stass/modules/today` 执行 `npm ci --ignore-scripts` 和 `npm run build`。依赖版本由 npm 锁文件固定。Windows 离线包的构建器在临时目录执行这两步，将浏览器资源和生成的第三方许可清单放入安装包。开发和发行构建机需要 Node.js，安装后的工作台可离线使用。

Windows 环境依赖锁在 requirements-windows.lock.txt。服务需要 STASS_DATA_ROOT 指向隔离数据目录，STASS_TOKEN_FILE 指向受保护令牌文件（至少32字符），STASS_ALLOWED_HOSTS 明确列出允许访问的主机与端口。不得将生产数据用于开发测试。

从本目录可运行 `python -m uvicorn service:app --host 127.0.0.1 --port 8080 --no-access-log`。避免记录封面 CDN 的签名查询参数。正式安装使用共享管理器同步配置监听地址与允许的主机。

从当前源码构建的 Windows 完整版和最小版均随附封面解码所需的 FFmpeg 和 Pillow。抖音表格封面可直接在浏览器显示。

客户端 `python client.py pair --url <STASS-URL> --token-file <受保护文件> --profile <本机配对配置>`；`list` 和 `call --tool <名称> --arguments <JSON文件>` 使用已配对实例，身份变化拒绝发送凭据。

## 验证

`python run_regression.py <仓库外或忽略目录的日志目录>` 使用隔离数据根目录运行各模块。报表数据库、原采集快照和猫抓上游需显式配置，缺失时跳过必须单独列出。

`python -m unittest discover -s . -p test_migration_routing.py -v` 验证快照、WAL、短ID和URL；`python -m unittest discover -s . -p test_service.py -v` 验证MCP与API共享数据和访问边界。

`migration.py --source <旧数据根> --destination <空目标>` 仅生成演练副本；其 manifest 明确列出尚未迁移的浏览器档案、外部资源及数据库。它不是正式切换命令。

## 共享实例开发验证

新增用户级共享状态、Windows命名互斥锁、服务监督器和按宿主独立凭据。
`runtime_control.register_development` 仅用于显式隔离开发目录，不是正式安装命令。
服务的启动/复用/停止通过共享根配置管理，三个stdio桥接客户端访问同一HTTP MCP。
根目录可运行 `npx --yes --package=. stass status` 或 `doctor`；已经注册开发程序时支持 `start`、`stop`。
尚未提供 install/update/rollback/uninstall，未实现命令明确失败；不能把npx帮助或诊断通过当作一行完整安装通过。

新增测试：`test_runtime_state.py`、`test_runtime_control.py`、`test_multi_client.py`，分别验证跨进程状态、真实服务生命周期及三个独立凭据的stdio/HTTP读写与撤销。

## 外部 HTTPS 网页访问

STASS 支持通过同机反向代理提供私有 HTTPS 网页。代理保留 `Host`，并重新设置 `X-Forwarded-Host`、`X-Forwarded-Proto: https` 和单个来访 IP 的 `X-Forwarded-For`，目标为 `http://127.0.0.1:8080`。Tailscale Serve 可用于这个入口。

打开引导程序的「域名管理」，新增或编辑完整 HTTPS 地址和可选短名称，或删除条目。点击「应用更改」后立即生效。条目的「打开」和「复制」都使用带 `/STASS/` 的完整 HTTPS 地址。短名称只用于引导程序内识别地址。首次访问仍使用网页配对码。原有单一 HTTPS 地址会保留，Tailscale 地址自动以域名首段作为短名称。

## 网页接入进度

`/STASS/` 已连接原生页面和共享模块适配；首次访问进入 `/STASS/pair`。启动器通过本机管理员接口 `/STASS/api/v1/pair-code` 签发和管理配对码，浏览器经同源 POST 提交配对码后建立网页会话。旧接口调用和外部 HTTPS 地址使用一次性配对码。真实Chromium测试覆盖导航、品牌资产与表格基本读写，短链和模块全功能仍需验收。

## 构建离线 Windows x64 候选包

在 Windows x64 构建机准备 Go 1.25+、Python 3.13 x64、Node.js 22+、Bun 1.4.2、Rust stable MSVC 及 Visual Studio C++ Build Tools。启动器用 Wails v2.17.0 和原生 HTML/CSS/JS。Beam 使用上游锁文件及固定 0.6.2 提交，通过 Electron 原生打包。

准备官方 Python 3.13.17 amd64 嵌入式 ZIP、锁定 requirements 的 Windows wheels，以及微软签名的 [WebView2 Evergreen Standalone x64 安装程序](https://developer.microsoft.com/microsoft-edge/webview2/#download-section)。选择 Standalone Installer，在线 Bootstrapper 无法用于离线安装。

```powershell
.\apps\stass\build_launcher.ps1
python apps/stass/build_beam.py --output runtime/beam-0.6.2
npm ci --ignore-scripts --prefix apps/stass/modules/stcomp
python apps/stass/build_offline.py --output runtime/stass-candidate --edition full --version 0.4.66 `
  --python-zip <官方Python压缩包> --wheels <wheel目录> `
  --launcher 'runtime/Skillto.ai Studio.exe' --beam-build runtime/beam-0.6.2 `
  --webview2 <WebView2独立安装程序> `
  --stcomp-node-modules apps/stass/modules/stcomp/node_modules
```

若已下载源码，可将 [固定提交 ZIP](https://codeload.github.com/BeamRecorder/Beam/zip/808c3b2c091a3270f1417974ea16b5f16ad00159) 通过 `--archive` 传给 Beam 构建脚本。使用可信的微软及 GitHub 官方构建输入。Beam 构建从上游保留录屏、编辑和导出，应用工作台品牌补丁并关闭独立自动更新。候选包包含 Beam 完整运行目录、许可证、对应源码和 WebView2 离线安装程序，全部计入发行清单摘要。交付时保留对应源码和第三方声明。候选包及摘要不提交 Git。

安装后，启动器相册右上角的「3D 录屏」打开独立 Beam 窗口。工作台服务停止时仍可使用该入口。录像及工程默认位于当前用户「视频」目录下的 `Skillto.ai Studio Beam`，导出位置可在 Beam 中选择。原有 Beam 安装和工程保留在其既有目录。用户只需 WebView2 Runtime 和包内运行环境。未下载的字幕模型等资源需要联网获取。真实录屏、全套设备和干净机器验收必须单独记录。

管理员测试先设置 `STASS_TEST_OFFLINE_PACKAGE` 指向解压目录，再运行 `python -m unittest discover -s apps/stass -p test_offline_package.py -v`。该测试会建立隔离目录，从包内运行时启动真实程序，重复安装并检查数据，最后调用已安装 EXE 停止实例。当前包不覆盖生产数据迁移、宿主自动注册及升级回退。

## AI资产与飞书视频

顶部 AI资产 包含 Motion 模版、AI红白模库和暂空的剪映AI模版库。红白模卡片同时显示提示词与可播放视频，支持复制提示词、下载视频及搜索。旧 Motion 链接和数据保持兼容。

飞书视频需要公开分享权限、可访问飞书的网络和服务端 Playwright 的 Chromium（`python -m playwright install chromium`）或已安装 Chrome；离线包含 Playwright Python 依赖，不捆绑浏览器。服务使用全新匿名访客上下文取得临时访问授权，只在内存保存请求头；视频分段在线转发，不落本地缓存。用户主动下载才写入浏览器下载位置。公开权限变化时显示失败并保留来源链接。

通过已连接 STASS 的 MCP 发现 `ai_assets_action`，先 dryRun 再录入元数据；详见 [AI资产 Skill](../../skills/skillto-ai-studio-assets/SKILL.md)。

StComp 在离线发行构建时接入同一锁文件准备的 Node 依赖。先在 `apps/stass/modules/stcomp` 执行 `npm ci --ignore-scripts`，再向离线构建器传 `--stcomp-node-modules <该目录的 node_modules>`。用户机器需要 Node.js 22+、FFmpeg/ffprobe 和 Chrome/Chromium。

## 桌面客户端与 Codex

使用包含此改动的配套客户端和程序，先安装 Codex CLI 与所需技能。在 Windows 左下角工作台菜单或 macOS 的 Studio 菜单选择本机或局域网。点击「检查 Codex MCP」，缺少注册时点击「连接 Codex MCP」。出现已验证后新开 Codex 会话，用选定工作台已有的 STASR 编号核对标题与链接。切回本机后再次核对，断开远端时不得读到本机记录。旧版 0.4.66 没有这套检查入口，单独安装技能不会更新客户端。详见[桌面连接排查](../../skills/skillto-ai-studio/references/desktop-mcp.md)。
