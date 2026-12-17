# Windows 本机 GitHub 提交与推送交接

Studio 用 **Git for Windows 的 `git push`** 将已审查的 Git 提交推送到 GitHub，通过 **HTTPS + Git Credential Manager（GCM）** 认证。GCM 通过浏览器完成 GitHub OAuth 登录，把凭据保存在 Windows 凭据管理器。以同一 Windows 用户运行的 PowerShell、Codex 和 Claude Code 可以复用匹配的 GitHub 登录。实际推送仍取决于该账号的仓库权限和目标分支规则。此流程直接用 Git 和 GCM 命令，无需安装 `gh` 或连接 GitHub 插件。[GitHub 官方凭据说明](https://docs.github.com/en/get-started/git-basics/caching-your-github-credentials-in-git?platform=windows)

## Studio 的实际约定

| 项目 | 配置 |
| --- | --- |
| GitHub 远端 | `github` → `https://github.com/skilltoAI/skillto-ai-studio.git` |
| 开发分支 | 本地保留 `anycom`，任务可使用各自的 `codex/...` 分支和工作树 |
| GitHub 推送目标 | 默认主干 `refs/heads/main`，明确获准后仅更新此引用 |
| Codeup | 保留 `origin` 和 `codeup`；按仓库规则用 `scripts/codeup_git.py` 及独立的拉取、推送凭据 |

2026-12-17 本机核对到系统级 `credential.helper=manager`、GCM 中有一条 GitHub 账号记录、Studio 的实际 push URL 与上表一致。只读回查确认 GitHub 默认分支为 `main`。这些检查只验证本机配置和远端可读性。Studio 提交前更新 `CHANGELOG.md`，运行仓库检查并本地提交。正式发行和部署有各自的授权与步骤。[Studio 维护与发布规范](../CONTRIBUTING.md)

## 在其他项目或会话复用

### 1. 核对本机工具与账号

在**目标仓库**根目录用 PowerShell 执行。Git 提交作者由 `user.name`、`user.email` 决定，GCM 列出的账号用于 GitHub 认证。两处都按项目要求核对。

```powershell
git rev-parse --show-toplevel
git --version
git credential-manager --version
git config --show-origin --show-scope --get-all credential.helper
git credential-manager github list
git config --get user.name
git config --get user.email
```

在这台机器上通常可直接使用已有登录。缺少匹配账号时，运行 `git credential-manager github login --browser`，在浏览器选择对目标仓库有写权限的账号并完成授权。凭据由 GCM 管理，请勿把令牌写入命令、远端 URL、项目文件或会话记录。若仓库配置了其他 credential helper，先核对生效顺序和项目约定。

### 2. 核对仓库与发布范围

按目标项目的规范确定 GitHub 仓库、现有远端名、目标分支和公开范围。以下以名为 `github` 的独立远端为例。仓库已有合适的 HTTPS 远端时，直接使用其名称。

```powershell
git remote
# 仅当需要独立远端且 github 尚未配置时添加，先替换 OWNER 和 REPO。
git remote add github https://github.com/OWNER/REPO.git
git remote get-url github
git remote get-url --push --all github
git ls-remote --symref github HEAD
```

核对实际 push URL，因为单独的 push URL 或 Git 的 URL 重写配置可能改变目标。命令中的仓库和分支来自当前项目与用户指示。新建空仓库可能没有远端 HEAD，此时按该项目确认首推分支。首次公开推送前审查候选提交可达的全部历史及再分发范围，特别是以前提交过的凭据、私有资料、业务数据和媒体。

### 3. 本地提交、获准推送并回读

检查本次变更，按具体文件路径暂存，查看 `git diff --cached`，执行项目要求的检查并 `git commit`。本地提交之后记下已审查的完整 SHA。用户明确授权推送后，在**同一个目标仓库**使用下方命令。替换远端名、仓库 URL、目标分支及完整的提交 SHA，用固定提交避免其他会话推进分支后把额外内容一并推送。

```powershell
$githubRemote = 'github'
$githubUrl = 'https://github.com/OWNER/REPO.git'
$githubTarget = 'refs/heads/main'
$githubCommit = 'REPLACE_WITH_FULL_REVIEWED_COMMIT_SHA'

$githubPushUrls = @(git remote get-url --push --all $githubRemote)
if ($LASTEXITCODE -ne 0 -or $githubPushUrls.Count -ne 1 -or $githubPushUrls[0] -cne $githubUrl) {
    throw '实际 push URL 与已确认的 GitHub 仓库不一致'
}
$gitResolvedCommit = git rev-parse --verify "${githubCommit}^{commit}"
if ($LASTEXITCODE -ne 0 -or $gitResolvedCommit -cne $githubCommit) {
    throw '请填写已审查提交的完整 SHA'
}

git push --no-follow-tags --recurse-submodules=no $githubRemote "${githubCommit}:${githubTarget}"
if ($LASTEXITCODE -ne 0) { throw 'GitHub 推送失败' }

$githubRemoteRef = @(git ls-remote --exit-code $githubUrl $githubTarget)
if ($LASTEXITCODE -ne 0 -or $githubRemoteRef.Count -ne 1 -or
    $githubRemoteRef[0] -cne "$githubCommit`t$githubTarget") {
    throw '远端引用尚未核验为目标 SHA'
}
$githubRemoteRef
```

将远端回读的分支和完整 SHA 写入交接。认证失败时核对 GCM 账号、仓库权限及组织授权。若远端已有新提交导致 non-fast-forward，先拉取并审查差异。分支保护要求 PR 时，按目标项目的授权范围走 PR 审查流程。遇到拒绝时保留已审核提交，避免强推。

## 给本机新会话的提示词

将这份文档的本机绝对路径连同目标仓库和本次动作发给会话。可直接使用下面这段提示词。

> 先读本机《Windows 本机 GitHub 提交与推送交接》以及目标仓库的 AGENTS.md 和贡献指南。用同一 Windows 用户的 Git HTTPS 和 GCM。只准备本地提交，回报候选 SHA，等待我明确授权推送；授权后按我指定的仓库和分支推送，并回读远端 SHA。
