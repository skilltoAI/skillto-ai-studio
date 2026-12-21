---
name: skillto-ai-studio-private-ai
description: 在 Studio 私域运营中管理 AI资产商品和课程知识库两张表，维护短视频台词、唤醒词、还价话术、促销、商品交付清单、发布日期和商品链接。通过 skillto-int-skill-product 的私域运营合同和已配对的 STASS MCP 读写，获明确授权后上传公开海报。
---

# 私域 AI

从 [Studio](../skillto-ai-studio/SKILL.md) 进入。先加载宿主实际安装的 `skillto-int-skill-product` 及其 `references/private-operations.md`。该技能提供商品字段和工具合同。使用本技能目录的 [operations.py](scripts/operations.py) 解析该合同并绑定实际工具。缺少依赖时说明缺项，不能切换工作台或改写本地业务文件。

## 操作两张表

用已安装 Studio 运行时 Python 3.11+，传实际的程序客户端、当前已配对的宿主配置、INT 技能目录和 UTF-8 JSON 请求。资料和请求文件放在授权工作目录。收到 STASP 或 STASR 编号时先通过当前实例的 `stass_resolve` 核验对象。

```text
python -B -X utf8 scripts/operations.py --int-skill <INT技能目录> --client <程序目录/client.py> --profile <配对配置> --request <请求.json>
```

脚本通过配对连接发现并调用 `table_workspace`、`table_define`、`table_query`、`table_save_row`。限定知识库「私域运营」中的同名项目。先执行 `{"table":"products","action":"schema"}` 或 `{"table":"courses","action":"schema"}`。使用回读的 tableId、rowId。课程表维护索引，不修改外部文档正文。

- `list` 列行，`get` 按 rowId 读取。商品链接可重复，不能用商品名确定唯一推广记录。
- 明确授权表格变更后增加 `--write`。用 `init` 创建缺失层级及表，兼容已有七列或八列，保留旧字段并按顺序补足九列。表改名用 `rename` 和 newName，改名后用 name 指定原表当前名称，导航按标准名称定位。删除表用 `drop`，非空表仅在用户明确确认级联删除后传 cascade=true。改名和删除均要求 tableId。
- 新建用 `create`、tableId 和 fields，编辑用 `update`、tableId、rowId 和仅本次改动的 fields。删除用 `delete`、tableId 和 rowId。所有写入都要回读，冲突或状态未知时停止，先回查再决定。表格操作不修改官网商品、优惠券或发布状态。
- 商品字段依次为 short_video_title、short_video_script、poster_url、promotion、short_video_publish_date、deliverables、product_url、wake_word、bargaining_response。deliverables 用字符串数组，表里一行一项。唤醒词和还价话术支持多行文本。日期使用 YYYY-MM-DD。先核验正式商品和促销依据，未知值不编造。课程字段为 course_title、knowledge_base_url 和 notes。

## 海报

先核验图片及公开使用授权。只在用户明确允许上传至生产公网时，传 `{"table":"products","action":"upload-poster","file":"<授权图片路径>"}`、`--publish-image` 及 `--cli <已安装官网CLI的scripts/skilltoai.mjs>`。此操作不需工作台参数。发现并仅调用 `asset_upload_resource`，拒绝收费或要求报价的请求。4 MiB 以上按 INT 合同分块，先回读已有回执，禁止盲目重传。核验无认证、不重定向的官网图片及摘要后，单独用 `update` 写入 poster_url。上传不替换商品封面。不要输出凭据、签名链接或受限正文。
