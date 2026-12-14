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
| `set_material_storyboard_video` | 传 `versionId`、`mediaId`，引用通过 `studio_media_action` 上传的视频。空字符串清除关联。回读版本的 `finalVideoUrl`。复制或新建版本时独立上传成片。 |

## 最终完整视频浮窗

网页入口为「视频制作 → 分镜&素材迭代 → 选择分镜版本 → 右下角播放图标 → 上传成片」。空版本默认折叠。点击分镜行可按成片时间定位播放。

Claude Code 可按工具名后缀查找 `studio_media_action` 与 `rewrite_action`。宿主会为名称加服务器前缀。`set_material_storyboard_video` 是 `rewrite_action` 的业务动作。以下 JSON 为 MCP 外层参数。

1. 从链接取 `manuscript`。只有 `table` 或行编号时，先取表 ID（编号经 `stass_resolve` 获取 `location.tableId`），用 `rewrite_action` 传 `{"arguments":{"action":"list"}}`，按 `manuscripts[].materialStoryboard.versions[].tableId` 反查稿件。只在本地筛选返回结果，避免回显整库。若指定版本与链接相冲突，先核对目标。
2. 调用 `rewrite_action` 传 `{"arguments":{"action":"get_material_storyboard","id":"稿件ID"}}`。按表 ID 或指定版本标签匹配唯一版本，记录其 `id`、`tableId`、`finalVideoUrl` 和分镜板的 `revision`。查看任务到此结束。只在用户明确指定当前版本时用 `activeVersionId`。
3. 已有托管视频时通过 `studio_media_action` 的 `stat` 核验 `mediaId`、完成状态和视频 MIME。上传用户选定的本地视频时，优先用已配对桥接程序同目录的 `client.py` 调用 MCP，解释器和配置文件从本宿主已注册的桥接命令获取。命令为 `python -B client.py upload-media --profile PROFILE --file VIDEO`，替换为各自绝对路径。也可用 `studio_media_action` 依次调用 `begin_upload`（filename、size、sha256）、`upload_chunk`（uploadId、offset、base64，每块按 chunkBytes 上限）、`finish_upload`（uploadId）。已完成则复用。取回执的 `mediaId` 和 `url`，勿在对话中输出凭据或媒体字节。
4. 绑定前回读版本，确认修订、表及原成片一致。下例中的 7 替换为实读整数，版本 ID 严格取自上一步匹配的分镜版本。

```json
{"arguments":{"action":"set_material_storyboard_video","id":"稿件ID","versionId":"分镜版本ID","expectedRevision":7,"mediaId":"上传回执中的媒体ID"}}
```

5. 重新执行 `get_material_storyboard`，校验同版本的 `finalVideoUrl` 等于上传回执 URL。报告稿件、分镜版本、表链接及校验结果。修订冲突先读差异，保留上传回执。仅在用户明确要求解除关联时传空字符串。此流程只写版本关联，保留行素材和其他版本。

网页同源 API 为 `POST /STASS/api/v1/media` 和 `POST /STASS/api/v1/rewrites`，请求体为上述 `arguments` 内层对象。子技能通过已配对 MCP 执行。若工具列表缺项，先检查 Claude 的 MCP 连接、工作区信任和客户端权限。

## 交付契约

以 [fields.json](fields.json) 的完整有序数组作为 `table_define` 的 `fields`。字段用途见[技能正文](../SKILL.md)。每次新建、复制、接管旧版本后先用 `table_query` 核对目标 `tableId`、来源文案版本、已有字段与全部行。服务端空表初始列可能不同，空表在创建首行前套用数组。已有 13 列的表只更新目标行。以最终回读的 13 个字段名、标签、类型、顺序及行内容为验收依据。

| 字段名 | 写入约定 |
| --- | --- |
| `shot`、`userFeedback` | 按镜号定位，写入用行 ID。直接编辑的人工意见保留换行。 |
| `speech`、`bRollSpeech` | 分别保存主讲稿和案例对白。IP 画外音配软件演示时仅填主讲稿，案例原声单独播放时仅填案例对白。 |
| `video`、`aRollAudio`、`bRollVideo`、`bRollAudio` | 各填一个可播放的托管 URL。用 `studio_media_action` 上传获授权的现有文件。独立音轨可单独使用。 |
| `bRollStCompZip` | URL 用通用表格的 `text` 保存，整格只写一条 HTTP(S) ZIP 直链。核对包校验结果、版本、渲染视频和下载摘要。修改工程后重新渲染、验证，按同一行更新第 7、9 列。 |
| `aRollTimecode`、`bRollTimecode` | 两条轨道用同一个镜内零点，均按下方格式写入多行文本。 |
| `bRollVideos`、`bRollImages` | 各为 `media_list`，值为有序、唯一的本行媒体 ID 数组。分别只引用 `video` 和 `image`，逐个核对类型、可用性和引用顺序。源素材与渲染成片分别绑定。 |

### 写入前与回读后校验

从当前技能目录运行以下命令，使用 Python 3 标准库。仅处理临时 JSON，工作台读写仍走 STASS MCP。

