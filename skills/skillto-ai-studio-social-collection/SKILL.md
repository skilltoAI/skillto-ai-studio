---
name: skillto-ai-studio-social-collection
description: 通过 SkillTo.ai 官网发现多平台已开放的采集操作，采集公开内容并整理为复刻或报表输入。
---

# 多平台采集

指定工作台时先用 `studio_workspace_list` 核对机器名、端口及实例。依[多机操作指引](../skillto-ai-studio/references/workspace-targets.md)，每次 STASS MCP 增删改查及回读均带同一 `studio_target`。目标不明确或不可用时停止，不切回本机。

按 [官网 CLI](../skillto-ai-studio-cli/SKILL.md) 连接账号，用 `collect capabilities` 发现当前凭据可用的平台、分区和操作。微信按目录区分公众号、视频号。一般操作可用 `collect invoke` 并传入目录返回的操作名。

根据实际工具 schema 确定平台、操作、关键词或链接、时间范围、页数和结果上限。每页先取得云端报价，批次逐项给出估价和总计，在会话提示后直接执行，不强制确认或弹出预算页。分页只用官网返回的游标。返回的实际费用以官方回执为准。暂停后查询原 task ID，避免再次提交相同页。

用平台与外部字符串 ID 去重。保留采集时间、原文链接和实际覆盖范围。缺失指标以 null 保留。素材依官方可交付地址取回。输出规范化 JSON，保存到工作台时交给表格技能走 STASS MCP。官网未提供相应平台能力时标注当前缺项。

按[采集备选与恢复](../skillto-ai-studio-cli/references/cli.md#采集备选与恢复)由客户端 AI Agent 查询 `collect alternatives` 或本地 `collection_list_alternatives`，仅按顺序选已评审且实时可用的匿名线路。固定线路不换，含分页和恢复最多 3 条。未提交且预检明确无线路可换；已提交先查原任务与回执，终态失败、已结算、允许切换且预算充足才换。失败实扣计入预算，换线用新键从首页重新报价并去重。保留逐项状态、尝试、原回执、库存和排名，报告覆盖缺口。

## 目录、查询与覆盖

下载抖音公开作品时，在官网目录确认 `douyin.media` 后按 [CLI 下载流程](../skillto-ai-studio-cli/references/cli.md#下载抖音公开作品) 将 MP4 保存到本机。表格中的作品链接继续用于定位原帖。

检查 douyin、xhs、tiktok、twitter、bilibili、youtube、reddit 和 wechat 的 channel、article 两个分区。search、profile、posts、detail、comments 只执行当次目录返回的组合，分别报告缺项。查看 fields、required 及 capabilities.one_of，不猜测选项或把上游身份信息传给其他服务。

小红书详情传 note_id，视频笔记加 note_type=video。Reddit 详情和评论的 post_id 保留 t3_ 前缀，微信文章详情与评论用 HTTPS 链接，视频号详情可单独传 object_id。不要自行拼装跨平台的游标或登录参数。

抖音 profile 可传 profile_url、sec_uid、sec_user_id 或数字字符串 uid。search 用 keyword，可按 publish_time 的 0、1、7、180 和 sort_type 的 0、1、2 筛选。视频号 search 省略 username 时全站查找，传入时在号内搜索。以生产目录及实际结果为准。

复用 next_params 续页，每页先报价并展示，再在授权内执行和核账。作品按平台与字符串 ID 去重，按 create_time 降序排列。抖音置顶作品不计入判断已覆盖的普通作品数量。其他平台未确认顺序时翻至自然结束或标注部分覆盖。unknown、repeated_cursor、预算或页数不足不得声称全量。缺失播放量等字段保留 null，真实零值保留 0。官网采集不绑定额外浏览器档案，Scrapling 只补充事件资料。
