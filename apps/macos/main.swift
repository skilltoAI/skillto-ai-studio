import Cocoa
import WebKit

final class Studio: NSObject, NSApplicationDelegate, WKScriptMessageHandlerWithReply, WKNavigationDelegate {
    private var child: Process?
    private var serviceOutput: FileHandle?
    private var startup = Data()
    private var network: [String: Any] = [:]
    private var phase = "stopped"
    private var error = ""
    private var started: Date?
    private var quitting = false
    private var lastBeamOpen = Date.distantPast
    private let smoke = CommandLine.arguments.contains("--smoke-test")
    private let root = FileManager.default.homeDirectoryForCurrentUser
        .appendingPathComponent("Library/Application Support/Skillto.ai/Studio")
    private let resources = Bundle.main.resourceURL!
    private lazy var program = resources.appendingPathComponent("program")
    private lazy var assets = program.appendingPathComponent("modules/table/scripts/windows/ui")
    private lazy var entry = assets.appendingPathComponent("index.html")
    private lazy var window = NSWindow(contentRect: NSRect(x: 0, y: 0, width: 820, height: 540),
        styleMask: [.borderless, .resizable, .miniaturizable], backing: .buffered, defer: false)
    private var web: WKWebView!
    private let jobs = DispatchQueue(label: "ai.skillto.studio.launcher")
    private let hostJobs = DispatchQueue(label: "ai.skillto.studio.codex")
    private let activeJobs = DispatchGroup()

