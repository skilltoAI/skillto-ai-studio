import Cocoa
import WebKit

final class Studio: NSObject, NSApplicationDelegate, WKNavigationDelegate, WKUIDelegate {
    let child = Process()
    let pipe = Pipe()
    let item = NSStatusBar.system.statusItem(withLength: NSStatusItem.variableLength)
    let openItem = NSMenuItem(title: "打开工作台", action: #selector(openStudio), keyEquivalent: "o")
    let linkItem = NSMenuItem(title: "检查 Codex MCP", action: #selector(linkCodex), keyEquivalent: "")
    private var window: NSWindow?
    private var webView: WKWebView?
    private var workspaceURL: URL?
    private let smokeTest = CommandLine.arguments.contains("--smoke-test")
    var missing = false
    var working = false
    var quitting = false
    var ready = false
    var output = Data()
    let root = FileManager.default.homeDirectoryForCurrentUser.appendingPathComponent("Library/Application Support/Skillto.ai/Studio")

    func applicationDidFinishLaunching(_ notification: Notification) {
        NSLog("Studio starting")
        item.button?.title = "Studio …"
        let menu = NSMenu()
        menu.autoenablesItems = false
        openItem.target = self
        openItem.isEnabled = false
        menu.addItem(openItem)
        menu.addItem(withTitle: "使用本机工作台", action: #selector(useLocal), keyEquivalent: "").target = self
        menu.addItem(withTitle: "连接局域网工作台…", action: #selector(useLAN), keyEquivalent: "").target = self
        linkItem.target = self
        menu.addItem(linkItem)
        menu.addItem(withTitle: "显示数据目录", action: #selector(showData), keyEquivalent: "d").target = self
        menu.addItem(.separator())
        menu.addItem(withTitle: "退出并停止服务", action: #selector(NSApplication.terminate(_:)), keyEquivalent: "q")
        item.menu = menu
        let mainMenu = NSMenu()
        let applicationItem = NSMenuItem()
        let applicationMenu = NSMenu()
        applicationMenu.addItem(withTitle: "退出 Studio", action: #selector(NSApplication.terminate(_:)), keyEquivalent: "q")
        applicationItem.submenu = applicationMenu
        mainMenu.addItem(applicationItem)
        NSApp.mainMenu = mainMenu
        let resources = Bundle.main.resourceURL!
        child.executableURL = resources.appendingPathComponent("runtime/bin/python3")
        child.currentDirectoryURL = resources.appendingPathComponent("program")
        child.arguments = ["-E", "-s", "-B", "-u", "server_mac.py"]
        child.standardOutput = pipe
        do {
            let logs = root.appendingPathComponent("logs")
            try FileManager.default.createDirectory(at: logs, withIntermediateDirectories: true, attributes: [.posixPermissions: 0o700])
            let log = logs.appendingPathComponent("service.log")
            FileManager.default.createFile(atPath: log.path, contents: nil, attributes: [.posixPermissions: 0o600])
            child.standardError = try FileHandle(forWritingTo: log)
            pipe.fileHandleForReading.readabilityHandler = { handle in
                let chunk = handle.availableData
                if chunk.isEmpty { handle.readabilityHandler = nil; return }
                DispatchQueue.main.async {
                    guard !self.ready && self.child.isRunning else { return }
                    self.output.append(chunk)
                    if self.output.range(of: Data("STASS_READY\n".utf8)) != nil {
                        self.ready = true
                        self.item.button?.title = "Studio"
                        self.openItem.isEnabled = true
                        self.openStudio()
                    }
                }
            }
            child.terminationHandler = { _ in DispatchQueue.main.async {
                if !self.quitting { self.fail("请检查 8080 端口或其他 Studio 实例。日志位于 " + log.path) }
            }}
            try child.run()
            NSLog("Studio service launched")
        } catch { fail(error.localizedDescription) }
    }

    func fail(_ detail: String) {
        if CommandLine.arguments.contains("--smoke-test") {
            NSLog("%@", detail)
            exit(1)
        }
        let alert = NSAlert()
        alert.messageText = "工作台服务未能保持运行"
        alert.informativeText = detail
        alert.runModal()
        NSApp.terminate(nil)
    }
    func request(_ action: String, _ args: [String:String] = [:], quiet: Bool = false) {
        guard ready && child.isRunning && !working else { return }
        working = true
        linkItem.isEnabled = false
        let resources = Bundle.main.resourceURL!
        DispatchQueue.global(qos: .userInitiated).async {
            let process = Process(), input = Pipe(), output = Pipe()
            process.executableURL = resources.appendingPathComponent("runtime/bin/python3")
            process.currentDirectoryURL = resources.appendingPathComponent("program")
            process.arguments = ["-E", "-s", "-B", "mac_workspace.py", action]
            process.standardInput = input
            process.standardOutput = output
            let result: [String:String]
            do {
                let payload = try JSONSerialization.data(withJSONObject: args)
                try process.run()
                input.fileHandleForWriting.write(payload)
                input.fileHandleForWriting.closeFile()
                let data = output.fileHandleForReading.readDataToEndOfFile()
                process.waitUntilExit()
                result = try JSONDecoder().decode([String:String].self, from: data)
            } catch {
                result = ["status":"error", "message":"工作台连接检查失败，请检查客户端安装"]
            }
            DispatchQueue.main.async {
                self.working = false
                self.linkItem.isEnabled = true
                guard !self.quitting else { return }
                if let text = result["url"], let url = URL(string: text) {
                    self.openItem.title = "打开工作台 · " + (url.host ?? "")
                    self.showWorkspace(url)
                    if !self.smokeTest { self.request("check", quiet: true) }
                    return
                }
                self.missing = result["status"] == "missing"
                self.linkItem.title = self.missing ? "连接 Codex MCP" :
                    (result["status"] == "ready" ? "Codex MCP 已验证 · 重新检查" : "检查 Codex MCP · 待处理")
                if self.smokeTest { self.fail(result["message"] ?? "无法打开工作台") }
                if !quiet {
                    let alert = NSAlert()
                    alert.messageText = result["message"] ?? "请检查工作台连接"
                    alert.runModal()
                }
            }
        }
    }
    private func showWorkspace(_ url: URL) {
        if window == nil {
            let content = WKWebView()
            content.navigationDelegate = self
            content.uiDelegate = self
            let frame = NSRect(x: 0, y: 0, width: 1200, height: 800)
            let workspaceWindow = NSWindow(contentRect: frame,
                styleMask: [.titled, .closable, .resizable, .miniaturizable], backing: .buffered, defer: false)
            workspaceWindow.title = "Skillto.ai Studio"
            workspaceWindow.contentView = content
            workspaceWindow.isReleasedWhenClosed = false
            workspaceWindow.center()
            window = workspaceWindow
            webView = content
        }
        if workspaceURL != url || webView?.url == nil {
            workspaceURL = url
            webView?.load(URLRequest(url: url))
        }
        window?.makeKeyAndOrderFront(nil)
        NSApp.activate(ignoringOtherApps: true)
    }

    func applicationShouldHandleReopen(_ sender: NSApplication, hasVisibleWindows: Bool) -> Bool {
        if let workspaceURL { showWorkspace(workspaceURL) }
        else { openStudio() }
        return false
    }

    private func isWorkspace(_ url: URL) -> Bool {
        guard let workspaceURL else { return false }
        return url.scheme == workspaceURL.scheme && url.host == workspaceURL.host && url.port == workspaceURL.port
    }

    func webView(_ webView: WKWebView, decidePolicyFor navigation: WKNavigationAction,
                 decisionHandler: @escaping (WKNavigationActionPolicy) -> Void) {
        if navigation.targetFrame?.isMainFrame == true, let url = navigation.request.url,
           ["http", "https"].contains(url.scheme), !isWorkspace(url) {
            NSWorkspace.shared.open(url)
            decisionHandler(.cancel)
            return
        }
        decisionHandler(.allow)
    }

    func webView(_ webView: WKWebView, createWebViewWith configuration: WKWebViewConfiguration,
                 for navigation: WKNavigationAction, windowFeatures: WKWindowFeatures) -> WKWebView? {
        if let url = navigation.request.url {
            if isWorkspace(url) { webView.load(navigation.request) }
            else if ["http", "https"].contains(url.scheme) { NSWorkspace.shared.open(url) }
        }
        return nil
    }

    func webView(_ webView: WKWebView, didFinish navigation: WKNavigation!) {
        guard smokeTest, window?.isVisible == true,
              let url = webView.url, isWorkspace(url), url.path == workspaceURL?.path else { return }
        print("STUDIO_WINDOW_READY")
        fflush(stdout)
        NSApp.terminate(nil)
    }

    func webView(_ webView: WKWebView, didFailProvisionalNavigation navigation: WKNavigation!,
                 withError error: Error) {
        if smokeTest { fail(error.localizedDescription) }
        guard let window, (error as NSError).code != NSURLErrorCancelled else { return }
        NSAlert(error: error).beginSheetModal(for: window)
    }

    @objc func openStudio() { request("open") }
    @objc func useLocal() { request("local") }
    @objc func linkCodex() { request(missing ? "connect" : "check") }
    @objc func useLAN() {
        guard ready && !working else { return }
        let alert = NSAlert()
        alert.messageText = "连接局域网工作台"
        alert.informativeText = "网页和直连 Codex MCP 将使用此工作台。首次打开网页时可能需要再次输入配对码。"
        let ip = NSTextField(), port = NSTextField(), code = NSSecureTextField()
        ip.placeholderString = "局域网 IPv4"
        port.stringValue = "8080"
        code.placeholderString = "工作台配对码"
        let stack = NSStackView(views: [ip, port, code])
        stack.orientation = .vertical
        stack.alignment = .leading
        for field in [ip, port, code] { field.widthAnchor.constraint(equalToConstant: 300).isActive = true }
        stack.frame = NSRect(x: 0, y: 0, width: 300, height: 94)
        alert.accessoryView = stack
        alert.addButton(withTitle: "验证并连接")
        alert.addButton(withTitle: "取消")
        guard alert.runModal() == .alertFirstButtonReturn else { return }
        request("lan", ["ip":ip.stringValue, "port":port.stringValue, "code":code.stringValue])
    }
    @objc func showData() { NSWorkspace.shared.open(root.appendingPathComponent("data")) }
    func applicationShouldTerminate(_ sender: NSApplication) -> NSApplication.TerminateReply {
        if !child.isRunning { return .terminateNow }
        quitting = true
        NSLog("Studio stopping")
        child.terminate()
        child.waitUntilExit()
        NSLog("Studio stopped")
        return .terminateNow
    }
}
let app = NSApplication.shared
let delegate = Studio()
app.delegate = delegate
app.setActivationPolicy(.regular)
app.run()
