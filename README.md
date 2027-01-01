<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="docs/readme/assets/studio-logo-dark.png">
    <img src="docs/readme/assets/studio-logo-light.png" alt="Skillto.ai | 个人工作台" width="650">
  </picture>
</p>

<h1 align="center">Skillto.ai Studio</h1>

<p align="center">The AI-native personal workspace built for agents</p>

<p align="center"><a href="#overview">Overview</a> · <a href="#architecture">Architecture</a> · <a href="#features">Features</a> · <a href="#screenshots">Screenshots</a> · <a href="#quick-start">Quick start</a> · <a href="skills/skillto-ai-studio/references/installation.md">Documentation</a><br>
  <a href="https://www.skillto.ai/">Skillto.ai</a> ·
  <a href="https://github.com/skilltoAI/skillto-ai-studio">GitHub</a> ·
  <a href="skills/skillto-ai-studio/SKILL.md"><kbd>23 Skills</kbd></a> ·
  <a href="apps/stass/README.md"><kbd>STASS MCP</kbd></a>
</p>

<p align="center"><a href="README.zh-CN.md"><kbd>简体中文</kbd></a> &nbsp; <kbd>English</kbd> &nbsp; <a href="README.ja.md"><kbd>日本語</kbd></a> &nbsp; <a href="README.de.md"><kbd>Deutsch</kbd></a></p>

## 安装 Skillto.ai Studio

