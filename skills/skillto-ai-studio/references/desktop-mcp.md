# 工作台序列号与桌面 MCP

1. 先确认运行客户端的机器和用户。远程机器的问题不能用本机的工作台结果验收。在当前宿主查找名称含 `stass_resolve` 的工具，确认目标实例后用 `{"serials":["用户给出的编号"]}` 查询。查不到记录和缺少工具分开报告。
2. 网页可打开只证明浏览器有权限。核对 Windows 左下角工作台菜单或 macOS 菜单栏 Studio 中的目标。局域网需由服务端「本机分享」签发兼容的配对码。Mac 首次打开网页可能还要在浏览器中配对。不要把配对码、令牌、配置全文发到聊天或日志。
3. 检查 Codex MCP，缺失时由用户点「连接 Codex MCP」。如有终端，可在同一用户、同一 CODEX_HOME 下只读解析 `codex mcp list --json`，只报告入口名、启用状态和路径是否匹配。核对 skillto-stass 或旧名 skillto-table 的解释器、mcp_bridge.py 与 client-codex.json 均属于实际启动的安装。Windows 可能有多个安装根，Mac 程序在应用包 Contents/Resources 下。配置冲突、工具被禁用或存在独立中继时，保留原配置，说明具体差异。不要直接执行未知注册命令。
4. 客户端已验证且仅当前会话未加载时，新开会话。需要立即只读查询且宿主允许时，可用已核验的同一安装解释器运行 `-B <program>/client.py list --profile <profile>`，确认目标与工具后运行 `-B <program>/client.py call --profile <profile> --tool stass_resolve --arguments <UTF-8 JSON 文件>`。路径分别引用，沿用受管直连配置。不得借此绕过禁用项、审批、权限或显式中继，禁止自行改用回环地址。
5. 校验返回的标题和定位链接。授权失败、目标身份变化、旧版不支持时停止并报出对应环节。后续写入和对外发送仍遵循相应技能的授权要求。
