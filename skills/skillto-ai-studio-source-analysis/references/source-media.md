# 短视频原片与独立音轨获取

适用于已获授权保存的指定作品。先解析短链，按平台和作品 ID 去重，核对规范作品页、标题、作者和完整时长。按本次交付选择完整音画、仅画面、完整源音轨或指定区间。既有本地原件、拉片和工作台素材能覆盖任务时优先复用。

## 选取下载路径

1. **已有文件先验轨。** 对用户给到的 MP4、浏览器扩展的下载和工作台的 ready 结果运行下方 `ffprobe`。播放器使用分轨时，CocoCut 或猫抓可能只保存了视频轨。保留可用画面，继续找同一作品的独立音轨。文件名、MP4 扩展名和下载进度无法证明音轨存在。
2. **只取抖音音频。** 从已授权的官网详情或媒体结果核对作品 ID 和独立音轨，按[采集备选与恢复](../../skillto-ai-studio-cli/references/cli.md#采集备选与恢复)执行。以本次官网能力目录为准。未提供独立音轨时，依下文授权范围核对同一作品实际播放的 HTTPS 原声轨，禁止要求客户配置或直连上游。背景音乐、推荐视频和预加载作品均不可充当原声。
3. **取完整音画。** 发现配对 STASS 的 `breakdown_action` 后，按 [拉片技能](../../skillto-ai-studio-workbench/SKILL.md) 用 `download` 提交核对过的作品页，轮询 `get`，并按需检查官网 CLI 的 `douyin.media`。官网报价、回读原任务和结算沿用 CLI 约定。若没有合并 MP4、服务端解析失败或结果缺轨，移到同一已授权浏览器档案，用 Studio 猫抓检查实际播放请求，优先选匹配作品的 MP4、独立音轨或完整 HLS/DASH 清单。单独的清单或分片不能作为成品。猫抓片段窗口不支持的清单，交给已装且获授权的 `yt-dlp` 或 FFmpeg 处理。
4. **浏览器发现。** 有当前授权且用户指定 Scrapling 时，用其 `doctor` 检查依赖，先静态检查，再动态渲染。空白响应、超时或无匹配候选仅表示该次发现未取得媒体。普通浏览器能播放时仍可走同一授权档案的猫抓路线。小红书同样按实际作品媒体与会话判断，抖音的详情字段不作为小红书接口契约。

官网返回无可下载的 MP4、作品关闭站内保存按钮、公开播放音轨可达是三个独立状态。只有在保存已获授权，且确认为同一作品正常播放返回、可直接读取的媒体时，才取该轨。遇到 DRM、登录或访问拒绝、验证码、地域或频率限制，沿用平台和授权会话的处理规则。需要用户恢复访问时记录阻塞，继续其他作品。沿用平台采集技能的档案选择及受限账号规则。

媒体地址短期有效。下载请求只发送所需的普通来源头，核对 HTTPS CDN、重定向目的地、文件大小及媒体类型，API Key 只用于对应详情 API。地址到期时从原渠道和作品重新确认，记录实际回执。任务记录保存稳定作品链接、路线、采集时间、轨道情况和文件校验信息，临时签名 URL、Cookie 和凭据留在授权运行环境。

## FFmpeg 验轨、截取和合并

以下以同一作品的本地文件为输入。先验证源文件实际包含任务所需的轨道。

```powershell
ffprobe -v error -show_entries stream=index,codec_type,codec_name,start_time,duration:format=duration,size -of json 'source.mp4'
# 一份完整音轨供全片 ASR，保留原文件
ffmpeg -hide_banner -nostdin -n -i 'source-audio.m4a' -map 0:a:0 -c:a pcm_s16le 'source-audio.wav'
# 只要前 20 秒，输入也可替换成含音轨的 MP4
ffmpeg -hide_banner -nostdin -n -i 'source-audio.m4a' -map 0:a:0 -t 20 -c:a pcm_s16le 'opening-00-20.wav'
# 两轨同一作品、同一范围且时间基准已核对，并且编码适配 MP4
ffmpeg -hide_banner -nostdin -n -i 'source-video.mp4' -i 'source-audio.m4a' -map 0:v:0 -map 1:a:0 -c copy 'source-av.mp4'
ffprobe -v error -show_entries stream=codec_type,codec_name,start_time,duration:format=duration,size -of json 'opening-00-20.wav'
```

非零起点时在输入后用 `-ss <起点>`，`-t` 取区间长度。短于目标区间时交付实际长度并说明；完整 ASR 使用完整源音轨。合并前验证两轨覆盖和起始时间，合并后听看开头、中段与结尾的同步。发生漂移或缺段时保留原件、追查来源。验收以目标文件非空、严格映射的轨道可解码、时长及可回看片段为准。

工作台业务读写使用已配对 MCP。成功获取的文件经 `studio_media_action` 上传，再经目标模块保存引用并回读。记录整片、画面、完整音轨、片段各自的覆盖范围。只有片段或只有画面时，按实标注证据缺口，不能以此锁定完整 V0。
