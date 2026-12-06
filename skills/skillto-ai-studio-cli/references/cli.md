# CLI 使用与积分

使用 `node /path/to/skilltoai.mjs` 或 Windows 的同目录 `skilltoai.cmd` 运行。

```text
skilltoai auth login
skilltoai auth status
skilltoai auth setup
skilltoai doctor
skilltoai tools:list --toolset drawing
skilltoai models list --args-json '{"type":"video"}'
skilltoai collect platforms
skilltoai collect search --args-file search.json
skilltoai tools:call drawing_create_project --args-file drawing.json
skilltoai mcp stdio --toolset workflow
```

生产凭据为 SKILLTO_CREATOR_API_KEY，测试显式加 --env test 并使用 SKILLTO_WSL2_TEST_CREATOR_API_KEY 和 SKILLTO_WSL2_TEST_BASE_URL。现有凭据命令和生成专用脚本入口兼容。Windows 隐藏输入通过只读工具发现验证。为缩小可访问范围，stdio 选择实际需要的工具集，收费调用走 CLI。

## 工作台绑定

使用 auth login 发起绑定。官网只核对设备验证码，凭据保存到 Windows 凭据库或 macOS 钥匙串。CLI 仅向官网传送本机 STASS 公开健康信息中的实例 UUID，不发送配对令牌或用户资料。独立技能可以不带工作台标识登录。已有环境变量优先，auth logout 只清理本机设备凭据，官网撤销见账号下的 API Key 管理。

## 会话内费用提示

在 Codex、Claude Code 内按以下顺序完成任务。报价与执行之间不弹网页、不要求用户额外确认。

1. 按 tools:list 的 schema 写请求，外层提供稳定的 idempotency_key。先运行 generate image|video|audio|text --args-file JOB.json --quote-only，或 billing batch-quote --args-file BATCH.json。批量文件包含 items，每项含 tool、request、idempotency_key。采集使用 collect detail 等命令加 --quote-only。
2. 在会话内逐项展示云端预估及合计，随后用同一参数和返回的 --batch UUID 发起执行。终端直接运行生成命令会先打印报价再执行。MCP stdio 首次调用只返回预估，宿主展示后传入 batch_uuid 自动继续。报价失效重新展示，禁止以本地金额替代。
3. 异步生成用 task watch TASK_ID 等待，最长 24 小时，中断后可用 task resume TASK_ID。用 billing receipt --args-json '{"batch_uuid":"..."}' 核对逐项实扣和总额并在同一会话告知用户。待结算和未知金额不得解释为免费。丢失响应时查询原批次，不创建新幂等键。
4. 先使用 collect capabilities 读取已开放操作。采集请求传 platform、params、idempotency_key，微信另传 surface 为 article 或 channel。采集的每一页都必须报价。接口未开放、积分不足等情况明确说明，可提供[积分明细](https://www.skillto.ai/point-details)与[订阅](https://www.skillto.ai/pricing)链接，不自动打开购买页。

## 切换模型和线路

用 models list 发现已授权模型，生成时用 --model 指定前端模型 UUID。执行 routes list --args-json '{"frontend_model_id":"模型 UUID","capability":"video.generate"}' 查询匿名线路。采集用 routes list --args-json '{"collection_operation":"douyin.detail"}'。未指定线路默认由官网自动调度。指定 --route UUID 时，报价和执行都要携带相同参数。批量采集逐项传 route_uuid，MCP 生成使用 request.metadata.studio_route_uuid。切换后重新获取并展示报价。线路列表为空时仅支持自动调度。
