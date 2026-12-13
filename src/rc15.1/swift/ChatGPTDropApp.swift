import AppKit
import Foundation
import Security
import Darwin

struct DropStatus: Decodable {
    let version: Int?
    let state: String
    let message: String?
    let device_id: String?
    let batch: String?
    let files_total: Int?
    let files_verified: Int?
    let last_ready_available: Bool?
    let error: String?
    let updated_at: String?
}

final class AppDelegate: NSObject, NSApplicationDelegate {
    private let fm = FileManager.default
    #if ISOLATED_TEST
    private let home = URL(fileURLWithPath: ProcessInfo.processInfo.environment["DROP_TEST_HOME"]!)
    #else
    private let home = FileManager.default.homeDirectoryForCurrentUser
    #endif
    private var startupAttempted = false
    private var nextStart = Date.distantPast
    private var installerToken: String? {
        let args = CommandLine.arguments
        guard let i = args.firstIndex(of: "--startup-token"), i + 1 < args.count,
              UUID(uuidString: args[i + 1]) != nil else { return nil }
        return args[i + 1]
    }
    private lazy var startup = StartupRecord(support: supportURL, token: installerToken ?? UUID().uuidString)

    private let tailscaleService = "ChatGPT Drop Tailscale Auth"
    private let tailscaleAccount = "auth-key"
    private let categories = ["Poze", "Documente", "Loguri", "Arhive", "Video", "Audio", "Diverse"]

    private var statusItem: NSStatusItem!
    private var timer: Timer?
    private var previousState = ""
    private var coreProcess: Process?
    private var terminating = false
    private let importQueue = DispatchQueue(label: "com.stefanalmare.chatgpt-drop.import", qos: .userInitiated)

    private lazy var supportURL = home.appendingPathComponent("Library/Application Support/chatgpt-drop")
    private lazy var statusURL = supportURL.appendingPathComponent("status.json")
    private lazy var journalURL = supportURL.appendingPathComponent("active-batch.json")
    private lazy var configURL = supportURL.appendingPathComponent("config.json")
    private lazy var remoteAccessURL = supportURL.appendingPathComponent("remote-access.json")
    private lazy var tailscaleStateURL = supportURL.appendingPathComponent("tailscale/node/tailscaled.state")
    private lazy var dropURL = supportURL.appendingPathComponent("inbox")
    private lazy var logURL = home.appendingPathComponent("Library/Logs/chatgpt-drop/chatgpt-drop.log")
    private lazy var launchAgentURL = home.appendingPathComponent("Library/LaunchAgents/com.stefanalmare.chatgpt-drop-app.plist")
    private lazy var coreURL: URL = {
        guard let resourceURL = Bundle.main.resourceURL else { fatalError("Missing bundle resources") }
        return resourceURL.appendingPathComponent("chatgpt-drop-core")
    }()

