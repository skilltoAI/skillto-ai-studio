# 连接 SkillTo.ai 与恢复制作

## 从项目到下单

视频模型必须明确支持 720p。报价与提交使用同一份已核对的 720p 参数，换模型和重试也逐次校验。禁止用默认档或 1080p。已有任务仍可查询与取回。核验返回素材，若分辨率不符，停止复用并核对原回执，不自动重下单。

1. 在本机整理项目、分镜和可复用素材。首次需要云服务时，先按[生成 CLI](../../skillto-ai-studio-cli/references/cli.md)执行 credential:status。已配好就执行 doctor、tools:list 和 generation_list_models。配置状态仅表示本机发现凭据。
2. 缺少凭据时用 auth login 打开 SkillTo.ai 个人工作台绑定页。用户在官网通过 Google 或邮箱登录并核对验证码，CLI 安全取回凭据。已有 Creator Key 用户可使用环境变量，禁止在聊天或日志粘贴密钥。
3. 用实际请求估价，列出每项数量、预计积分、尚无法估价的依赖和可复用项。用户在[积分明细](https://www.skillto.ai/point-details)查看余额。够用就直接继续。积分不足可在同页点充值，或到[定价](https://www.skillto.ai/pricing)选择可购买的会员档位和周期。由用户核对订单、续费条件和金额，确认并在托管收银台支付。取消时保留工程。在[账户](https://www.skillto.ai/account)和积分明细核实权益、入账与扣费。支付处理中先查原订单，避免重复购买。
4. 恢复原项目时先查询批次和余额。新增收费操作从云端重新报价，在会话中提示后继续。

## 每项媒体的可恢复调用

用生成 CLI 读取 tools:list 和 generation_list_models 的当前返回值，按[媒体约定](../../skillto-ai-studio-cli/references/api-contract.md)组织输入。镜头清单中的每个生成项各写一个私有 JSON。以下值按真实模型替换，幂等键每个新操作生成一次 UUID，重试沿用。index 从 0 开始选取多个结果之一。

```json
{
  "type": "video",
  "idempotency_key": "<本次操作 UUID>",
  "index": 0,
  "request": {
    "frontend_model_id": "<FMS UUID>",
    "capability": "<模型声明的能力>",
    "prompt_text": "<动作、运镜、对白、节拍>",
    "connected_inputs": {"text_inputs":[],"image_inputs":[],"video_inputs":[],"audio_inputs":[]},
    "generation_options": {"resolution": "720p"}
  }
}
```

以脚本绝对路径替换 MATERIAL。支持 image、video、audio。测试时每条命令显式加 --env test，使用生成技能的独立测试变量。生产默认使用 production。

```sh
node MATERIAL quote shot01.json
node MATERIAL submit shot01.json
node MATERIAL status shot01.json
node MATERIAL collect shot01.json
```

- 将 quote 返回的 batch_uuid 写入镜头清单并保留原幂等键，在创作会话中展示云端预估后直接运行 submit。完成后查询原批次回执并告知实扣。
- queued、submitted、running 时逐步拉长间隔持续 status 至终态。succeeded 或 partial_succeeded 时按返回的可用序号 collect，记录路径和 MIME，ffprobe 检查后按实际格式复制到工程 assets。已有文件先验证复用。下载失败时查原任务，避免重新付费。需要取消时，经授权用 generation_cancel_task 和原 task_id，然后查终态。
- 401 检查 Key，403 核对模块和模型权限。insufficient_points 时按上方流程补足。失败或超时先查 generation_get_task 返回的 error 与 point，按平台结算结果记录。对已终止且确需重新生成的任务重新估价，分配新操作键。不要在反馈里粘贴签名 URL。
- 依赖上个镜头时，把已确认的输出按下一模型的引用规则绑定，必要时经工作流技能上传。每次修改参考顺序同步调整提示词中的引用。
