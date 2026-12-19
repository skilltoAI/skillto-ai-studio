import Cocoa

final class Studio: NSObject, NSApplicationDelegate {
    let child = Process()
    let pipe = Pipe()
    let item = NSStatusBar.system.statusItem(withLength: NSStatusItem.variableLength)
    let openItem = NSMenuItem(title: "打开工作台", action: #selector(openStudio), keyEquivalent: "o")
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
        menu.addItem(withTitle: "显示数据目录", action: #selector(showData), keyEquivalent: "d").target = self
        menu.addItem(.separator())
        menu.addItem(withTitle: "退出并停止服务", action: #selector(NSApplication.terminate(_:)), keyEquivalent: "q")
        item.menu = menu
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
                        if CommandLine.arguments.contains("--smoke-test") {
                            NSLog("Studio service ready")
                            print("STUDIO_MENU_READY")
                            fflush(stdout)
                            NSApp.terminate(nil)
                        } else {
                            self.openStudio()
                        }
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
    @objc func openStudio() {
        if ready && child.isRunning { NSWorkspace.shared.open(URL(string: "http://127.0.0.1:8080/STASS/")!) }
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
app.setActivationPolicy(.accessory)
app.run()
