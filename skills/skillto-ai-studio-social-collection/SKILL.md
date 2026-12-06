---
name: skillto-ai-studio-social-collection
description: 通过 SkillTo.ai 官网采集抖音、小红书、B站、YouTube、TikTok、微信、X 和 Reddit 的公开内容，并整理为复刻或报表输入。
---

# 多平台采集

按 [官网 CLI](../skillto-ai-studio-cli/SKILL.md) 连接账号、发现平台和采集能力。平台 ID 为 douyin、xhs、bilibili、youtube、tiktok、wechat、twitter、reddit。微信按目录区分公众号、视频号。

根据实际工具 schema 确定平台、操作、关键词或链接、时间范围、页数和结果上限。每页先取得云端报价，批次逐项给出估价和总计，在会话提示后直接执行，不强制确认或弹出预算页。分页只用官网返回的游标。返回的实际费用以官方回执为准。暂停后查询原 task ID，避免再次提交相同页。

用平台与外部字符串 ID 去重。保留采集时间、原文链接和实际覆盖范围。缺失指标以 null 保留。素材依官方可交付地址取回。输出规范化 JSON，保存到工作台时交给表格技能走 STASS MCP。官网未提供相应平台能力时标注当前缺项。
