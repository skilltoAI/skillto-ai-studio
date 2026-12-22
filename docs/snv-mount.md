# SNV 与 Studio 工作台挂载 v1

Windows 服务在安装根的 `config/snv-mount.json` 原子发布本用户私有 UTF-8 JSON。默认路径为 `%LOCALAPPDATA%\skillto.ai\Studio\config\snv-mount.json`。macOS 测试版路径为 `~/Library/Application Support/Skillto.ai/Studio/config/snv-mount.json`。自定义安装由发现方传入实际安装根。随服务启动轮换端口和令牌，停止时清除。发现失败、401 或端口变化先重新发现并回读列表，不重放未知状态的写入。

```json
{"version":1,"instanceId":"<Studio实例ID>","machineName":"PC-A","port":8080,"controlUrl":"http://127.0.0.1:49151/STASS/api/v1/snv/mounts","token":"<仅本机控制>","ingressPort":49152}
```

只在当前用户进程内读取 token。控制请求直连发现的 127.0.0.1，禁代理、重定向和浏览器跨域，带 `Authorization: Bearer <token>`。禁止转发发现文件、控制端口、管理令牌、配对码到日志、设备广播或网页。SNV 只对已授权设备提供 machineName、instanceId、port 及映射所需的 ingressPort。port 是用户识别的工作台业务端口。**只把远端 127.0.0.1 的 ingressPort 映射到本端 127.0.0.1 的 localPort**，禁止映射控制或普通业务端口。MCP 与票据请求保留 Host 为 127.0.0.1:localPort。浏览器使用 stass-<实例 UUID>.localhost:localPort 隔离各目标 Cookie，仍连接回环地址。远端必须开启工作台分享，使用仍有效的工作台联合配对码。

## 本机控制接口

以下请求均使用 controlUrl。POST 和 DELETE 使用 application/json。成功 HTTP 200，统一回读列表。仅显示 SNV 来源，不包含手动局域网条目。

- GET 返回 `{"version":1,"instanceId":"<本机实例ID>","items":[{"deviceId":"d1","machineName":"PC-B","instanceId":"<远端实例ID>","port":8080,"localPort":49153,"key":"<挂载ID>","active":false}]}`。
- POST 传 `{"deviceId":"d1","machineName":"PC-B","instanceId":"<远端实例ID>","port":8080,"localPort":49153,"code":"<工作台联合配对码>"}`。先建好映射再挂载。按 deviceId 和 port 幂等新增或更新，固定 instanceId。已有同一实例的映射续接允许省略 code。校验远端健康、实例及 MCP 后入库，不自动切换当前目标。禁止以本机管理员凭据代替配对。
- DELETE 传 `{"deviceId":"d1","port":8080,"instanceId":"<远端实例ID>"}`。幂等移除，正在使用的挂载返回 409，用户先显式选择其他工作台。先卸载成功再拆映射。

错误为 `{"error":"..."}`。400 参数无效，401 控制令牌无效，403 非本机请求或配对被拒绝，409 身份、端口或选择冲突，502 目标不可用。远端健康检查使用 `GET http://127.0.0.1:<localPort>/STASS/health`，确认 service=STASS、protocol=1、snvIngress=1、instanceId 与授权设备一致。仅健康检查通过不代表已鉴权。

## 部署、验证与回退

每台机器的一份服务同时管理三个监听。Windows 控制文件仅授予当前用户，Mac 使用 0600。SNV 目录与手动局域网目录共用当前安装的加密选择记录。Windows 使用用户 DPAPI，Mac 密钥保存在当前用户私有文件。目录不含其他设备挂载的下级列表。映射断开不自动卸载，不自动申请计量中继。Mac 分享仅供配对入口使用，不开放 LAN。

开发环境安装对应依赖后，从 apps/stass 执行 `python -B -m unittest -v test_snv_mount`。Windows 另运行 `python -B -m unittest -v test_snv_picker`（需 Playwright Chromium）。跨机验证使用 `python -B snv_sandbox.py <尚不存在的临时根> [业务端口]`。只监听回环，省略端口自动分配。仅测试配对信息保存在临时根 config/sandbox-share.json，不可传入正式目录。使用授权的安全通道完成配对，禁止记录明文。业务端口允许跨机器相同。写入空文件 `<临时根>/stop` 正常退出，最长 90 分钟。

逐条验收 A→B、B→C、A→C。A 不能通过 B 访问 C。A 在 C 创建测试记录，B 定向回读，A 单独卸载 C 后仍可访问 B。A 退出后 B 仍可在 C 修改并删除测试记录。真实映射与单机三进程测试分开记录。

回退时先停止发起新请求，回读未知结果，切回本机，按方向 DELETE 并核对列表，再释放对应测试映射，撤销测试配对，关闭临时终端和文件会话。仅清理本次临时材料。测试包与正式根分离，退出测试包即可继续使用原版本，禁止复制业务库、改动已有连接或自动切换版本。
