# 维护与 Git 规范

## 修改范围

`skills/` 是分发源；已安装的 `~/.agents/skills`、旧 `~/.codex/skills`、
`~/.claude/skills` 或客户端插件缓存是运行副本。
新增技能使用 `skills/<name>/SKILL.md`，目录名与 YAML `name` 一致，保留简洁、
可区分的 `description`。脚本、参考文档、资源跟随各自技能；按需读取参考文档。
Codex 的 `agents/openai.yaml` 中，`interface.display_name` 与 YAML `name`
使用同一个英文技能 ID。简短描述可以使用中文。
新增、改名或移除子技能时，同步更新父技能路由、README 清单、技术规范中的 Git 路径表和兼容性说明。
安装器自动发现技能，不维护第二份硬编码名单。

保留子技能真实的业务边界和用户授权范围。部署地址、品牌和历史数据集若只属于
维护者环境，应明确标识；不能把安装成功写成功能已经可用。不要给其他客户端
虚构工具，也不要为了通用安装修改现有账号或覆盖 MCP 配置。

## 分支与提交

- 默认在现有 `main` 上开发，按明确需求控制改动范围。原则上不开新分支，例外和废弃分支按[版本与协作规范](docs/规范/版本与协作规范.md)处理。临时隔离验证可用分离 HEAD 的工作树。
- 提交格式建议 `type(scope): summary`，例如 `fix(install): include all discovered skills`。
  类型使用 `feat`、`fix`、`docs`、`refactor`、`test`、`chore`。
- 一次提交围绕一个可说明的变更；不要混入其他任务已有修改。按具体路径暂存，
  查看 `git diff --cached` 后再提交，不直接 `git add .` 收集工作目录。
- 不在共享分支 force push，不擅自 reset/clean 用户工作区。上传和发布须有明确请求。
- 未获用户明确上传指令时仅本地准备；获得指令后只推送其指定仓库和范围。

## 可以提交什么

提交技能说明、可复用代码、必要品牌参考和经过脱敏的例子。任务产物放在根目录的
`work/`、`research/`、`data/`、`runtime/`，这些目录不进入 Git。
Cookie、API Key、浏览器档案、`.env`、数据库、本机配置、构建 EXE 和缓存不提交。
可分发代码需要的静态数据应放入具体技能的 `assets/`，不要放在被忽略的 `data/`。
`.gitignore` 不会移除已跟踪文件；提交前仍需审查暂存清单。不要在检查输出中打印密钥。

文本使用 UTF-8 与 LF，由 `.gitattributes` 统一。Shell 入口保留可执行位；
不要只为换行符批量重写无关文件。

## 验证

在仓库根目录运行（安装与仓库检查只依赖 Python 3.10+ 标准库）：

```sh
python scripts/validate_repo.py
python -m unittest discover -s tests -v
git diff --check
```

技能结构修改后，如果装有 Codex skill-creator，再用其 `scripts/quick_validate.py`
逐个检查技能（该验证器需要 PyYAML；Windows 用 `python -X utf8` 避免系统编码干扰）；
它不能替代真实能力验证。修改业务代码时运行
对应技能已有测试，不对本次未改动的联网采集、远程服务或收费生成做真实调用。

Claude Code 本机可用时，检查两份清单：

```sh
claude plugin validate .claude-plugin/plugin.json
claude plugin validate .
```

本地查看插件：`claude --plugin-dir .`，在会话中检查技能列表并调用
`/skillto-ai-studio:skillto-ai-studio`。这是人工交互验收，不需要为验证自动运行外部工作流。

## 协作与发布准备

开发前拉取 GitHub 默认分支，使用干净工作树集成本次变更。每个完成的逻辑变更在根 CHANGELOG.md 记录并验证。正式发行从已审查的干净提交构建并核对许可、资产和清单。

## 发布到 GitHub

跨项目或跨会话复用本机认证与推送步骤，见 [Windows 本机 GitHub 提交与推送交接](docs/GITHUB-HANDOFF.md)。

目标为 [skilltoAI/skillto-ai-studio](https://github.com/skilltoAI/skillto-ai-studio)，使用独立远端 `github`。维护者在同一 Windows 用户下使用 Git for Windows 和 Git Credential Manager（GCM），通过 Windows 凭据管理器复用 GitHub HTTPS OAuth 登录。新环境按浏览器提示登录有仓库写权限的账号。提交作者配置与 GitHub 登录分别核查。

```powershell
git config --show-origin --show-scope --get-all credential.helper
git credential-manager github list
git remote -v
# 仅在尚无 github 远端时添加
git remote add github https://github.com/skilltoAI/skillto-ai-studio.git
git remote get-url --push --all github
git ls-remote --symref github HEAD
```

认证缺失或失效时可执行 `git credential-manager github login --browser`，通过浏览器完成授权。[GitHub 凭据缓存说明](https://docs.github.com/en/get-started/git-basics/caching-your-github-credentials-in-git?platform=windows)

确认目标仓库、分支和公开范围，按本文件执行检查与本地提交。首次公开推送须审查待推送提交可达的历史，既有 Git 忽略规则不影响已跟踪的历史内容。每次更新 GitHub 前，先拉取最新引用，确认所有未废弃分支的最新提交都已合入本地 `main` 并通过验收。获得推送授权后，仅更新默认分支 `main`。

```powershell
git push github refs/heads/main:refs/heads/main
git ls-remote --exit-code github refs/heads/main
git rev-parse refs/heads/main
```

回读的远端 SHA 必须与本地提交一致。如果 GitHub 规则拒绝更新，向维护者报告限制。

`.github/workflows/validate.yml` 是 GitHub 的跨系统 CI。
本地测试无需任何服务凭据。
