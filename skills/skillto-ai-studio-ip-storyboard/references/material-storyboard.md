# 分镜&素材表 JSON 契约

通过已配对的 STASS MCP 操作。「视频制作 → 分镜&素材迭代 → 分镜&素材表」按稿件共用一套分镜版本。版本标记来源文案，页面一次编辑一张表。

## 版本

对 `rewrite_action` 传 `{"arguments":{"action":"get_material_storyboard","id":"稿件 ID"}}`。结果含 `revision`、`activeVersionId` 及 `versions`。每版含 `id`、`label`、`sourceTranscriptVersionId` 和 `tableId`。新稿可先通过 `rewrite_action` 的 `list` 获取稿件、来源文案，或通过 `stass_resolve` 按序列号定位。

以下动作均带 `id` 与刚回读的 `expectedRevision`。冲突时回读，核对新版本后再提交。

| action | 额外参数 |
| --- | --- |
| `prepare_material_storyboard` | 采用存量关联并补缺失字段 |
| `create_material_storyboard_version` | 复制当前版或指定 `baseVersionId`，沿用来源文案。创建空表传 `blank:true`、`sourceTranscriptVersionId`、`knowledgeBaseId`、`projectId`，来源缺省为当前文案。可传 `label` |
| `select_material_storyboard_version` | `versionId` |
| `rename_material_storyboard_version` | `versionId`、`label` |
| `delete_material_storyboard_version` | 用户确认后传 `versionId`、`confirm:true`，解除关联，原表仍可在表格模块打开 |

## 字段及记录

`table_define` 接收 `tableId` 并读取字段。提交完整 `fields` 定义数组可增加业务列，保留原字段。定义格式为 `{name,label,type,options?,optionLabels?,strictOptions?,defaultVisible?}`。编号稳定，显示名称可翻译。字段顺序及评分列位置遵循通用表格契约。

| 字段 | 类型与用法 |
| --- | --- |
| `shot`、`speech` | 文本，镜号及分镜口播稿 |
| `startTime`、`endTime` | 数字，秒。用 SRT 或音频确定，估算时在说明中标明 |
| `visualMode` | 四项单选，见下表 |
| `aRollMedia`、`bRollMedia` | `media_list`，有序唯一的行内素材 ID 数组 |
| `aRollDescription`、`bRollDescription` | 文本，口播构图及辅助画面的使用计划 |
| `bRollTypes` | 多选，保存稳定编号数组 |
| `materialSourceNote`、`materialGap` | 文本，出处、核验情况及待办 |
| `motionDesign`、`transitionIn`、`screenText` | 文本，镜内动画、从上一镜入场的过渡、屏幕花字 |
| `userFeedback` | 人工修改意见，多行文本 |
| `rating.score`、`rating.note` | 通用表格评分及说明。0.5–5 半星步进，null 表示未评分 |

画面选型保存完整选项文字。

| 画面选型 |
| --- |
| 纯A-roll IP口播视频 |
| A-roll IP口播视频+B-roll素材的motion动画 |
| 纯B-roll分镜 |
| 多B-roll视频+motion |

| 编号 | 一级分类 | 英文 | 用途 |
| --- | --- | --- | --- |
| 01 | 事件/品牌视频素材 | | 与口播相关的品牌或产品事件视频 |
| 02 | 事件/品牌图片素材 | | 与口播相关的品牌或产品事件截图、照片 |
| 03 | 软件操作演示 | Screencast | 软件、网页、手机、命令行操作 |
| 04 | 产品展示 | Product Showcase | AI 工具、功能界面、产品细节与演示 |
| 05 | 截图与证据 | Evidence | 新闻、论文、网页、聊天记录、官方文档 |
| 06 | 案例展示 | Case Study | 成功、失败案例，学员作品和实际成果 |
| 07 | 对比展示 | Comparison | 前后、优劣、多模型对比 |
| 08 | 信息图 | Infographic | 知识结构、步骤拆解、知识地图，可规划 image-gen 或 Motion 实现 |
| 09 | 数据可视化 | Data Visualization | 柱状图、折线图、饼图及动态数据 |
| 10 | 动效图形 | Motion Graphics | 图形运动、元素组合、图标动画 |
| 11 | 原理动画 | Explainer Animation | 原理、运行机制、抽象概念演示 |
| 12 | 3D 可视化 | 3D Visualization | 三维模型、空间结构、粒子、爆炸分解 |
| 13 | 文字卡片 | Text Cards | 枚举、金句、标题、定义、公式、知识总结 |
| 14 | 视觉隐喻 | Visual Metaphor | 用具象事物解释抽象知识 |

以下对象可传给 `table_save_row`。

```json
{
  "action": "create",
  "tableId": "<tableId>",
  "fields": {
    "shot": "S003",
    "startTime": 5.2,
    "endTime": 8.6,
    "speech": "同一个提示词，两个模型给出的结果不同。",
    "visualMode": "A-roll IP口播视频+B-roll素材的motion动画",
    "aRollMedia": ["clip"],
    "bRollTypes": ["07", "05"],
    "bRollMedia": ["screen"],
    "transitionIn": "IP 人物缩小后向左移动"
  },
  "media": [
    {"id": "clip", "type": "video", "src": "<studio_media_action 返回的 URL>"},
    {"id": "screen", "type": "image", "src": "<studio_media_action 返回的 URL>", "sourceUrl": "https://example.com/evidence"}
  ]
}
```

- 用 `studio_media_action` 上传已有授权文件并引用托管 URL。媒体记录支持 `label`、`poster` 和 `sourceUrl`。
- `table_query` 传 `tableId` 查询。筛选 B-roll 类型用 `{"field":"bRollTypes","operator":"has","value":"07"}`。
- 更新用 `action:"update"`、`rowId`、需要修改的 `fields` 及对应 `expectedFields`。涉及 `media` 时传完整媒体数组及原值 `expectedMedia`。移除素材前更新引用列表。
- 用户确认删除行后使用 `action:"delete"` 与 `rowId`。历史由工作台保存。
- 仅在明确转录用户评分时用 `table_review`，并保留已有人工意见，写入后回读。生成分镜时保留人工字段及审阅记录。
