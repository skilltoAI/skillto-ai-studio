# CLI 使用与积分

使用 `node /path/to/skilltoai.mjs` 或 Windows 的同目录 `skilltoai.cmd` 运行。

```text
skilltoai auth login --no-wait --json
skilltoai auth resume
skilltoai auth status
skilltoai auth setup
skilltoai doctor
skilltoai tools:list --toolset drawing
skilltoai models list --args-json '{"type":"video"}'
skilltoai collect platforms
skilltoai collect capabilities --filter douyin.posts
skilltoai collect invoke --args-file collection.json --quote-only
skilltoai collect search --args-file search.json
skilltoai tools:call drawing_create_project --args-file drawing.json
skilltoai mcp stdio --toolset workflow
```

生产凭据为 SKILLTO_CREATOR_API_KEY，测试显式加 --env test 并使用 SKILLTO_WSL2_TEST_CREATOR_API_KEY 和 SKILLTO_WSL2_TEST_BASE_URL。现有凭据命令和生成专用脚本入口兼容。Windows 隐藏输入通过只读工具发现验证。为缩小可访问范围，stdio 选择实际需要的工具集，收费调用走 CLI。

## 工作台绑定

Windows 和 macOS 首次运行 `auth login --no-wait --json`。CLI 尝试打开默认浏览器，返回本次 `connect_url`、`verification_code` 和失效时间。把链接与验证码都显示在创作会话里，浏览器无法打开时可点链接继续。可用 `--no-open` 只获取链接。用户在官网登录或注册，核对验证码并确认绑定后，运行 `auth resume` 接续兑换，运行 `doctor` 验证调用权限。交互终端中直接运行 `auth login` 也可等待授权。

设备轮询凭据和完成绑定的 API Key 分开保存在本机系统凭据库。CLI 仅向官网传送本机 STASS 公开健康信息中的实例 UUID。独立安装 Skills 时可授权。已有环境变量优先。已有环境变量失效时先修正或移除它。手动创建访问[官网 API Key 管理](https://www.skillto.ai/account/creator/api-keys)，通过 Windows 终端 `auth setup` 或本机 `SKILLTO_CREATOR_API_KEY` 配置，切勿在聊天里粘贴。 `auth logout` 清理本机设备凭据与待绑定会话，云端撤销在 API Key 管理页完成。

## 会话内费用提示

在 Codex、Claude Code 内按以下顺序完成任务。报价与执行之间不弹网页、不要求用户额外确认。

1. 按 tools:list 的 schema 写请求，外层提供稳定的 idempotency_key。先运行 generate image|video|audio|text --args-file JOB.json --quote-only，或 billing batch-quote --args-file BATCH.json。批量文件包含 items，每项含 tool、request、idempotency_key。采集使用 collect detail 等命令加 --quote-only。
2. 在会话内逐项展示云端预估及合计，随后用同一参数和返回的 --batch UUID 发起执行。终端直接运行生成命令会先打印报价再执行。MCP stdio 首次调用只返回预估，宿主展示后传入 batch_uuid 自动继续。报价失效重新展示，禁止以本地金额替代。
3. 异步生成用 task watch TASK_ID 等待，最长 24 小时，中断后可用 task resume TASK_ID。用 billing receipt --args-json '{"batch_uuid":"..."}' 核对逐项实扣和总额并在同一会话告知用户。待结算和未知金额不得解释为免费。丢失响应时查询原批次，不创建新幂等键。
4. 先使用 `collect capabilities` 读取当前凭据已开放的操作。可用 `--filter` 按平台、分区和操作组成的名称筛选。用 `collect invoke` 时，在文件中传入目录返回的 `platform`、`operation` 和有值时的 `surface`，按该条目的 `fields` 和 `required` 填写 `params`，再附上稳定的 `idempotency_key`。既有 `collect posts` 等快捷命令也可继续使用。采集的每一页都必须报价。接口未开放、积分不足等情况明确说明，可提供[积分明细](https://www.skillto.ai/point-details)与[订阅](https://www.skillto.ai/pricing)链接。

## 按抖音账号列作品

先运行 `collect capabilities --filter douyin.posts`，确认当前凭据有此操作。用目录要求的抖音账号 `sec_user_id`，准备 `posts.json`。

```json
{
  "platform": "douyin",
  "params": { "sec_user_id": "MS4w_example", "count": 10, "max_cursor": "0" },
  "idempotency_key": "account-check-page-1"
}
```

运行 `collect posts --args-file posts.json --quote-only`，在会话展示云端报价，再用同一文件和 `--batch UUID` 提交。每页的 `count` 为 1–20，`cursor` 原样作为下一页的字符串 `max_cursor`，每页使用新报价和独立的稳定幂等键。按 `aweme_id` 去重，按 `create_time` 降序取所需数量。置顶作品可能早于本页普通作品，处理最近 X 条时应继续翻到覆盖 X 条普通作品或自然结束。只有成功响应中的 `cursor: null` 表示没有下一页。失败或游标重复时报告已完成的覆盖范围。缺失的收藏数保留为 `null`。

## 切换模型和线路

用 models list 发现已授权模型，生成时用 --model 指定前端模型 UUID。执行 routes list --args-json '{"frontend_model_id":"模型 UUID","capability":"video.generate"}' 查询匿名线路。采集用 routes list --args-json '{"collection_operation":"douyin.detail"}'。未指定线路默认由官网自动调度。指定 --route UUID 时，报价和执行都要携带相同参数。批量采集逐项传 route_uuid，MCP 生成使用 request.metadata.studio_route_uuid。切换后重新获取并展示报价。线路列表为空时仅支持自动调度。
