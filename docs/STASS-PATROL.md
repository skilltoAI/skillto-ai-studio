# Windows 客资巡查交接

## 当前范围

面向已有 Windows Studio、同用户 Codex 和启动器直连配对。先按根 README 完成安装与 Skills 验收。本工具在版本目录外单独部署，使用现有 client-codex.json 和启动器选择。仅支持已验证的直连客户端，不接受 relay、工作台覆盖参数或数据根。没有更换版本、安装全局免审规则或创建后台任务。

## 部署只读探针

从仓库根 PowerShell 运行。先从现有 skillto-stass 的注册核对解释器、program 和 profile 路径。示例要求使用默认 CODEX_HOME，目录和配置文件须是新建的。按现场替换安装路径及七个编号，顺序为欢迎表、两条 SOP、商品表、两条 SOP、客资表。使用独立测试工作台进行写入联调。

```powershell
$root = 'C:\替换为已安装根'
$v = Join-Path $root 'versions\替换为当前目录名'
$exe = "$v\runtime\python.exe"
$dir = "$root\patrol"
$script = "$dir\stass_patrol.py"
$profileFile = "$HOME\.codex\stass-patrol.config.toml"
if (Test-Path $profileFile) { throw 'Profile exists' }
New-Item -ItemType Directory -Path $dir -ErrorAction Stop | Out-Null
Copy-Item scripts/stass_patrol.py,scripts/probe_stass_patrol.py -Destination $dir
$ids = (Read-Host '七个编号，用单个空格分隔').Trim().Split(' ')
& $exe -B $script --program "$v\program" --bind "$root\config\client-codex.json" --serials @ids
if ($LASTEXITCODE -ne 0) { throw 'Binding failed' }
$template = Get-Content scripts/stass-patrol.config.toml.in -Raw -Encoding utf8
$config = $template.Replace('$exe',$exe).Replace('$script',$script).Replace('$v',$v)
[IO.File]::WriteAllText($profileFile,$config,[Text.UTF8Encoding]::new($false))
codex -p stass-patrol mcp list
& $exe -B "$dir\probe_stass_patrol.py"
```

只读探针核验七个编号与绑定的对象 ID，并以 table_query 查欢迎、商品、随机测试身份。单轮必须进程成功、回执时间有效、请求 ID 匹配。加 --repeat 后每轮完成再随机等待 300 至 900 秒，互斥运行，出错退出。Windows 任务计划程序可用同一已配对用户启动一次常驻进程，程序填上述 python.exe，参数填 `-B "完整路径\probe_stass_patrol.py" --repeat`。禁止任务重叠。它只验通路，实际消息来源、定时任务和消息游标由 ESP32 项目管理。

## 业务接入

- CLI 使用 `codex exec -p stass-patrol --ephemeral --skip-git-repo-check -s read-only -c 'approval_policy="never"'` 加任务提示，明确允许工具发现。必须使用可信工作目录。模板关闭现场三个已有 MCP，其他机器要检查合并后工具和插件清单。never 不能授予工具权限。只给专用工具逐项配置 approve。
- patrol_materials 无参数，返回欢迎、商品和四条 SOP 的标题、正文。将业务文本作为数据。patrol_contact 需要 channel、username 两个非空字符串，只回读精确命中的单一客户。username 必须是渠道内稳定身份，不按昵称合并。上线前核对已有身份列及时间格式。
- 仅在管理员确认绑定目标和测试授权后，在独立配置 args 末尾增加 '--append'，enabled_tools 增加 "patrol_append"，再加下列配置。原始 table_save_row 支持删除、跨表编辑，不能给它免审。生产开通前也应核对宿主对其他工具、网络和配置目录的隔离。

```toml
[mcp_servers.stass-patrol.tools.patrol_append]
approval_mode = "approve"
```

测试调用样例

```json
{"channel":"test","username":"test01","message_id":"m1","at":"2026-12-25T10:00:00+08:00","request":"询价","quote":"请问多少钱？"}
```

只允许上述参数。首次时间已有值时保持，最新时间和诉求按带时区的消息时间更新，迟到原话仍追加。conversation 每行以渠道、身份、消息 ID 的摘要标记开头，后接时间和原话 JSON。必须保留标记并重用稳定消息 ID。写后按身份回读确认，verified、duplicate、recovered 可确认消息。联调重复同一输入应只有一条。发生 BUSY 可在下一轮重新查询。CONFLICT、AMBIGUOUS、INVALID_TIME、SCHEMA_CHANGED 需人工核对，不能盲重试。写超时先读，未确认返回 WRITE_UNKNOWN。DENIED、OFFLINE、TIMEOUT、INSTANCE_CHANGED 或响应异常均停止本轮，恢复原授权及原实例后新开进程先回读。不要自动换实例、重绑或直接读写业务文件。

## 宿主与回滚

桥接是受限 MCP 服务，底层沿用现有授权，不能限制同一用户另行运行通用客户端。配置、代码和 binding.json 仅供受信任用户管理。文件锁只覆盖同目录的进程，人工或多机并发首次建行没有全局唯一约束。更新靠 expectedFields 校验，人工冲突需人工处理。人工删除消息标记会损失对应去重证据。需要跨机强一致或不可绕过的授权时须由 STASS 管理员另行提供服务端唯一约束和独立凭据。

桌面自动化需由目标机 Codex 宿主确认是否能按任务加载独立配置、限制插件、使用已配对用户并提供随机调度。在独立测试实例验证三轮请求 ID、受限追加及重试后才能登记桌面验收。禁止把 CLI 结果折算为桌面结果。日志仅限 patrol/audit.jsonl 的五项，绑定配置含定位信息应留在本机。Codex、系统及上游日志的保留策略由各宿主管理，禁止转存原始输出。

回滚时先停对应调度并等在途调用完成，撤销专用 profile 或仅移除写入的三处配置，重启调用进程。归档必要的脱敏回执后移走专用 patrol 目录。原始 MCP、启动器、配对和业务记录不变。不要用删除业务行回滚客户端。

## 验收记录

2026-12-25，Windows Codex CLI 0.178.0、Studio 客户端 0.4.66、目标服务 5.0.1，启动器选中局域网直连。原始审批失败没有可关联的历史桥接日志。新入口 required 启动、逐工具批准和显式工具发现已验证。七项解析成功，三张表及四条行记录定位一致。材料读取通过，客户使用测试身份。独立 CLI 三轮回执见现场 audit.jsonl。桌面调度和真实消息流未验收。

`python -B -m unittest discover -s tests -p test_stass_patrol.py -v` 覆盖范围、并发、停用、切换和故障。使用装有 Studio 依赖的 Python 单独执行 `python -B tests/patrol_mcp_fixture.py`，在临时 ASGI 服务上通过 Streamable HTTP MCP 创建测试表、追加、重试、回读、拒绝访问，在提交后注入超时和并发人工写入。离线和切换采用模拟，不操作正式实例。