- **Apple Silicon Mac 测试版** · macOS 14+，从 [v5.0.1 预发行](https://github.com/skilltoAI/skillto-ai-studio/releases/tag/v5.0.1) 下载 Studio-macOS-arm64.zip。核对发行说明中的 SHA-256 后解压 ZIP，把应用拖到「应用程序」。启动后菜单栏显示 Studio，默认浏览器打开本机工作台。退出菜单会停止服务。测试包仅本地签名，未完成 Apple 公证，系统可能阻止打开。

- **Windows x64 本机工作台** · 从 [v5.0.1 预发行](https://github.com/skilltoAI/skillto-ai-studio/releases/tag/v5.0.1) 下载并运行 Minimal 或 Full 的 **Setup.exe**。两版都支持 HEIC 封面，Minimal 安装包上限为 120 MB。安装完成后，从开始菜单打开 **Skillto.ai Studio**。详见 [Windows 安装与恢复](#windows-workspace)。
- **macOS 独立启动器本地候选** · 复用 Windows 启动器界面。开发构建、完整组件依赖和发布验收见 [启动器与部署规范](docs/规范/启动器与部署规范.md#macos-独立启动器本地候选)。
- **仅装 Skills 或连接已有工作台** · 使用下面的技能安装提示词。macOS 正式支持 Skills，可连接已有 STASS。

### 官网商品与个人资产（开发分支）

首版按官网实际开放的能力列出商品。选定商品后可看卡片。下载示例为 `skilltoai assets download --slug SLUG --asset-uuid UUID --save NEW_FILE`。使用商品 slug 和该商品内的卡片 UUID。CLI 自动处理同账号下载鉴权，请勿将 Key 放进命令行。

使用本分支配套工作台、[官网 CLI 技能](skills/skillto-ai-studio-cli/references/cli.md#普通用户商品与资产)、Node.js 22+ 和 Python 3.11+。Windows 安装版可用当前用户环境变量 `STUDIO_CONSUMER_CLI` 指向已安装 CLI 技能内的 `scripts/skilltoai.mjs` 绝对路径，源码运行时默认查找仓库内的 CLI。Python 使用虚拟环境时可设置 `STUDIO_CONSUMER_PYTHON` 为含 Studio 客户端依赖的解释器路径。配置后重新启动对应进程。无需更换已安装 Studio 版本。

通过 CLI 完成官网绑定并核对 `tools:list`。在本机工作台 AI 资产的红白模或 StComp 侧栏选择「官网商品与已购资产」。搜索不代购，下载及导入重新查权益。导入需指定同版本的受信任 client.py 和已配对配置。StComp 包须审阅后再授权执行。安装 Skill 不覆盖同名技能，宿主重载后核验发现。当前已做模拟官网、临时安装目录及浏览器交互检查，正式交付和跨项目结算仍待平台联测。

### 工作台与 Skills 安装提示词（Windows x64）

需要 Windows 后台客资巡查时，先完成下方安装与配对，再按[独立 Codex 配置与验收](docs/STASS-PATROL.md)部署只读探针。安装器不会启用调度或写入。

```text
请从 https://github.com/skilltoAI/skillto-ai-studio 为当前 Windows 用户安装并打开工作台和当前客户端的 Skills。先按 README 核对系统架构、已有实例和 GitHub Release 中 Setup.exe 的 SHA-256，再运行适用的安装器。安装后核验工作台健康，回报版本、启动入口绝对路径、本机地址，以及 Skills 和 MCP 的实际状态。已有实例按原版本和安装根处理，未经授权不要切换版本。
```

### 仅安装 Skills 的提示词

复制下方整段到 Codex 或 Claude Code。

```text
请从 https://github.com/skilltoAI/skillto-ai-studio 为当前客户端安装技能。首次安装先问“本机或局域网直连，还是通过长连接访问远程 Studio PC？”已有连接选择则复用。远程模式收集 PC 可达的中继地址。再读取当前版本 apps/stass/work_catalog.json，询问“你日常需要处理哪些工作？（可多选）”，展示五类工作的名称和摘要。支持回复编号或类别名称，已经指定类别就直接采用。按用户选择执行 python scripts/install.py --agent 当前宿主 --groups "类别ID列表" 并传入选定的 --connection-mode direct 或 relay（远程另带 --relay-host 地址），无需再次确认类别。完成后列出待配置项并给一个示例任务。
```

Claude Code 上传分镜成片时，确认已安装 `skillto-ai-studio-ip-storyboard`，在受信任的项目中运行 `claude mcp list` 核对 STASS 连接。工具列表应包含 `studio_media_action` 和 `rewrite_action`。按[成片浮窗操作](skills/skillto-ai-studio-ip-storyboard/references/material-storyboard.md#最终完整视频浮窗)核对版本、上传并回读。

手动安装可运行 `python scripts/install.py --agent codex --groups`，输入如 `2、5`。Claude Code 改用 `--agent claude`。已有选择可用 `--augment --groups edit` 增补，`--dry-run` 只预览。显式 `--skill all` 安装完整技能集。启动器或 Web 设置中的 **安装新组件与技能** 可调整工作偏好、重新检测并复制加装提示词。WorkBody 支持提示词交接，安装接口待宿主验证。

首次无交互安装时，连接模式默认为 `direct`（本机或局域网直连）。自动化脚本可显式传入 `--connection-mode direct`，或为远程中继指定 `--connection-mode relay` 与 `--relay-host`。

## 多机工作台（源码及隔离测试包）

每台机器先按各自平台安装并启动一份 Studio。Windows x64 仍按本页安装程序与同提交 Skills。macOS 14+ Apple Silicon 使用独立测试应用，正式安装范围见下方平台说明。未安装 SNV 时可以单独使用本机工作台。勿用测试包覆盖正式安装。

1. 在目标机启用工作台分享。Windows 需已有可分享地址，Mac 测试版使用菜单栏「本机分享与配对」。在 SNV 中按同账号设备授权建立单向映射并完成配对。每个方向分别授权。
2. Windows 启动器底部显示当前目标和已挂载远端数（包含离线，不含本机和手动局域网）。仅本机时直接打开。有多个目标时选择一个在线工作台。Mac 从菜单栏选择。浏览器提示配对时使用该目标有效授权。
3. 受管直连 MCP 用 `studio_workspace_list` 核对机器名、端口和实例。参见[按目标操作](skills/skillto-ai-studio/references/workspace-targets.md)。卸载前先切回本机，再由 SNV 卸载并释放相应映射。[接口、隔离验证与回退](docs/snv-mount.md)。

## STASS connection

Choose direct LAN access or a self-hosted remote PC relay during setup. [Connection and deployment guide](skills/skillto-ai-studio/references/relay.md)

## Overview

**Skillto.ai Studio is an AI-native personal workspace.** Describe what you want to achieve, and your agent selects the right Skills, works with your records through MCP, and leaves results you can review in knowledge bases, tables, scripts and storyboards. You can step in to edit the work, review it or decide what happens next.

Studio connects to the official Skillto.ai ecosystem. Bring available **AI assets, AI APIs and Skills** from the website into your workflow once the relevant services are connected and authorised. Keep the materials, decisions and deliverables for research, generation, editing and review together in one project. [Visit Skillto.ai](https://www.skillto.ai/)

## AI Art Assets

The Red-and-White Model Library brings motion-reference clips and their generation prompts together. Browse official topics or local collections, preview a clip, and copy its prompt for your own workflow. The screenshot shows a free official topic in the Studio workbench.

![Red-and-White Model Library with topic navigation, motion clips, and copyable prompts](docs/readme/assets/studio-red-white-model-library.png)

## Architecture

![Skillto.ai Studio architecture. Agents use Skills and Personal MCP to operate the local Personal Server and connect to the Skillto.ai platform separately.](docs/readme/assets/studio-architecture.svg)

Agents use Skills to choose a workflow and Personal MCP to act on the local workspace. The Personal Server stores project data. Authorised clients connect to Skillto.ai for cloud assets and generation.

## Who it is for

- **AI educators and paid-content creators** can research topics, break down reference videos, write teaching scripts, and review covers and storyboards.
- **Everyday AI users** can organise research, documents and tasks in knowledge bases, tables and reports, with space for human review notes.
- **AI creators** can manage characters, visual references, shots and motion templates while coordinating image generation, video generation and editing.

## Features

- **Skill orchestration.** One parent Skill routes tasks to 19 specialised Skills for research, media analysis, everyday work, storyboards, covers and reports.
- **A shared workspace for agents and people.** Supported agents read and update workspace records through STASS MCP. People can review and edit the same records in the browser.
- **AI-assisted editing and motion graphics.** Analyse reference clips, select segments and plan talking-head edits from rough cuts and subtitles with HyperFrames or Remotion. Organise templates and previews in Motion.
- **AI image and video generation.** Turn cover concepts, character references and shot plans into visual workflows. Creator MCP can bind assets, validate workflows, run authorised generation jobs and retrieve results. Available APIs, models and Skills depend on the website's offerings and your account permissions.

[Skill catalogue](#skill-catalogue) · [Host compatibility and dependencies](skills/skillto-ai-studio/references/compatibility.md)

## Screenshots

The two screenshots below show the Windows launcher and Beam integration available in the Full installer.

### Desktop workspace

The Windows launcher brings the personal server controls and a tour of the workbench into one window. Check whether the service is running, start or stop it, and open the workspace. Jump to the browser profiles, obtain a web pairing code, or launch 3D Screen Recording from the same window. The browser workspace brings together multimedia tables, tags, Motion templates, scripts and storyboards.

![Desktop workspace](docs/readme/assets/studio-desktop-workspace.png)

### 3D screen recording and editing

Open **3D Screen Recording** from the launcher to capture a product walkthrough, course or software demo. In the separate Beam editor, use the timeline to cut clips and add 2D zoom, 3D camera moves or a magnifier. Set the focus to follow the cursor or pick it manually, choose a perspective preset, and refine the result with captions and audio. The recorder can open while the STASS service is stopped.

![3D screen recording and editing](docs/readme/assets/studio-3d-recording.png)

The remaining screenshots show a running STASS workspace with fictional demo data.

**Motion template gallery with cover previews**

![Motion template gallery with cover previews](docs/readme/assets/studio-motion-gallery.png)

**Multimedia table with image thumbnails**

![Multimedia table with image thumbnails](docs/readme/assets/studio-media-table.png)

**Content planning table and review notes**

![Content planning table and review notes](docs/readme/assets/studio-tables.png)

**Script versions and line annotations**

![Script versions and line annotations](docs/readme/assets/studio-rewrite.png)

**Linked Motion storyboard in the script workspace**

![Linked Motion storyboard in the script workspace](docs/readme/assets/studio-storyboard.png)

## Quick start

Install Git, Python 3.10+ and your target client. Run these commands to preview and install the skills:

```sh
git clone https://github.com/skilltoAI/skillto-ai-studio.git
cd skillto-ai-studio
python scripts/install.py --list
python scripts/install.py --agent codex --groups
```

For Claude Code, use `--agent claude` in place of `--agent codex`. Restart the session and invoke `$skillto-ai-studio` in Codex or `/skillto-ai-studio` in Claude Code.

Codex lists Studio skills by the English IDs in the catalogue below. To invoke a skill in Codex, prefix its ID with `$`.

### Claude Code marketplace · 安装完整插件

Use this option in place of direct skill installation:

```sh
claude plugin marketplace add https://github.com/skilltoAI/skillto-ai-studio.git
claude plugin install skillto-ai-studio@skillto-ai-studio-marketplace
claude plugin list
```

Open a new session and invoke `/skillto-ai-studio:skillto-ai-studio`. See the [installation guide](skills/skillto-ai-studio/references/installation.md) for client-specific paths, upgrades, rollback and troubleshooting.

## Windows workspace

新版启动器源码（需配套服务与桥接程序，旧发行版未包含此功能）中，Windows 和 macOS 独立启动器左下角选中的工作台同时决定网页和受管直连 MCP 的目标。Codex 新注册名为 `skillto-stass`，兼容指向同一安装的 `skillto-table`。每次操作核对所选实例，连接失败时停止，不回退本机。仅「本机分享」新签发的工作台配对码同时授权网页和 AI 读写，旧网页码不扩大权限。 首次更新后重启已有的 stdio 桥接进程。

使用 5.0.1 配套客户端和程序，先安装 Codex CLI 与所需技能。在 Windows 或 macOS 启动器左下角选择本机或局域网。点击「检查 Codex MCP」，缺少注册时点击「连接 Codex MCP」。出现已验证后新开 Codex 会话，用选定工作台已有的 STASR 编号核对标题与链接。切回本机后再次核对，断开远端时不得读到本机记录。旧版 0.4.66 没有这套检查入口，单独安装技能不会更新客户端。详见[桌面连接排查](skills/skillto-ai-studio/references/desktop-mcp.md)。

在可信局域网打开「本机分享」，选择截止日期（默认明天，按服务端本地日期含当天），复制三项信息。接收方点左下角 → 手工添加工作台 → 粘贴分享信息，填写别名后保存并连接。地址支持私有 IPv4 和显式端口的 127.0.0.1。列表与凭据使用当前 Windows 用户 DPAPI 加密保存在安装根 config/workspaces.bin。切换不会更改服务监听或搬移数据。局域网 HTTP 不加密网络流量，只在可信网络使用。

包含「今日」的发行版默认打开工作台的今日概览，可进入事项、看板、日程和甘特。原工作台快捷入口位于「设置 → 常用入口」。事项正文使用 Tiptap 的 npm 组件，支持块菜单、表格、折叠块和站内引用。构建机从锁文件生成浏览器资源及许可证。仅在源码目录单独调试今日前端时，进入 `apps/stass/modules/today` 运行 `npm ci` 和 `npm run build`。正式安装包随附生成资源，使用者无需安装 Node.js。

The preview provides Windows x64 installers and a macOS 14+ Apple Silicon test app. Install the macOS Skills through the separate Skills quick start. The release page records asset checksums, signing status and tested paths.

**Windows x64 5.0.1 preview.** [Minimal installer](https://github.com/skilltoAI/skillto-ai-studio/releases/download/v5.0.1/Skillto-Studio-5.0.1-windows-x64-Minimal-Setup.exe) includes the workbench, MCP and Codex Skills, with optional components installed when needed. [Full installer](https://github.com/skilltoAI/skillto-ai-studio/releases/download/v5.0.1/Skillto-Studio-5.0.1-windows-x64-Full-Setup.exe) includes Beam, StComp dependencies, media tools and offline WebView2. Verify both downloads against the SHA-256 values in the [release notes](https://github.com/skilltoAI/skillto-ai-studio/releases/tag/v5.0.1).

### 安装后如何启动

1. 在 [发行说明](https://github.com/skilltoAI/skillto-ai-studio/releases/tag/v5.0.1) 的 **Assets** 选择以 `-Setup.exe` 结尾的安装器。PowerShell 用 `Get-FileHash -Algorithm SHA256 <下载文件路径>` 核对对应摘要，然后以日常使用 Studio 的 Windows 用户运行。安装器目前未签名，组织策略可能阻止运行。公版支持数据 schema 1 的新装及升级。使用 schema 2 的本地实例需单独走迁移流程。
2. 从开始菜单打开 **Skillto.ai Studio**。自定义安装根的入口名称带有短后缀。安装器回执的 `launchEntry` 为启动入口，快捷方式创建受限时执行 `launchCommand`，它已带正确的 `--config`。
3. 通过实际地址的 `/STASS/health` 确认服务可访问。默认地址为 `http://127.0.0.1:8080/STASS/health`。双击安装器默认安装 Codex Skills。Claude Code 可以带 `--host claude` 运行安装器，或按本页的 Claude Code 路线单独安装 Skills。按需要检查 MCP 配对。

### 引导程序提示找不到 installation.json

`Skillto.ai Studio.exe` 是已安装实例的启动器。`git clone`、GitHub 的 Source code ZIP 和 Skills 安装命令只提供源码或技能。首次本机安装由 `Setup.exe` 创建 `%LOCALAPPDATA%\Skillto.ai\Studio\config\installation.json`。若安装器报错，先看安装器的错误，或带 `--result-file <回执绝对路径>` 重新运行同一安装器获取可用回执。

如果已装在 D 盘等自定义目录，直接运行版本目录中的启动器会默认查找当前用户的 %LOCALAPPDATA% 下的配置。请用该实例的开始菜单入口或回执中的 `launchCommand`。已有实例先核对原安装根和版本，恢复入口时保留原有数据。

### 启动日志提示发行目录含未列文件

如果启动日志提示 `Unlisted files in release package`，先查看当前选定版本和提示的相对路径。调用发行包内嵌的 Python 做诊断时始终显式使用 `python.exe -B`，避免向受校验的版本目录写入缓存。运行开发和依赖测试优先使用独立的 Python 环境。

维护已有 Windows 安装时，兼容现有依赖和数据结构的源码修复可走[本机原位更新](apps/stass/README.md#开发运行)。

确认额外文件全是发行清单之外的 `__pycache__/*.pyc` 后，停服并在共享管理锁内将这些缓存移到 `versions` 外备份。重新校验原发行清单，再用原启动入口打开工作台，核对 `/STASS/health` 返回的版本。出现其他未列文件或摘要不符时，先从对应的可信发行记录核对原产物。

Windows 当前可最小化窗口继续运行，也可在开始菜单里右键应用，选择 **更多 → 固定到任务栏**（菜单可用时）。关闭窗口会停止服务。当前 Windows 发行版尚无通知区域图标。macOS 测试版通过菜单栏管理服务，正式发行仍需完成公证和实机验收。

### macOS 正式版构建与验收

在有 Developer ID Application 证书和 `notarytool` 钥匙串配置的 Apple Silicon 构建机上，从已核对的 GitHub `main` 提交运行 `bash apps/macos/build.sh --release <新版本号>`。将签名身份名称和公证配置名称分别设为 `STUDIO_MAC_SIGN_IDENTITY` 和 `STUDIO_MAC_NOTARY_PROFILE`。构建生成 `Skillto-Studio-<版本号>-macOS-arm64.zip` 及 SHA-256，在解包后检查签名、附加票据、Gatekeeper 和服务冒烟。普通 `bash apps/macos/build.sh` 生成供 CI 冒烟的构建。

正式发行前用两平台的候选资产完成[实机对照验收](docs/规范/测试与验收规范.md#macos-正式版对照验收)。双端正式客户端从同一个 `main` 提交构建并同步挂到新标签。当前下载仍为 [5.0.1 预发行](https://github.com/skilltoAI/skillto-ai-studio/releases/tag/v5.0.1)。

Use the default `main` branch for current source and Skills. The preview installer was built from its tagged source.

For local video overlay removal, run `python scripts/install.py --agent codex --skill skillto-ai-studio-video-overlay-removal` from this checkout (use `--agent claude` for Claude Code). The `skillto-ai-studio-video-overlay-removal` child has a separate [Windows MiniMax-Remover runtime setup](skills/skillto-ai-studio-video-overlay-removal/references/runtime.md). The runtime and non-commercial weights are downloaded separately on a CUDA-capable NVIDIA PC.

Follow the [offline build guide](apps/stass/README.md#构建离线-windows-x64-候选包) to build a package with the Go launcher, bundled Beam recording editor, WebView2 offline prerequisite, embedded Python, frontend and bundled Skills. From the built package directory, run the installer with the build's SHA-256 digest for `release.json`:

```powershell
.\Install.ps1 -ManifestSha256 $manifestSha256
```

The default install location is `%LOCALAPPDATA%\Skillto.ai\Studio`. To test with an isolated instance, supply `-Root <new-directory> -Port <free-port>`. Host MCP registration, full installation and upgrade on another Windows machine, cross-machine data migration, and full rollback still require validation. [Windows installation audit](docs/WINDOWS-INSTALL-AUDIT.md)

On an existing workstation, routine maintenance updates the current version in place. Packaging or installing a new version requires explicit user authorization. See the [local maintenance and version retention policy](docs/规范/版本与数据一致性规范.md#本机原位更新与版本保留).

If the launcher reports that Studio is still stopping, let pending work finish before retrying or installing an update. Check `%LOCALAPPDATA%\Skillto.ai\Studio\logs\service.log` for service shutdown and `logs\launcher.log` under the same installation root for launcher errors. On 0.4.61, a service stuck after closing its HTTP listeners may require a Windows sign-out before the fixed package can be installed. Save your work before signing out, then run the installer against the same installation root.

To use the Windows workspace from another device through a private HTTPS reverse proxy, see the [external HTTPS setup](apps/stass/README.md#外部-https-网页访问).

Windows packages built from the current source include FFmpeg in both editions for Douyin HEIC thumbnails in STASS tables.

## Skill catalogue

在 Windows 上安装社交采集相关技能后，官网查询使用 Node.js 22+ 和本人授权的 Creator Key。浏览器路线需要本机 Studio 的受管 Chrome 档案、可用的浏览器工具以及 Python Scrapling。抖音官方 CLI 单独安装与授权。详见[子技能配置与验收](skills/skillto-ai-studio/references/child-setup.md#skillto-ai-studio-douyin-xhs-crawler)。

| Skill | What it does | Setup |
| --- | --- | --- |
| [skillto-ai-studio](skills/skillto-ai-studio/SKILL.md) | Parent entry point for task routing | [Guide](skills/skillto-ai-studio/references/installation.md) |
| [skillto-ai-studio-douyin-xhs-crawler](skills/skillto-ai-studio-douyin-xhs-crawler/SKILL.md) | Cross-platform search, account and work analysis via Studio CLI, managed Scrapling, then official Douyin CLI | [Guide](skills/skillto-ai-studio/references/child-setup.md#skillto-ai-studio-douyin-xhs-crawler) |
| [skillto-ai-studio-social-publishing](skills/skillto-ai-studio-social-publishing/SKILL.md) | Authorized creator-center publication and owned analytics through a managed Studio browser | [Guide](skills/skillto-ai-studio/references/child-setup.md#skillto-ai-studio-social-publishing) |
| [skillto-ai-studio-douyin-analytics](skills/skillto-ai-studio-douyin-analytics/SKILL.md) | Owned Douyin work analytics and offline capture/SQLite normalization | [Guide](skills/skillto-ai-studio/references/child-setup.md#skillto-ai-studio-douyin-analytics) |
| [skillto-ai-studio-tiktok-crawler](skills/skillto-ai-studio-tiktok-crawler/SKILL.md) | Authorised TikTok collection, multilingual search and trend analysis | [Guide](skills/skillto-ai-studio/references/child-setup.md#skillto-ai-studio-tiktok-crawler) |
| [skillto-ai-studio-workbench](skills/skillto-ai-studio-workbench/SKILL.md) | Browser extension, clip selection and export, playback and notes | [Guide](skills/skillto-ai-studio/references/child-setup.md#skillto-ai-studio-workbench) |
| [skillto-ai-studio-table](skills/skillto-ai-studio-table/SKILL.md) | Multimedia tables, human review and semantic MCP tools | [Guide](skills/skillto-ai-studio/references/child-setup.md#skillto-ai-studio-table) |
| [skillto-ai-studio-today](skills/skillto-ai-studio-today/SKILL.md) | 今日事项、团队、看板、日程和甘特排期 | [配置](skills/skillto-ai-studio/references/child-setup.md#skillto-ai-studio-today) |
| [skillto-ai-studio-private-ai](skills/skillto-ai-studio-private-ai/SKILL.md) | Private operations on Windows. Select 私域 AI in Components and Skills, pair the table service and separately install the authorized INT product skill with its private operations reference. Verify both schemas before writes. | [Guide](skills/skillto-ai-studio/references/child-setup.md#skillto-ai-studio-private-ai) |
| [skillto-ai-studio-reports](skills/skillto-ai-studio-reports/SKILL.md) | Local Metabase reports, charts, archiving and restore | [Guide](skills/skillto-ai-studio/references/child-setup.md#skillto-ai-studio-reports) |
| [skillto-ai-studio-style-library](skills/skillto-ai-studio-style-library/SKILL.md) | Research across 16 visual styles and element-level motion planning | [Guide](skills/skillto-ai-studio/references/child-setup.md#skillto-ai-studio-style-library) |
| [skillto-ai-studio-assets](skills/skillto-ai-studio-assets/SKILL.md) | Four AI asset libraries with two-level personal Topics, item CRUD and ratings, and read-only official and server sources through one MCP tool | [Guide](skills/skillto-ai-studio/references/child-setup.md#skillto-ai-studio-assets) |
| [skillto-ai-studio-motion](skills/skillto-ai-studio-motion/SKILL.md) | Motion template catalogue, inspection, tags, ratings and supported renders | [Guide](skills/skillto-ai-studio/references/child-setup.md#skillto-ai-studio-motion) |
| [skillto-ai-studio-rewrite](skills/skillto-ai-studio-rewrite/SKILL.md) | Source research, transcripts, script versions and human review | [Guide](skills/skillto-ai-studio/references/child-setup.md#skillto-ai-studio-rewrite) |
| [skillto-ai-studio-source-analysis](skills/skillto-ai-studio-source-analysis/SKILL.md) | Batch source intake, timestamp-free V0 and evidence-backed analysis | [Guide](skills/skillto-ai-studio/references/child-setup.md#skillto-ai-studio-source-analysis) |
| [skillto-ai-studio-qwen38-media-analysis](skills/skillto-ai-studio-qwen38-media-analysis/SKILL.md) | Qwen3.8 media analysis, OCR, keyframes and shots | [Guide](skills/skillto-ai-studio/references/child-setup.md#skillto-ai-studio-qwen38-media-analysis) |
| [skillto-ai-studio-talking-head-edit](skills/skillto-ai-studio-talking-head-edit/SKILL.md) | HyperFrames planning and Remotion editing from rough cuts and timed subtitles | [Guide](skills/skillto-ai-studio/references/child-setup.md#skillto-ai-studio-talking-head-edit) |
| [skillto-ai-studio-ip-storyboard](skills/skillto-ai-studio-ip-storyboard/SKILL.md) | Versioned shot and media plans for AI education creators through STASS MCP | [Guide](skills/skillto-ai-studio/references/child-setup.md#skillto-ai-studio-ip-storyboard) |
| [skillto-ai-studio-xiaoyu-cover](skills/skillto-ai-studio-xiaoyu-cover/SKILL.md) | Branded Xiaoyu covers. Prefers Codex built-in image generation, with Creator generation available on other hosts. | [Guide](skills/skillto-ai-studio/references/child-setup.md#skillto-ai-studio-xiaoyu-cover) |
| [skillto-ai-studio-workflow-mcp](skills/skillto-ai-studio-workflow-mcp/SKILL.md) | Visual workflow editing, asset binding and execution via Creator MCP | [Guide](skills/skillto-ai-studio/references/child-setup.md#skillto-ai-studio-workflow-mcp) |
| [skillto-ai-studio-video-overlay-removal](skills/skillto-ai-studio-video-overlay-removal/SKILL.md) | Local removal of titles, animated text, watermarks and logos with MiniMax-Remover. | [Windows runtime setup](skills/skillto-ai-studio-video-overlay-removal/references/runtime.md) |
| [skillto-ai-studio-video-replica](skills/skillto-ai-studio-video-replica/SKILL.md) | Reference-led video adaptation and local timeline rendering. |
| [skillto-ai-studio-social-collection](skills/skillto-ai-studio-social-collection/SKILL.md) | Public data collection through the SkillTo.ai CLI. |
| [skillto-ai-studio-cli](skills/skillto-ai-studio-cli/SKILL.md) | Direct Creator MCP model discovery, quotes and generation with a bundled CLI. Requires Node.js 22+ and a Creator API key. | [Setup and CLI](skills/skillto-ai-studio-cli/references/cli.md) |
| [skillto-ai-studio-video-generation](skills/skillto-ai-studio-video-generation/SKILL.md) | 文字、参考图、首尾帧、混合参考与 H3 角色转绘。 | [视频模型与 CLI 参数](skills/skillto-ai-studio-video-generation/references/models-and-cli.md) |
| [skillto-ai-studio-audio-generation](skills/skillto-ai-studio-audio-generation/SKILL.md) | Seed Audio 1.5 生成与分轨、Speech 2.8 HD 语音合成。 | [音频模型与 CLI 参数](skills/skillto-ai-studio-audio-generation/references/models-and-cli.md) |
| [skillto-ai-studio-seedaudio15](skills/skillto-ai-studio-seedaudio15/SKILL.md) | 离线编写分时对白与表演提示。生成 WAV 需要 Node.js 22+、官网模型权限、FFmpeg 和 FFprobe。 | [安装与验收](skills/skillto-ai-studio/references/child-setup.md#skillto-ai-studio-seedaudio15) |
| [skillto-ai-studio-image-generation](skills/skillto-ai-studio-image-generation/SKILL.md) | 文生图、图生图与图片编辑。 | [图片模型与 CLI 参数](skills/skillto-ai-studio-image-generation/references/models-and-cli.md) |
| [skillto-ai-studio-text-generation](skills/skillto-ai-studio-text-generation/SKILL.md) | 官网对话模型生成稿件、摘要与结构化文本。 | [文本模型与 CLI 参数](skills/skillto-ai-studio-text-generation/references/models-and-cli.md) |
| [skillto-ai-studio-character-card](skills/skillto-ai-studio-character-card/SKILL.md) | Prompts and reference checks for character portraits and multi-view sheets | [Guide](skills/skillto-ai-studio/references/child-setup.md#skillto-ai-studio-character-card) |
| [skillto-ai-studio-depth-gray-replica](skills/skillto-ai-studio-depth-gray-replica/SKILL.md) | Authorised source collection, cut verification and timed breakdown | [Guide](skills/skillto-ai-studio/references/child-setup.md#skillto-ai-studio-depth-gray-replica) |
| [skillto-ai-studio-depth-gray-workflow](skills/skillto-ai-studio-depth-gray-workflow/SKILL.md) | Depth video, audio, shot references and editable SaaS workflows | [Guide](skills/skillto-ai-studio/references/child-setup.md#skillto-ai-studio-depth-gray-workflow) |
| [skillto-ai-studio-h3-workflow](skills/skillto-ai-studio-h3-workflow/SKILL.md) | Source-driven H3 character workflows with costume and prop references | [Guide](skills/skillto-ai-studio/references/child-setup.md#skillto-ai-studio-h3-workflow) |
| [skillto-ai-studio-ip-store](skills/skillto-ai-studio-ip-store/SKILL.md) | Character and scene libraries. Prefers Codex built-in image generation, with Creator generation available on other hosts. | [Guide](skills/skillto-ai-studio/references/child-setup.md#skillto-ai-studio-ip-store) |

## Contributing

```sh
python scripts/validate_repo.py
python -m unittest discover -s tests -v
git diff --check
```

See the [contribution and publishing rules](CONTRIBUTING.md), [technical standards](技术规范.md) and [distribution notes](docs/DISTRIBUTION.md).

AI资产 → StComp库提供模板预览、五星评分和时间线编辑。完整渲染需要本机 Node.js 22+、FFmpeg（含 ffprobe）与可用 Chrome/Chromium。内部自动化入口为 `stcomp_action`。参见 [StComp 模块规范](docs/规范/StComp模块规范.md) 和 [STASS 程序 README](apps/stass/README.md)。

## License

Skillto.ai Studio's project code is available under the [PolyForm Noncommercial License 1.0.0](LICENSE). The license permits personal noncommercial use, modification and redistribution as described in its terms. For use outside that grant, including commercial licensing, request written permission through [Skillto.ai Support](https://www.skillto.ai/support). Third-party components, brand assets, official AI APIs and hosted asset libraries are governed by their applicable terms.

## 选题雷达

「做自媒体账号」增加 [选题雷达](docs/规范/选题雷达模块规范.md)。在支持 `radar_action` 的同一工作台实例打开 `/STASS/radar/`，核对账号表和今日新选题。Windows 上采集端另需 Node.js 22+、已授权的官网 CLI 和已配对的 MCP 客户端。定时分析和手动拓展消费者由获授权的内部客户端提供，安装工作台不会自动开通付费服务。

刷新指定抖音账号的最新作品时，使用官网 CLI 的 `collect posts`，从该账号首页开始。安装后可用 `collect alternatives --filter douyin.posts --json` 或本地 stdio 的 `collection_list_alternatives` 只读检查[匿名备选及权限](skills/skillto-ai-studio-cli/references/cli.md#采集备选与恢复)。离线可用性未知。当前仅完成模拟线路验证，正式备选待官网交付与验收。参见[首屏参数、线路发现和时效核验](docs/规范/选题雷达模块规范.md#按账号采集最新作品)。
