---
name: skillto-ai-studio-douyin-analytics
description: 从抖音创作者中心分析本人账号、作品、播放和互动趋势、留存曲线及文稿，并规范化授权的捕获或 SQLite 数据。
---

# 自有抖音作品分析

指定工作台时先用 `studio_workspace_list` 核对机器名、端口及实例。依[多机操作指引](../skillto-ai-studio/references/workspace-targets.md)，每次 STASS MCP 增删改查及回读均带同一 `studio_target`。目标不明确或不可用时停止，不切回本机。

源自 `skilltoai-creator-douyin`。采用它的本地整理、稳定 ID、分批同步和素材边界。Studio 使用已授权的多用户浏览器和 Scrapling 采集，使用官网 CLI 访问 Creator MCP。先读[受管浏览器与 Scrapling](../skillto-ai-studio-douyin-xhs-crawler/references/studio-browser.md)。

1. 在同一受管档案打开抖音创作者中心，确认自有账号 ID。只读取指定日期及作品范围。优先用作品列表及当前页面实际加载的后台数据，按需获取互动、趋势、留存、文稿或指标说明。页面未开放的指标标为缺失。避免收集无关账号、Cookie 或授权头。
2. 有授权的历史捕获或规范化 SQLite 时按[来源映射](references/source-mapping.md)导入。在私有目录运行随附的 `scripts/normalize_capture.py`。它只读取本地捕获或数据库，并输出可检查的批次 JSON。
3. 分析时先说明覆盖范围、时区、统计窗口和基准。区别播放量、5 秒留存、完整播放率、2 秒跳出率及平台定义的互动率。一条作品的总量快照与按日趋势分别记录。平台不给分母时不推导比率。可按作品或日期用 STASS 表格交付。
4. 用户明确要求同步官网时，读取[Creator MCP 合约](references/api-contract.md)及[Studio CLI](../skillto-ai-studio-cli/SKILL.md)，用 `tools:list` 核对 `douyin_*` 工具、当前账户和授权范围，再经 `tools:call` 写入批准的数据。保留同一批次文件、版本及幂等标识；收到回执再标记同步成功。缺工具时保留本地结果。素材只有单独授权时才下载或同步，视频下载交给 [工作台技能](../skillto-ai-studio-workbench/SKILL.md)。

公开账号或作品查询交给采集技能，作品发布交给[社交平台发布](../skillto-ai-studio-social-publishing/SKILL.md)。