1. 新建行按字段清单逐键构造，空列表填 `[]`，其他空值填 `""`。完整表和导出保持清单列序，禁止把旧行直接复制进新行。需要从旧版制作新表时用 `blank:true`，按镜号映射后写入。存量行只提交变动项，禁止用空值补写未修改的格子。
2. 将待提交的 `table_define` 完整定义参数或 `table_save_row` 新建、更新参数保存为 `writes.json`，可用数组批量检查。运行 `python -X utf8 scripts/check_fields.py write writes.json`。仅提交校验通过的原参数。多列、缺列、重复键、旧键、定义顺序错误均须修正。局部更新允许字段子集。
3. 无过滤回读 `table_query` 完整结果保存为 `after.json`，运行 `python -X utf8 scripts/check_fields.py read after.json`。存量表追加 `--before before.json`，使用写入前同表完整快照。只容许同一旧行未变的历史键及原来就未填的空格。历史键数单独报告，不视作已清除。禁止删除重建旧行来消除历史键。
4. 旧表的显示选择可能缓存旧列，通用界面也可能从行数据补列。具备界面核验条件时核对刷新后的 13 个业务表头。显示异常时用“显示字段 → 恢复默认”，再逐列核对，避免“全选”带出历史键。无法核验时说明界面未验证。

### 时码

使用 `HH:MM:SS.mmm`，入点包含、出点排除。每段按“视频或音频、镜内、画面、声音”的顺序逐行填，时间之间用 `–`，各段之间空一行。源入出点相对各自文件起点，镜内区间相对当前镜头起点。源与镜内区间等长，正常速度播放。音视频时长不同或独立指定位置时分段写。仅包含音频的段省略画面行。画面支持全屏、全屏覆盖、画中画、叠加。声音支持原声、静音、独立音频，必要时可追加增益如 `-6 dB`。同轨独立音频优先，同期声优先须明确选“原声”并省略备用音频的播放段。

主视频复用长片的第三段，镜内时长 2.040 秒：

```text
视频 00:00:05.480–00:00:07.520
镜内 00:00:00.000–00:00:02.040
画面 全屏
声音 原声
```

同镜 B-roll 的两次画面插入，主音轨连续播放：

```text
视频 00:00:00.000–00:00:00.500
镜内 00:00:00.200–00:00:00.700
画面 全屏覆盖
声音 静音

视频 00:00:01.000–00:00:01.600
镜内 00:00:01.100–00:00:01.700
画面 全屏覆盖
声音 静音
```

仅有主讲旁白时，A-roll 时码示例：

```text
音频 00:00:00.000–00:00:04.350
镜内 00:00:00.000–00:00:04.350
声音 独立音频
```

独立文件默认从零用至实测片尾。优先使用逐字时间戳、SRT 和原片切点，按各轨时长校验越界、重叠及静音。只有规划时长时单独写 `估算 00:00:03.000`，后续绑定成片时替换为实测段。空轨留空。

### 迁移及回读

1. 仅对指定的存量表执行结构收敛。保存完整定义、行字段、媒体、评分、标签和行 ID 快照。先在副本核对每列映射。常规改单镜时保留其他自定义列。
2. 优先采用已确认的台词、主画面与原声选择。合并旧人工意见列时逐行保留唯一的非空原文。原 `aRollMedia` 中有多个候选时以已选主视频为准，保留原媒体记录。按对白用途迁移误放的试听音频，核对时码。避免给案例对白重复铺主讲音轨。
3. 从选用的 B-roll 成片对应的 `sourceUrl` 或工程记录提取已验证的 ZIP。按类型拆分 `bRollMedia` 并合并已有图片及工程所用的源素材，按使用顺序去重。保留来源和未选用的原始媒体关联。旧的通用时码按轨道及源文件还原。无法确定的选用关系在交付时列明。
4. 映射和备份验证后一次应用完整 13 列定义，禁止混入新旧字段的并集。调用 `table_save_row`，传 `action: "update"`、`tableId`、`rowId`、仅含变更项的 `fields` 和同键旧值 `expectedFields`。更改媒体时同时传合并后的完整 `media` 和原 `expectedMedia`。保留旧字段快照和版本关联。遇到冲突重新读取、核对后续写。
5. 回读表定义、每行台词、时码、媒体及意见，核对版本、行数、顺序、评分和链接可用性。报告表链接、未绑定的镜号、估算时长及依据。仅在明确转录用户评分时使用 `table_review`。删除行须用户确认。

新建行示例。调用前将示例 ID、URL 替换为服务返回值。

```json
{
  "action": "create",
  "tableId": "<tableId>",
  "fields": {
    "shot": "S01",
    "userFeedback": "",
    "speech": "先听这一段。",
    "bRollSpeech": "",
    "video": "",
    "aRollAudio": "/STASS/api/v1/media/<audioId>",
    "bRollVideo": "/STASS/api/v1/media/<renderId>",
    "bRollAudio": "",
    "bRollStCompZip": "",
    "aRollTimecode": "音频 00:00:00.000–00:00:01.500\n镜内 00:00:00.000–00:00:01.500\n声音 独立音频",
    "bRollTimecode": "视频 00:00:00.000–00:00:01.500\n镜内 00:00:00.000–00:00:01.500\n画面 全屏覆盖\n声音 静音",
    "bRollVideos": ["demo"],
    "bRollImages": ["frame"]
  },
  "media": [
    {"id": "demo", "type": "video", "src": "/STASS/api/v1/media/<clipId>"},
    {"id": "frame", "type": "image", "src": "/STASS/api/v1/media/<imageId>"}
  ]
}
```
