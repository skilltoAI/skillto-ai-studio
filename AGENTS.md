# Repository instructions

每次 vibe coding（规划、开发、修复、重构、验证）必须先读取并遵循本项目
[技术规范.md](技术规范.md)，再按唤醒词、修改路径和影响累加读取专项规范。
范围扩大必须补读；必要时同一变更更新相关规范和总索引。
所有完成的逻辑变更必须更新统一 CHANGELOG.md、执行检查并本地提交；
工作台迁移必须保留全部模块功能、业务数据和多媒体数据，逐项验收。

`skills/` is the source of truth. Keep the parent `skills/skillto-ai-studio/SKILL.md`
in sync with the child capabilities. Preserve each child's authorization and
production boundaries. Do not silently replace required external tools.

Keep skills as sibling folders with matching `name` frontmatter. Use relative
paths for bundled resources; resolve scripts from the loaded skill directory,
not a hard-coded Codex or Claude installation. Host-specific MCP/tool names are
capabilities to discover, not a promise that another client provides them.

Read `CONTRIBUTING.md` for validation and Git conventions. Do not commit runtime
state, credentials, collected media, research outputs, or local executables.
Do not overwrite unrelated existing changes. Publication and Git pushes require
an explicit user request; local preparation is allowed.

Do not synchronize all installed skills automatically. If a task includes updating
an installed copy, compare it with the repository and copy only the intended files.

## 个人工作站的本机运维授权

已安装 `versions` 目录视为只读发行快照。诊断、检查依赖或运行临时命令时优先用开发环境的
Python。每次调用安装包内嵌的 `python.exe` 都必须显式传 `-B`，包括 `-c`、`-m` 和管道脚本，
防止写出清单外的 `__pycache__` 并使下一次启动被完整性校验拒绝。

严禁自动升级 Studio。常规开发和修复只原位更新已选中的本机版本，保持版本号和目录名，
不得在 `C:\Users\Administrator\AppData\Local\skillto.ai\Studio\versions`（或自定义安装根的
`versions`）新建版本目录。改动较大确需新版本时，先向用户说明原因，取得明确授权后才可改版本号、
打包、登记新目录或切换。Git 推送、对外发布及远程网站部署各自仍须明确授权。

本机原位更新已获授权。可关闭目标引导 EXE、正常停服、重新编译所需产物、原位替换并重启，
无需再次确认。操作前核对目标实例并等待在途任务结束，使用共享管理器正常停启，保留业务数据、
媒体和配置，完成后验证服务健康、运行版本和受影响功能。原位更新能力受限时报告具体障碍。

`versions` 只保留最近 3 个已登记版本目录（含当前版本）。清理前核对当前版本和回退或恢复引用，
只清理能确认已停用且不再被引用的更旧版本。遇到受保护目录阻碍达到上限时，保留该目录并报告原因。
详见[技术规范](技术规范.md)及[版本与数据一致性规范](docs/规范/版本与数据一致性规范.md)。

## GitHub 主干协作与发布

- GitHub 远端 `github` 只保留默认主干 `main`。获得明确推送授权后，只更新 `refs/heads/main` 并回读 SHA。
- 每次向 GitHub 更新代码前，先拉取最新分支引用，盘点所有本地和远端分支，将所有未废弃分支的最新提交合入本地 `main`。逐一验证分支顶端已包含在待推送提交的历史中。仍有活跃分支未合入、冲突未解决或验收未通过时，暂缓推送。发布时从已回读验证的远端 `main` 固定提交构建和打标签。
- 每次 GitHub Release（含预发行）均须在同一版本标签下同步发布最新的 Windows x64 和 macOS Apple Silicon 客户端。核对两个平台的版本、提交、SHA-256 和下载安装入口。任一平台缺少产物或未通过对应验收时，暂缓公开整个 Release。
- 默认在现有 `main` 上开发和提交。原则上不开新分支。确需例外时，先说明必要性、用途和清理时点并取得项目负责人明确同意。临时隔离验证可用分离 HEAD 的工作树。开发限于已确认的任务范围，新增功能须先获得明确需求。
- 已确认废弃的分支停止开发和发布。核对是否误含待保留的改动、是否被工作树占用及远端删除权限，再移除对应工作树和本地、远端分支引用。记录废弃原因与最后提交 SHA。已废弃分支不恢复、不重新创建。清理远端分支前确认 `main` 已存在且为默认分支。

## Windows 安装

- 每次涉及安装、构建、依赖或宿主集成，检查根 README 能否让另一台 Windows 机器的 Codex/Claude 完整安装程序和全部技能；按技术规范读取启动器与部署规范，更新安装步骤、限制及验收记录。
- 本仓库正式指令文件名为 `AGENTS.md`，不另建不同步的 `AGENT.md`。