    func applicationDidFinishLaunching(_ notification: Notification) {
        do {
            let config = WKWebViewConfiguration()
            let source = try String(contentsOf: resources.appendingPathComponent("launcher.js"), encoding: .utf8)
            config.userContentController.addScriptMessageHandler(self, contentWorld: .page, name: "studio")
            config.userContentController.addUserScript(WKUserScript(
                source: source, injectionTime: .atDocumentStart, forMainFrameOnly: false))
            web = WKWebView(frame: .zero, configuration: config)
            web.navigationDelegate = self
            window.title = "Skillto.ai Studio"
            window.setFrameAutosaveName("StudioLauncher")
            window.minSize = NSSize(width: 420, height: 320)
            window.isReleasedWhenClosed = false
            window.isMovableByWindowBackground = true
            window.contentView = web
            window.center()
            let mainMenu = NSMenu()
            let applicationItem = NSMenuItem()
            let applicationMenu = NSMenu()
            applicationMenu.addItem(withTitle: "退出 Studio", action: #selector(NSApplication.terminate(_:)), keyEquivalent: "q")
            applicationItem.submenu = applicationMenu
            mainMenu.addItem(applicationItem)
            NSApp.mainMenu = mainMenu
            if smoke {
                config.userContentController.addUserScript(WKUserScript(source: """
                    window.addEventListener('DOMContentLoaded', () => {
                        const api = window.go.main.Launcher;
                        const wait = async (phase) => {
                            for (let i = 0; i < 100; i++) {
                                if ((await api.State()).phase === phase) return;
                                await new Promise(resolve => setTimeout(resolve, 100));
                            }
                            throw Error('Unexpected service state: ' + phase);
                        };
                        (async () => {
                            await wait('running');
                            const listed = JSON.parse(await api.Workspace(JSON.stringify({action:'list'})));
                            if (!listed.local || !Array.isArray(listed.items)) throw Error('Missing workspace list');
                            await api.Stop();
                            await wait('stopped');
                            await api.Start();
                            await wait('running');
                            await window.webkit.messageHandlers.studio.postMessage({method:'SmokeReady'});
                        })();
                    });
                    """, injectionTime: .atDocumentStart, forMainFrameOnly: true))
            }
            web.loadFileURL(entry, allowingReadAccessTo: assets)
            showWindow()
            start()
        } catch {
            NSAlert(error: error).runModal()
            NSApp.terminate(nil)
        }
    }

    private func showWindow() {
        window.makeKeyAndOrderFront(nil)
        NSApp.activate(ignoringOtherApps: true)
    }

    func applicationShouldHandleReopen(_ sender: NSApplication, hasVisibleWindows: Bool) -> Bool {
        showWindow()
        return false
    }

    private func process(_ script: String) -> Process {
        let task = Process()
        task.executableURL = resources.appendingPathComponent("runtime/bin/python3")
        task.currentDirectoryURL = program
        task.arguments = ["-E", "-s", "-B", "-u", script]
        var env = ProcessInfo.processInfo.environment
        env["STASS_PREFERENCES_DIR"] = root.appendingPathComponent("preferences").path
        env["PATH"] = ([resources.appendingPathComponent("bin").path, "/opt/homebrew/bin", "/usr/local/bin",
                        env["PATH"] ?? "/usr/bin:/bin"]).joined(separator: ":")
        let chrome = "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome"
        if env["HYPERFRAMES_BROWSER_PATH"] == nil, FileManager.default.isExecutableFile(atPath: chrome) {
            env["HYPERFRAMES_BROWSER_PATH"] = chrome
        }
        task.environment = env
        return task
    }

    private func state() -> [String: Any] {
        ["phase": phase, "running": phase == "running", "url": "http://127.0.0.1:8080/STASS/",
         "networkMode": "local", "version": Bundle.main.infoDictionary?["CFBundleShortVersionString"] ?? "",
         "pid": child?.processIdentifier ?? 0, "uptime": Int(started.map { Date().timeIntervalSince($0) } ?? 0),
         "error": error].merging(network) { _, latest in latest }
    }

    private func publish() {
        guard let data = try? JSONSerialization.data(withJSONObject: state()),
              let json = String(data: data, encoding: .utf8) else { return }
        web.evaluateJavaScript("window.studioState?.(\(json))")
    }

    private func start() {
        guard child == nil, !quitting else { return }
        let task = process("server_mac.py")
        let output = Pipe()
        startup.removeAll()
        error = ""
        phase = "starting"
        publish()
        do {
            let logs = root.appendingPathComponent("logs")
            try FileManager.default.createDirectory(at: logs, withIntermediateDirectories: true, attributes: [.posixPermissions: 0o700])
            let log = logs.appendingPathComponent("service.log")
            FileManager.default.createFile(atPath: log.path, contents: nil, attributes: [.posixPermissions: 0o600])
            let logFile = try FileHandle(forWritingTo: log)
            try logFile.seekToEnd()
            task.standardError = logFile
            task.standardOutput = output
            serviceOutput = output.fileHandleForReading
            output.fileHandleForReading.readabilityHandler = { handle in
                let bytes = handle.availableData
                if bytes.isEmpty { handle.readabilityHandler = nil; return }
                DispatchQueue.main.async {
                    guard self.child === task, self.phase == "starting" else { return }
                    self.startup.append(bytes)
                    guard self.startup.range(of: Data("STASS_READY\n".utf8)) != nil else { return }
                    for line in String(decoding: self.startup, as: UTF8.self).split(separator: "\n")
                        where line.hasPrefix("STASS_STATE ") {
                        if let settings = try? JSONSerialization.jsonObject(with: Data(line.dropFirst(12).utf8)) as? [String: Any] {
                            self.network = settings
                        }
                    }
                    self.started = Date()
                    self.phase = "running"
                    self.publish()
                }
            }
            task.terminationHandler = { _ in
                DispatchQueue.main.async {
                    guard self.child === task else { return }
                    self.serviceOutput?.readabilityHandler = nil
                    self.serviceOutput = nil
                    self.child = nil
                    self.started = nil
                    if self.phase == "stopping" {
                        self.phase = "stopped"
                    } else {
                        self.phase = "error"
                        self.error = "工作台服务已退出。请检查 8080 端口和服务日志。"
                    }
                    self.publish()
                    if self.quitting { self.finishTermination() }
                }
            }
            try task.run()
            child = task
        } catch {
            serviceOutput?.readabilityHandler = nil
            serviceOutput = nil
            phase = "error"
            self.error = error.localizedDescription
            publish()
        }
    }

    private func stop() {
        guard let child, phase != "stopping" else { return }
        phase = "stopping"
        publish()
        if child.isRunning { child.terminate() }
    }

    func applicationShouldTerminate(_ sender: NSApplication) -> NSApplication.TerminateReply {
        quitting = true
        if child == nil { finishTermination() }
        else { stop() }
        return .terminateLater
    }

    private func finishTermination() {
        activeJobs.notify(queue: .main) { NSApp.reply(toApplicationShouldTerminate: true) }
    }

    func webView(_ webView: WKWebView, decidePolicyFor navigation: WKNavigationAction,
                 decisionHandler: @escaping (WKNavigationActionPolicy) -> Void) {
        if navigation.targetFrame?.isMainFrame == false, navigation.request.url?.absoluteString == "about:blank" {
            decisionHandler(.allow)
            return
        }
        let allowed = navigation.request.url.map {
            $0.isFileURL && $0.deletingLastPathComponent().standardizedFileURL.path == assets.standardizedFileURL.path
        } ?? false
        decisionHandler(allowed ? .allow : .cancel)
    }

    func userContentController(_ controller: WKUserContentController, didReceive message: WKScriptMessage,
                               replyHandler: @escaping (Any?, String?) -> Void) {
        guard !quitting else { replyHandler(nil, "启动器正在退出"); return }
        let frame = message.frameInfo
        guard let file = frame.request.url?.standardizedFileURL.path,
              let body = message.body as? [String: Any], let method = body["method"] as? String else {
            replyHandler(nil, "无效的启动器请求")
            return
        }
        let allowed = frame.isMainFrame ? file == entry.standardizedFileURL.path :
            file == assets.appendingPathComponent("features.html").standardizedFileURL.path &&
                ["WorkPreferences", "ClipboardSetText"].contains(method)
        guard allowed else {
            replyHandler(nil, "无效的启动器请求")
            return
        }
        let args = body["args"] as? [Any] ?? []
        switch method {
        case "State": replyHandler(state(), nil)
        case "Start": start(); replyHandler(NSNull(), nil)
        case "Stop": stop(); replyHandler(NSNull(), nil)
        case "Quit": replyHandler(NSNull(), nil); NSApp.terminate(nil)
        case "WindowMinimise": window.miniaturize(nil); replyHandler(NSNull(), nil)
        case "ClipboardGetText": replyHandler(NSPasteboard.general.string(forType: .string) ?? "", nil)
        case "ClipboardSetText":
            guard let value = args.first as? String else { replyHandler(false, nil); return }
            NSPasteboard.general.clearContents()
            replyHandler(NSPasteboard.general.setString(value, forType: .string), nil)
        case "OpenBeam":
            guard Date().timeIntervalSince(lastBeamOpen) >= 1.5 else { replyHandler(NSNull(), nil); return }
            let beam = ["SkilltoBeam", "Beam"].compactMap { name -> URL? in
                let url = resources.appendingPathComponent("beam/\(name).app")
                guard let executable = Bundle(url: url)?.executableURL,
                      FileManager.default.isExecutableFile(atPath: executable.path) else { return nil }
                return url
            }.first
            guard let beam else {
                replyHandler(nil, "当前安装包缺少 macOS Beam 组件")
                return
            }
            lastBeamOpen = Date()
            NSWorkspace.shared.openApplication(at: beam, configuration: NSWorkspace.OpenConfiguration()) { _, error in
                DispatchQueue.main.async { replyHandler(error == nil ? NSNull() : nil, error?.localizedDescription) }
            }
        case "SmokeReady":
            guard smoke, phase == "running" else { replyHandler(nil, "启动器未就绪"); return }
            print("STUDIO_WINDOW_READY")
            fflush(stdout)
            replyHandler(NSNull(), nil)
            NSApp.terminate(nil)
        case "Workspace", "WorkPreferences", "ManagePairCodes", "OpenBrowserUsers", "OpenLocalWorkbench",
             "NetworkAddresses", "SetNetwork", "ExternalDomains":
            execute(method, args, replyHandler: replyHandler)
        default: replyHandler(nil, "此操作在 macOS 上暂不可用")
        }
    }

    private func execute(_ method: String, _ args: [Any], replyHandler: @escaping (Any?, String?) -> Void) {
        let task = process("mac_launcher.py")
        let input = Pipe(), output = Pipe()
        task.standardInput = input
        task.standardOutput = output
        let isHostCheck = method == "Workspace" && (args.first as? String)?.contains("\"codex-") == true
        activeJobs.enter()
        (isHostCheck ? hostJobs : jobs).async {
            defer { self.activeJobs.leave() }
            do {
                let payload = try JSONSerialization.data(withJSONObject: ["method": method, "args": args])
                guard payload.count <= 32768 else { throw CocoaError(.fileWriteOutOfSpace) }
                try task.run()
                input.fileHandleForWriting.write(payload)
                input.fileHandleForWriting.closeFile()
                let timeout = DispatchWorkItem { if task.isRunning { task.terminate() } }
                DispatchQueue.global().asyncAfter(deadline: .now() + 60, execute: timeout)
                let data = output.fileHandleForReading.readDataToEndOfFile()
                task.waitUntilExit()
                timeout.cancel()
                let result = try JSONSerialization.jsonObject(with: data) as? [String: Any]
                DispatchQueue.main.async {
                    if let error = result?["error"] as? String { replyHandler(nil, error); return }
                    if let value = result?["openURL"] as? String {
                        guard let url = URL(string: value), NSWorkspace.shared.open(url) else {
                            replyHandler(nil, "无法打开默认浏览器"); return
                        }
                    }
                    replyHandler(result?["value"] ?? NSNull(), nil)
                }
            } catch {
                DispatchQueue.main.async { replyHandler(nil, "启动器操作失败，请检查服务日志") }
            }
        }
    }
}

let app = NSApplication.shared
let delegate = Studio()
app.delegate = delegate
app.setActivationPolicy(.regular)
app.run()
