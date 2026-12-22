import Cocoa

final class Studio: NSObject, NSApplicationDelegate {
    let child = Process()
    let pipe = Pipe()
    let item = NSStatusBar.system.statusItem(withLength: NSStatusItem.variableLength)
    let openItem = NSMenuItem(title: "打开工作台", action: #selector(openStudio), keyEquivalent: "o")
    var quitting = false
    var ready = false
    var output = Data()
    let root = (CommandLine.arguments.contains("--smoke-test")
        ? URL(fileURLWithPath: ProcessInfo.processInfo.environment["HOME"]!)
        : FileManager.default.homeDirectoryForCurrentUser).appendingPathComponent("Library/Application Support/Skillto.ai/Studio")

    func applicationDidFinishLaunching(_ notification: Notification) {
        NSLog("Studio starting")
        item.button?.title = "Studio …"
        let menu = NSMenu()
        menu.autoenablesItems = false
        openItem.target = self
        openItem.isEnabled = false
        menu.addItem(openItem)
        menu.addItem(withTitle: "工作台选择与挂载…", action: #selector(chooseStudio), keyEquivalent: "w").target = self
        menu.addItem(withTitle: "本机分享与配对…", action: #selector(shareStudio), keyEquivalent: "").target = self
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
    typealias Reply = [String: Any]
    var pending = false
    func request(_ action: String, key: String? = nil, completion: @escaping (Reply) -> Void) {
        guard ready && child.isRunning && !pending else { return }
        pending = true
        openItem.isEnabled = false
        let resources = Bundle.main.resourceURL!
        DispatchQueue.global(qos: .userInitiated).async {
            let process = Process(), input = Pipe(), output = Pipe()
            process.executableURL = resources.appendingPathComponent("runtime/bin/python3")
            process.currentDirectoryURL = resources.appendingPathComponent("program")
            process.arguments = ["-E", "-s", "-B", "server_mac.py", "--workspace"]
            process.standardOutput = output
            process.standardInput = input
            var response: Reply = ["error": "无法读取工作台列表。"]
            do {
                var payload = ["action": action]
                payload["key"] = key
                try process.run()
                input.fileHandleForWriting.write(try JSONSerialization.data(withJSONObject: payload))
                input.fileHandleForWriting.closeFile()
                let data = output.fileHandleForReading.readDataToEndOfFile()
                process.waitUntilExit()
                if let result = try JSONSerialization.jsonObject(with: data) as? Reply { response = result }
            } catch {}
            let result = response
            DispatchQueue.main.async {
                self.pending = false
                self.openItem.isEnabled = true
                guard !self.quitting else { return }
                if let error = result["error"] as? String {
                    let alert = NSAlert()
                    alert.messageText = error
                    alert.runModal()
                } else { completion(result) }
            }
        }
    }

    @objc func shareStudio() {
        let panel = NSAlert()
        panel.messageText = "本机分享与配对"
        panel.informativeText = "向已授权设备提供网页与 AI 联合配对码。新码有效至明天结束，重新生成会撤销旧码。"
        for text in ["查看或生成配对码", "重新生成", "停止分享", "取消"] { panel.addButton(withTitle: text) }
        let index = panel.runModal().rawValue - NSApplication.ModalResponse.alertFirstButtonReturn.rawValue
        guard (0...2).contains(index) else { return }
        request(["share","renew","stop"][index]) { result in
            let alert = NSAlert()
            alert.messageText = "工作台配对"
            let field = NSTextField(wrappingLabelWithString: result["code"] as? String ?? "已停止分享")
            field.isSelectable = true
            field.frame = NSRect(x: 0, y: 0, width: 340, height: 50)
            alert.accessoryView = field
            alert.runModal()
        }
    }

    @objc func openStudio() { selectStudio(open: true) }
    @objc func chooseStudio() { selectStudio(open: false) }
    func selectStudio(open: Bool) {
        request("list") { result in
            guard let items = result["items"] as? [Reply], let active = result["active"] as? String else { return }
            let online = items.filter { $0["online"] as? Bool == true }.count
            let summary = "已挂载 \(items.count) 台 · \(online) 在线 · \(items.count - online) 离线"
            self.openItem.title = "打开工作台 · \(summary)"
            var target = active
            if !open || !items.isEmpty || !active.isEmpty {
                let alert = NSAlert(), picker = NSPopUpButton(frame: NSRect(x: 0,y: 0,width: 340,height: 30))
                picker.autoenablesItems = false
                picker.addItem(withTitle: (result["machineName"] as? String ?? "本机") + " · 本机 8080")
                picker.lastItem?.representedObject = ""
                for item in items {
                    guard let name = item["alias"] as? String, let key = item["key"] as? String,
                          let snv = item["snv"] as? Reply, let port = snv["localPort"] as? Int else { continue }
                    let enabled = item["online"] as? Bool == true
                    picker.addItem(withTitle: "\(name) · 映射端口 \(port)" + (enabled ? "" : " · 离线"))
                    picker.lastItem?.representedObject = key
                    picker.lastItem?.isEnabled = enabled
                    if active == key { picker.selectItem(at: picker.numberOfItems - 1) }
                }
                alert.messageText = "选择工作台"
                alert.informativeText = summary
                alert.accessoryView = picker
                alert.addButton(withTitle: open ? "打开" : "选择")
                alert.addButton(withTitle: "取消")
                guard alert.runModal() == .alertFirstButtonReturn, let selected = picker.selectedItem,
                      selected.isEnabled, let key = selected.representedObject as? String else { return }
                target = key
            }
            let destination = target
            let launch: (Reply) -> Void = { _ in
                if open {
                    self.request("open", key: destination) { reply in
                        if let text = reply["url"] as? String, let url = URL(string: text) { NSWorkspace.shared.open(url) }
                    }
                }
            }
            if target != active { self.request("select", key: target, completion: launch) } else { launch(result) }
        }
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
