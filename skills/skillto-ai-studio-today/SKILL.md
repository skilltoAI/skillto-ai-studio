---
name: skillto-ai-studio-today
description: 通过 STASS MCP 整理今日、日报、周报、周复盘及 Backlog 事项，维护看板、日程、甘特排期与团队责任人。
---

# 今日事项与团队

指定工作台时先用 `studio_workspace_list` 核对机器名、端口及实例。依[多机操作指引](../skillto-ai-studio/references/workspace-targets.md)，每次 STASS MCP 增删改查及回读均带同一 `studio_target`。目标不明确或不可用时停止，不切回本机。

发现当前已连接 STASS 的 `today_action`、`team_action` 和 `stass_resolve`。工具不可用时说明缺少的能力。事项、成员、日程和媒体都使用 MCP，沿用实例配对权限。

- 简报用 `overview`，支持 `date`（ISO 日期）、`mine` 或 `assigneeId`。事项列表用 `list_items`，可按 `stage`、`status`、`priority`、`assigneeId`、`dueFrom`、`dueTo`、`q` 筛选，按 `nextCursor` 翻页。
- 团队日报和周报用 `report_calendar` 查看各成员事项数，传 `kind: daily` 或 `weekly`、可选 `date`。读取全文用 `get_report`，传类型、ISO 日期及 `memberId`。用 `save_report` 提交当前 `revision` 和完整 `items` 列表，避免覆盖同一报告的其他事项。每行用 `text` 和 `status`，日报状态为 `completed`、`in_progress`、`delayed`、`high_risk`、`shelved`，可传 `dueDate`。当天未保存时回读会带入上次日报的未结束事项。周报状态为 `completed`、`delayed`、`risk`、`high_risk`。周报先写计划时状态可空，复盘用 `review`。周报以包含所选日期的周一定位。
- 按 UUID 或 STASR 调用 `get_item`。解析跨模块的 STASP/STASR 时，先用 `stass_resolve` 回读对象，再将编号写到事项的 `links`。
- 新建用 `create_item`。正文提交 `contentMarkdown` 或 `content`（ProseMirror JSON）。编辑用 `update_item`，传 `id`、当前 `revision` 和 `patch`。使用带时区的 ISO 时间戳表示有时刻的安排。
- 排序和移动用 `move_item`，传 `id`、`revision`、目标 `stage` 或 `status`，可加 `beforeId` 或 `afterId`。列为 `backlog`、`doing`、`done`。状态为 `not_started`、`research`、`in_progress`、`blocked`、`success`、`failed`、`cancelled`。移动到已完成时按用户说明填写结果。
- 用 `item_history` 分页查看历史，按 `nextBefore` 翻页。`add_comment` 接收 `id` 与 `text`。用 `delete_item` 和 `restore_item` 协同更新删除状态，保持原编号。
- 日程用 `list_events`、`create_event`、`update_event`、`delete_event`。日程含 `start`、`end`、`allDay`、可选 `itemId` 与 `memberIds`。全天日程的结束日期为右开边界。用 `gantt` 查看 `week`、`month`、`custom` 范围，改期使用 `update_item`。
- `team_action` 管理成员。用 `list_members`、`get_member` 读取，使用 `create_member`、`update_member` 保存。有关联的成员用 `deactivate_member`，按需传 `transferTo`。无关联时支持 `delete_member`。成员是责任人名录，邮箱仅用于成员资料，移动卡片不发送邮件或即时消息。
- 写入先传 `dryRun: true` 预检，再提交原参数并回读。遇到 `revision_conflict` 时核对 `current`，根据用户意图重建变更。媒体原件用 `studio_media_action` 上传，可用 `attach` 关联 `section: today`、`objectId: <事项 UUID>`。

以上动作作为 `arguments.action` 发送。给用户回报时优先提供事项编号、链接和已核对的结果。