    private let headerItem = NSMenuItem(title: "ChatGPT Drop — STARTING", action: nil, keyEquivalent: "")
    private let detailItem = NSMenuItem(title: "Waiting for agent status…", action: nil, keyEquivalent: "")
    private let progressItem = NSMenuItem(title: "", action: nil, keyEquivalent: "")
    private let batchItem = NSMenuItem(title: "", action: nil, keyEquivalent: "")
    private let finderHintItem = NSMenuItem(title: "Finder: Right-click → Quick Actions → Send to ChatGPT Drop", action: nil, keyEquivalent: "")
    private lazy var copyItem = NSMenuItem(title: "Copy batch message again", action: #selector(copyAgain), keyEquivalent: "")
    private lazy var acknowledgeItem = NSMenuItem(title: "Acknowledge READY", action: #selector(acknowledgeReady), keyEquivalent: "")
    private lazy var configureItem = NSMenuItem(title: "Configure SMB credential…", action: #selector(configureCredential), keyEquivalent: "")
    private let remoteAccessItem = NSMenuItem(title: "Remote access: Not configured", action: nil, keyEquivalent: "")
    private lazy var configureTailscaleItem = NSMenuItem(title: "Configure Tailscale…", action: #selector(configureTailscale), keyEquivalent: "")
    private lazy var loginItem = NSMenuItem(title: "Start at Login", action: #selector(toggleStartAtLogin), keyEquivalent: "")
    private lazy var openLogItem = NSMenuItem(title: "Open Agent Log", action: #selector(openLog), keyEquivalent: "")
    private lazy var quitItem = NSMenuItem(title: "Quit ChatGPT Drop", action: #selector(quitApp), keyEquivalent: "q")

    func applicationDidFinishLaunching(_ notification: Notification) {
        NSApp.setActivationPolicy(.accessory)
        statusItem = NSStatusBar.system.statusItem(withLength: NSStatusItem.squareLength)
        statusItem.button?.toolTip = "ChatGPT Drop — starting"

        [headerItem, detailItem, progressItem, batchItem, finderHintItem, remoteAccessItem].forEach { $0.isEnabled = false }

        let menu = NSMenu()
        menu.addItem(headerItem)
        menu.addItem(detailItem)
        menu.addItem(progressItem)
        menu.addItem(batchItem)
        menu.addItem(.separator())
        menu.addItem(finderHintItem)
        menu.addItem(.separator())
        menu.addItem(copyItem)
        menu.addItem(acknowledgeItem)
        menu.addItem(openLogItem)
        menu.addItem(configureItem)
        menu.addItem(.separator())
        menu.addItem(remoteAccessItem)
        menu.addItem(configureTailscaleItem)
        menu.addItem(.separator())
        menu.addItem(loginItem)
        menu.addItem(.separator())
        menu.addItem(quitItem)
        statusItem.menu = menu

        startup.publish("GUI_STARTED")
        do {
            try ensureCoreConfig()
        } catch {
            startup.publish("CORE_START_FAILED", error: "CONFIG_INVALID")
            if installerToken != nil { return }
            showAlert(title: "ChatGPT Drop", message: "Nu am putut pregăti configurația internă: \(error.localizedDescription)")
        }

        #if !ISOLATED_TEST
        NSApp.servicesProvider = self
        NSUpdateDynamicServices()
        #endif

        updateDot(state: "starting")
        #if !ISOLATED_TEST
        if !fm.fileExists(atPath: launchAgentURL.path) {
            setStartAtLogin(true)
        }
        #endif
        loginItem.state = fm.fileExists(atPath: launchAgentURL.path) ? .on : .off

        // Installer startup is read-only with respect to credentials.
        // A user may configure a credential explicitly from the menu.

        startCoreIfNeeded()
        refreshRemoteAccess()
        refresh()

        timer = Timer.scheduledTimer(
            timeInterval: 0.5,
            target: self,
            selector: #selector(refresh),
            userInfo: nil,
            repeats: true
        )
        if let timer { RunLoop.main.add(timer, forMode: .common) }
    }

    func applicationWillTerminate(_ notification: Notification) {
        terminating = true
        timer?.invalidate()
        if let task = coreProcess, task.isRunning { task.terminate() }
        runQuietAndWait("/usr/bin/pkill", ["-TERM", "-f", "embedded-tailscale/bin/chatgpt-drop-tsnet"])
    }

    private func ensureCoreConfig() throws {
        try fm.createDirectory(at: supportURL, withIntermediateDirectories: true)
        try fm.createDirectory(at: dropURL, withIntermediateDirectories: true)

        var dict: [String: Any] = [:]
        if fm.fileExists(atPath: configURL.path) {
            let data = try Data(contentsOf: configURL)
            guard let parsed = try JSONSerialization.jsonObject(with: data) as? [String: Any] else {
                throw CocoaError(.fileReadCorruptFile)
            }
            dict = parsed
        }

        // Final macOS production paths. Preserve all unrelated/user-tunable keys.
        if dict["remote_root"] == nil { dict["remote_root"] = "ChatGPT-Live" }
        dict["drop_dir"] = dropURL.path

        let data = try JSONSerialization.data(withJSONObject: dict, options: [.prettyPrinted, .sortedKeys])
        try data.write(to: configURL, options: .atomic)
    }

    private func utf8Environment() -> [String: String] {
        var env = ProcessInfo.processInfo.environment
        env["LANG"] = "en_US.UTF-8"
        env["LC_ALL"] = "en_US.UTF-8"
        env["LC_CTYPE"] = "UTF-8"
        return env
    }

    private func runQuietAndWait(_ executable: String, _ arguments: [String]) {
        #if ISOLATED_TEST
        return
        #else
        let task = Process()
        task.executableURL = URL(fileURLWithPath: executable)
        task.arguments = arguments
        task.standardOutput = FileHandle.nullDevice
        task.standardError = FileHandle.nullDevice
        do {
            try task.run()
            task.waitUntilExit()
        } catch {
            // Cleanup commands are intentionally best-effort because some legacy
            // jobs/processes may not exist on a particular installation.
        }
        #endif
    }

    private func credentialQuery() -> [String: Any]? {
        return (try? SMBIdentity.load(configURL))?.query
    }

    private func credentialExists() -> Bool {
        #if ISOLATED_TEST
        guard let identity = try? SMBIdentity.load(configURL),
              let data = try? Data(contentsOf: home.appendingPathComponent("fake-keychain.json")),
              let store = try? JSONSerialization.jsonObject(with: data) as? [String: String] else { return false }
        return !(store[identity.account] ?? "").isEmpty
        #else
        guard var query = credentialQuery() else { return false }
        query[kSecMatchLimit as String] = kSecMatchLimitOne
        query[kSecReturnData as String] = false
        return SecItemCopyMatching(query as CFDictionary, nil) == errSecSuccess
        #endif
    }

    private func saveCredential(_ password: String, identity: SMBIdentity) -> Bool {
        guard let data = password.data(using: .utf8) else { return false }
        let query = identity.query
        let update = [kSecValueData as String: data]
        let status = SecItemUpdate(query as CFDictionary, update as CFDictionary)
        if status == errSecSuccess { return true }
        if status != errSecItemNotFound { return false }
        var add = query
        add[kSecValueData as String] = data
        add[kSecAttrAccessible as String] = kSecAttrAccessibleAfterFirstUnlock
        return SecItemAdd(add as CFDictionary, nil) == errSecSuccess
    }

    private func promptAndStoreCredential() -> Bool {
        let alert = NSAlert()
        alert.messageText = "ChatGPT Drop — TrueNAS"
        guard let identity = try? SMBIdentity.load(configURL) else {
            showAlert(title: "ChatGPT Drop", message: "Configurează mai întâi contul SMB în config.json.")
            return false
        }
        alert.informativeText = "Introdu parola SMB pentru \(identity.account)@\(identity.server). Parola va fi salvată numai în macOS Keychain."
        alert.addButton(withTitle: "Save")
        alert.addButton(withTitle: "Cancel")
        let field = NSSecureTextField(frame: NSRect(x: 0, y: 0, width: 320, height: 24))
        field.placeholderString = "SMB password"
        alert.accessoryView = field
        NSApp.activate(ignoringOtherApps: true)
        guard alert.runModal() == .alertFirstButtonReturn, !field.stringValue.isEmpty else { return false }
        guard let current = try? SMBIdentity.load(configURL), current.account == identity.account else {
            field.stringValue = ""
            return false
        }
        let ok = saveCredential(field.stringValue, identity: identity)
        field.stringValue = ""
        if !ok { NSSound.beep() }
        return ok
    }

    @objc private func configureCredential() {
        if promptAndStoreCredential() { startCoreIfNeeded() }
    }

    private func tailscaleCredentialQuery() -> [String: Any] {
        return [
            kSecClass as String: kSecClassGenericPassword,
            kSecAttrService as String: tailscaleService,
            kSecAttrAccount as String: tailscaleAccount,
        ]
    }

    private func tailscaleCredentialExists() -> Bool {
        var query = tailscaleCredentialQuery()
        query[kSecMatchLimit as String] = kSecMatchLimitOne
        query[kSecReturnData as String] = false
        return SecItemCopyMatching(query as CFDictionary, nil) == errSecSuccess
    }

    private func saveTailscaleCredential(_ key: String) -> Bool {
        guard key.hasPrefix("tskey-auth-"), let data = key.data(using: .utf8) else { return false }
        let query = tailscaleCredentialQuery()
        let update = [kSecValueData as String: data]
        let status = SecItemUpdate(query as CFDictionary, update as CFDictionary)
        if status == errSecSuccess { return true }
        if status != errSecItemNotFound { return false }
        var add = query
        add[kSecValueData as String] = data
        add[kSecAttrAccessible as String] = kSecAttrAccessibleAfterFirstUnlock
        return SecItemAdd(add as CFDictionary, nil) == errSecSuccess
    }

    private func promptAndStoreTailscaleCredential() -> Bool {
        let alert = NSAlert()
        alert.messageText = "ChatGPT Drop — Remote access"
        alert.informativeText = "Introdu cheia Tailscale de autentificare (tskey-auth-…). Va fi salvată numai în macOS Keychain și nu este inclusă în aplicație sau installer."
        alert.addButton(withTitle: "Save & Test")
        alert.addButton(withTitle: "Cancel")
        let field = NSSecureTextField(frame: NSRect(x: 0, y: 0, width: 360, height: 24))
        field.placeholderString = "tskey-auth-…"
        alert.accessoryView = field
        NSApp.activate(ignoringOtherApps: true)
        guard alert.runModal() == .alertFirstButtonReturn else { return false }
        let value = field.stringValue.trimmingCharacters(in: .whitespacesAndNewlines)
        field.stringValue = ""
        guard value.hasPrefix("tskey-auth-") else {
            showAlert(title: "ChatGPT Drop", message: "Cheia introdusă nu este un Tailscale auth key valid (prefix tskey-auth-).")
            return false
        }
        let ok = saveTailscaleCredential(value)
        if !ok {
            showAlert(title: "ChatGPT Drop", message: "Nu am putut salva cheia Tailscale în Keychain.")
        }
        return ok
    }

    @objc private func configureTailscale() {
        guard promptAndStoreTailscaleCredential() else { return }
        remoteAccessItem.title = "Remote access: Testing…"
        runCoreCommand("remote-probe")
        DispatchQueue.main.asyncAfter(deadline: .now() + 2.0) { [weak self] in
            self?.refreshRemoteAccess()
        }
    }

    private func refreshRemoteAccess() {
        var label = "Remote access: Not configured"
        if let data = try? Data(contentsOf: remoteAccessURL),
           let object = try? JSONSerialization.jsonObject(with: data) as? [String: Any],
           let state = object["state"] as? String {
            switch state {
            case "connected": label = "Remote access: Connected"
            case "connecting": label = "Remote access: Connecting…"
            case "configured": label = "Remote access: Configured"
            case "error": label = "Remote access: Error"
            default: label = "Remote access: Not configured"
            }
        } else if fm.fileExists(atPath: tailscaleStateURL.path) {
            label = "Remote access: Configured"
        } else if tailscaleCredentialExists() {
            label = "Remote access: Ready to enroll"
        }
        remoteAccessItem.title = label
    }

    private func setStartAtLogin(_ enabled: Bool) {
        if !enabled {
            try? fm.removeItem(at: launchAgentURL)
            loginItem.state = .off
            return
        }
        guard let executable = Bundle.main.executableURL?.path else { return }
        let payload: [String: Any] = [
            "Label": "com.stefanalmare.chatgpt-drop-app",
            "ProgramArguments": [executable],
            "RunAtLoad": true,
            "KeepAlive": true,
            "LimitLoadToSessionType": "Aqua",
        ]
        do {
            try fm.createDirectory(at: launchAgentURL.deletingLastPathComponent(), withIntermediateDirectories: true)
            let data = try PropertyListSerialization.data(fromPropertyList: payload, format: .xml, options: 0)
            try data.write(to: launchAgentURL, options: .atomic)
            loginItem.state = .on
        } catch {
            NSSound.beep()
        }
    }

    @objc private func toggleStartAtLogin() {
        setStartAtLogin(!fm.fileExists(atPath: launchAgentURL.path))
    }

    @objc private func quitApp() {
        terminating = true
        timer?.invalidate()

        let uid = getuid()
        for label in [
            "com.stefanalmare.chatgpt-drop",
            "com.stefanalmare.chatgpt-drop-menu",
        ] {
            runQuietAndWait("/bin/launchctl", ["bootout", "gui/\(uid)/\(label)"])
        }

        if let task = coreProcess, task.isRunning {
            task.terminate()
            let deadline = Date().addingTimeInterval(1.0)
            while task.isRunning && Date() < deadline {
                Thread.sleep(forTimeInterval: 0.05)
            }
            if task.isRunning {
                kill(task.processIdentifier, SIGKILL)
            }
        }

        let patterns = [
            "/Applications/ChatGPT Drop.app/Contents/Resources/chatgpt-drop-core",
            "Library/Application Support/ChatGPT Drop/venv/bin/python",
            "Library/Application Support/ChatGPT Drop/chatgpt_drop.py",
            "Library/Application Support/chatgpt-drop/runtime/venv/bin/python",
            "Library/Application Support/chatgpt-drop/runtime/chatgpt_drop.py",
            "Library/Application Support/chatgpt-drop/runtime/core_launcher.py",
            "/ChatGPT Drop/ChatGPTDropMenu",
            "embedded-tailscale/bin/chatgpt-drop-tsnet",
        ]
        for pattern in patterns {
            runQuietAndWait("/usr/bin/pkill", ["-TERM", "-f", pattern])
        }
        Thread.sleep(forTimeInterval: 0.15)
        for pattern in patterns {
            runQuietAndWait("/usr/bin/pkill", ["-KILL", "-f", pattern])
        }

        runQuietAndWait("/bin/launchctl", ["bootout", "gui/\(uid)/com.stefanalmare.chatgpt-drop-app"])
        NSApp.terminate(nil)
    }

    private func startCoreIfNeeded() {
        if terminating || Date() < nextStart { return }
        if let task = coreProcess, task.isRunning { return }
        if installerToken != nil && startupAttempted { return }
        guard let identity = try? SMBIdentity.load(configURL) else {
            startup.publish("CORE_START_FAILED", error: "CONFIG_ACCOUNT_INVALID")
            return
        }
        guard credentialExists() else {
            startup.publish("CREDENTIAL_NOT_FOUND")
            return
        }
        guard fm.isExecutableFile(atPath: coreURL.path) else {
            startup.publish("CORE_START_FAILED", error: "HELPER_MISSING")
            return
        }
        startupAttempted = true
        startup.publish("CREDENTIAL_AVAILABLE")
        let task = Process()
        task.executableURL = coreURL
        task.arguments = ["run"]
        var env = utf8Environment()
        env["HOME"] = home.path
        env["CHATGPT_DROP_STARTUP_TOKEN"] = startup.token
        env["CHATGPT_DROP_SMB_ACCOUNT"] = identity.account
        task.environment = env
        task.standardOutput = FileHandle.nullDevice
        task.standardError = FileHandle.nullDevice
        task.terminationHandler = { [weak self] ended in
            DispatchQueue.main.async {
                guard let self else { return }
                self.startup.publish("CORE_EXITED", pid: ended.processIdentifier, exit: ended.terminationStatus)
                self.nextStart = Date().addingTimeInterval(2.0)
            }
        }
        do {
            try task.run()
            coreProcess = task
            startup.publish("HELPER_STARTED", pid: task.processIdentifier)
        } catch {
            startup.publish("CORE_START_FAILED", error: "HELPER_EXEC_FAILED")
            nextStart = Date().addingTimeInterval(2.0)
        }
    }

    private func statusColor(_ state: String) -> NSColor {
        switch state {
        case "ready": return .systemGreen
        case "uploading": return .systemBlue
        case "waiting": return .systemYellow
        case "error": return .systemRed
        default: return .systemGray
        }
    }

    private func stateLabel(_ state: String) -> String {
        switch state {
        case "ready": return "READY — PASTE NOW"
        case "uploading": return "UPLOADING / VERIFYING"
        case "waiting": return "WAITING FOR COPY"
        case "error": return "ERROR / RETRYING"
        case "idle": return "IDLE"
        default: return state.uppercased()
        }
    }

    private func updateDot(state: String) {
        guard let button = statusItem.button else { return }
        let attrs: [NSAttributedString.Key: Any] = [
            .foregroundColor: statusColor(state),
            .font: NSFont.systemFont(ofSize: 15, weight: .bold),
        ]
        button.attributedTitle = NSAttributedString(string: "●", attributes: attrs)
        button.toolTip = "ChatGPT Drop — \(stateLabel(state))"
    }

    private func readStatus() -> DropStatus? {
        guard let data = try? Data(contentsOf: statusURL) else { return nil }
        return try? JSONDecoder().decode(DropStatus.self, from: data)
    }

    @objc private func refresh() {
        startCoreIfNeeded()
        refreshRemoteAccess()
        guard let status = readStatus() else {
            updateDot(state: "starting")
            headerItem.title = "ChatGPT Drop — STARTING"
            detailItem.title = credentialExists() ? "Waiting for core status…" : "SMB credential is not configured"
            progressItem.title = ""
            batchItem.title = ""
            copyItem.isEnabled = false
            acknowledgeItem.isEnabled = false
            return
        }

        updateDot(state: status.state)
        headerItem.title = "ChatGPT Drop — \(stateLabel(status.state))"
        detailItem.title = status.message ?? ""
        let total = status.files_total ?? 0
        let verified = status.files_verified ?? 0
        progressItem.title = total > 0 ? "Files: \(verified)/\(total) verified" : ""
        if let batch = status.batch, !batch.isEmpty {
            batchItem.title = "Batch: \(batch)"
        } else if let device = status.device_id, !device.isEmpty {
            batchItem.title = "Device: \(device)"
        } else {
            batchItem.title = ""
        }
        copyItem.isEnabled = status.last_ready_available ?? false
        acknowledgeItem.isEnabled = status.state == "ready"

        if status.state == "ready" {
            purgeProcessedQueueCopies()
            if previousState != "ready" { notifyReady(files: total) }
        }
        previousState = status.state
    }

    private func purgeProcessedQueueCopies() {
        guard !fm.fileExists(atPath: journalURL.path) else { return }
        for category in categories {
            let dir = dropURL.appendingPathComponent(category)
            guard let children = try? fm.contentsOfDirectory(at: dir, includingPropertiesForKeys: nil) else { continue }
            for child in children {
                try? fm.removeItem(at: child)
            }
        }
    }

    private func notifyReady(files: Int) {
        NSSound.beep()
        let countText = files == 1 ? "1 file is" : "\(files) files are"
        let script = "display notification \"\(countText) verified on TrueNAS. Paste into ChatGPT.\" with title \"ChatGPT Drop — READY\" sound name \"Glass\""
        let task = Process()
        task.executableURL = URL(fileURLWithPath: "/usr/bin/osascript")
        task.arguments = ["-e", script]
        try? task.run()
    }

    private func notifyQueued(files: Int) {
        let countText = files == 1 ? "1 file queued" : "\(files) files queued"
        let script = "display notification \"\(countText) for TrueNAS upload.\" with title \"ChatGPT Drop\""
        let task = Process()
        task.executableURL = URL(fileURLWithPath: "/usr/bin/osascript")
        task.arguments = ["-e", script]
        try? task.run()
    }

    private func runCoreCommand(_ command: String) {
        guard fm.isExecutableFile(atPath: coreURL.path) else { NSSound.beep(); return }
        let task = Process()
        task.executableURL = coreURL
        task.arguments = [command]
        task.environment = utf8Environment()
        task.standardOutput = FileHandle.nullDevice
        task.standardError = FileHandle.nullDevice
        try? task.run()
    }

    @objc private func copyAgain() {
        runCoreCommand("copy-last")
        DispatchQueue.main.asyncAfter(deadline: .now() + 0.4) { [weak self] in self?.refresh() }
    }

    @objc private func acknowledgeReady() {
        runCoreCommand("ack-ready")
        DispatchQueue.main.asyncAfter(deadline: .now() + 0.4) { [weak self] in self?.refresh() }
    }

    private func uniqueQueueURL(for name: String) -> URL {
        let original = URL(fileURLWithPath: name)
        let base = original.deletingPathExtension().lastPathComponent
        let ext = original.pathExtension
        var candidate = dropURL.appendingPathComponent(name)
        var index = 1
        while fm.fileExists(atPath: candidate.path) {
            let nextName = ext.isEmpty ? "\(base) (\(index))" : "\(base) (\(index)).\(ext)"
            candidate = dropURL.appendingPathComponent(nextName)
            index += 1
        }
        return candidate
    }

    private func stageFinderFiles(_ urls: [URL]) throws {
        try ensureCoreConfig()
        var imported = 0

        for source in urls {
            let values = try source.resourceValues(forKeys: [.isRegularFileKey, .isDirectoryKey])
            guard values.isRegularFile == true, values.isDirectory != true else { continue }

            let destination = uniqueQueueURL(for: source.lastPathComponent)
            let temporary = dropURL.appendingPathComponent(".incoming-\(UUID().uuidString)")

            do {
                try fm.copyItem(at: source, to: temporary)
                try fm.moveItem(at: temporary, to: destination)
                imported += 1
            } catch {
                try? fm.removeItem(at: temporary)
                throw error
            }
        }

        guard imported > 0 else {
            throw NSError(
                domain: "ChatGPTDrop",
                code: 1,
                userInfo: [NSLocalizedDescriptionKey: "Selecția nu conține fișiere obișnuite."]
            )
        }

        DispatchQueue.main.async { [weak self] in
            self?.notifyQueued(files: imported)
            self?.refresh()
        }
    }

    @objc(sendToChatGPTDrop:userData:error:)
    func sendToChatGPTDrop(
        _ pboard: NSPasteboard,
        userData: String,
        error: AutoreleasingUnsafeMutablePointer<NSString?>
    ) {
        let objects = pboard.readObjects(
            forClasses: [NSURL.self],
            options: [.urlReadingFileURLsOnly: true]
        ) ?? []

        let urls: [URL] = objects.compactMap { object in
            if let url = object as? URL { return url }
            if let nsurl = object as? NSURL { return nsurl as URL }
            return nil
        }.filter { $0.isFileURL }

        guard !urls.isEmpty else {
            error.pointee = "ChatGPT Drop nu a primit niciun fișier din Finder." as NSString
            return
        }

        if !credentialExists() {
            error.pointee = "Configurează mai întâi parola SMB din meniul ChatGPT Drop." as NSString
            DispatchQueue.main.async { [weak self] in
                _ = self?.promptAndStoreCredential()
            }
            return
        }

        importQueue.async { [weak self] in
            guard let self else { return }
            do {
                try self.stageFinderFiles(urls)
            } catch {
                DispatchQueue.main.async {
                    self.showAlert(title: "ChatGPT Drop", message: "Importul din Finder a eșuat: \(error.localizedDescription)")
                }
            }
        }
    }

    private func showAlert(title: String, message: String) {
        let alert = NSAlert()
        alert.messageText = title
        alert.informativeText = message
        alert.addButton(withTitle: "OK")
        NSApp.activate(ignoringOtherApps: true)
        alert.runModal()
    }

    @objc private func openLog() {
        if fm.fileExists(atPath: logURL.path) {
            NSWorkspace.shared.open(logURL)
        } else {
            NSSound.beep()
        }
    }
}

@main
struct ChatGPTDropMain {
    static func main() {
        let app = NSApplication.shared
        let delegate = AppDelegate()
        app.delegate = delegate
        app.run()
    }
}
