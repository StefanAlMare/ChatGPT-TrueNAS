import AppKit
import Foundation
import Darwin

final class InstallerController: NSObject, NSApplicationDelegate {
    private let fm = FileManager.default
    private let installedURL = URL(fileURLWithPath: "/Applications/ChatGPT Drop.app")
    private var window: NSWindow!
    private var statusLabel: NSTextField!
    private var detailLabel: NSTextField!
    private var outputView: NSTextView!
    private var installButton: NSButton!
    private var updateButton: NSButton!
    private var uninstallButton: NSButton!
    private var quitButton: NSButton!
    private var busy = false

    private lazy var resourcesURL: URL = {
        guard let url = Bundle.main.resourceURL else { fatalError("Missing installer resources") }
        return url
    }()

    private lazy var payloadURL = resourcesURL.appendingPathComponent("ChatGPT Drop.app")
    private lazy var installHelperURL = resourcesURL.appendingPathComponent("install_or_update.command")
    private lazy var uninstallHelperURL = resourcesURL.appendingPathComponent("uninstall.command")

    func applicationDidFinishLaunching(_ notification: Notification) {
        NSApp.setActivationPolicy(.regular)
        buildWindow()
        refreshState()
        window.makeKeyAndOrderFront(nil)
        NSApp.activate(ignoringOtherApps: true)
    }

    private func buildWindow() {
        let frame = NSRect(x: 0, y: 0, width: 620, height: 470)
        window = NSWindow(
            contentRect: frame,
            styleMask: [.titled, .closable, .miniaturizable],
            backing: .buffered,
            defer: false
        )
        window.center()
        window.title = "ChatGPT Drop Installer"
        window.isReleasedWhenClosed = false

        guard let content = window.contentView else { return }

        let title = NSTextField(labelWithString: "ChatGPT Drop")
        title.font = NSFont.systemFont(ofSize: 26, weight: .semibold)
        title.frame = NSRect(x: 28, y: 410, width: 400, height: 34)
        content.addSubview(title)

        statusLabel = NSTextField(labelWithString: "Checking installation…")
        statusLabel.font = NSFont.systemFont(ofSize: 15, weight: .medium)
        statusLabel.frame = NSRect(x: 30, y: 380, width: 560, height: 24)
        content.addSubview(statusLabel)

        detailLabel = NSTextField(wrappingLabelWithString: "")
        detailLabel.frame = NSRect(x: 30, y: 335, width: 560, height: 42)
        content.addSubview(detailLabel)

        installButton = NSButton(title: "Install", target: self, action: #selector(installAction))
        installButton.bezelStyle = .rounded
        installButton.frame = NSRect(x: 30, y: 290, width: 150, height: 34)
        content.addSubview(installButton)

        updateButton = NSButton(title: "Update", target: self, action: #selector(updateAction))
        updateButton.bezelStyle = .rounded
        updateButton.frame = NSRect(x: 195, y: 290, width: 150, height: 34)
        content.addSubview(updateButton)

        uninstallButton = NSButton(title: "Uninstall", target: self, action: #selector(uninstallAction))
        uninstallButton.bezelStyle = .rounded
        uninstallButton.frame = NSRect(x: 360, y: 290, width: 150, height: 34)
        content.addSubview(uninstallButton)

        let scroll = NSScrollView(frame: NSRect(x: 30, y: 70, width: 560, height: 200))
        scroll.hasVerticalScroller = true
        scroll.borderType = .bezelBorder
        outputView = NSTextView(frame: scroll.bounds)
        outputView.isEditable = false
        outputView.isSelectable = true
        outputView.font = NSFont.monospacedSystemFont(ofSize: 11, weight: .regular)
        outputView.string = "Ready.\n"
        scroll.documentView = outputView
        content.addSubview(scroll)

        quitButton = NSButton(title: "Quit Installer", target: self, action: #selector(quitInstaller))
        quitButton.bezelStyle = .rounded
        quitButton.frame = NSRect(x: 440, y: 22, width: 150, height: 32)
        content.addSubview(quitButton)
    }

    private func installedVersion() -> String? {
        let plist = installedURL.appendingPathComponent("Contents/Info.plist")
        guard let dict = NSDictionary(contentsOf: plist),
              let short = dict["CFBundleShortVersionString"] as? String else { return nil }
        let build = dict["CFBundleVersion"] as? String
        if let build, !build.isEmpty { return "\(short) (build \(build))" }
        return short
    }

    private func payloadVersion() -> String? {
        let plist = payloadURL.appendingPathComponent("Contents/Info.plist")
        guard let dict = NSDictionary(contentsOf: plist),
              let short = dict["CFBundleShortVersionString"] as? String else { return nil }
        let build = dict["CFBundleVersion"] as? String
        if let build, !build.isEmpty { return "\(short) (build \(build))" }
        return short
    }

    private func refreshState() {
        let installed = fm.fileExists(atPath: installedURL.path)
        let target = payloadVersion() ?? "unknown"
        if installed {
            statusLabel.stringValue = "Installed: \(installedVersion() ?? "unknown")"
            detailLabel.stringValue = "Installer payload: \(target). Finder: right-click → Quick Actions → Send to ChatGPT Drop. Update and Uninstall request administrator authorization."
        } else {
            statusLabel.stringValue = "ChatGPT Drop is not installed"
            detailLabel.stringValue = "Installer payload: \(target). Finder: right-click → Quick Actions → Send to ChatGPT Drop. Install requests administrator authorization."
        }
        installButton.isEnabled = !installed && !busy
        updateButton.isEnabled = installed && !busy
        uninstallButton.isEnabled = installed && !busy
        quitButton.isEnabled = !busy
    }

    private func appendOutput(_ text: String) {
        DispatchQueue.main.async {
            self.outputView.string += text
            self.outputView.scrollToEndOfDocument(nil)
        }
    }

    private func confirm(title: String, message: String, destructive: Bool = false) -> Bool {
        let alert = NSAlert()
        alert.messageText = title
        alert.informativeText = message
        alert.alertStyle = destructive ? .warning : .informational
        alert.addButton(withTitle: destructive ? "Uninstall" : "Continue")
        alert.addButton(withTitle: "Cancel")
        return alert.runModal() == .alertFirstButtonReturn
    }

    private func shellQuote(_ value: String) -> String {
        return "'" + value.replacingOccurrences(of: "'", with: "'\\''") + "'"
    }

    private func appleScriptString(_ value: String) -> String {
        return "\"" + value
            .replacingOccurrences(of: "\\", with: "\\\\")
            .replacingOccurrences(of: "\"", with: "\\\"") + "\""
    }

    private func runHelper(_ url: URL, operation: String) {
        guard !busy else { return }
        guard fm.isExecutableFile(atPath: url.path) else {
            appendOutput("ERROR: helper is missing or not executable: \(url.path)\n")
            return
        }

        busy = true
        refreshState()
        appendOutput("\n=== \(operation) ===\n")
        appendOutput("macOS may ask for an administrator password. ChatGPT Drop does not store it.\n")

        let targetUser = NSUserName()
        let targetHome = NSHomeDirectory()
        let targetUID = getuid()
        let command = [
            "/usr/bin/env",
            "CHATGPT_DROP_TARGET_USER=\(shellQuote(targetUser))",
            "CHATGPT_DROP_TARGET_HOME=\(shellQuote(targetHome))",
            "CHATGPT_DROP_TARGET_UID=\(targetUID)",
            "LANG=en_US.UTF-8",
            "LC_ALL=en_US.UTF-8",
            "LC_CTYPE=UTF-8",
            "/bin/zsh",
            shellQuote(url.path),
            "2>&1"
        ].joined(separator: " ")

        let script = "do shell script \(appleScriptString(command)) with administrator privileges"
        let task = Process()
        task.executableURL = URL(fileURLWithPath: "/usr/bin/osascript")
        task.arguments = ["-e", script]

        let transcript = OperationTranscript()
        let pipe = Pipe()
        task.standardOutput = pipe
        task.standardError = pipe

        let outputFinished = DispatchGroup()
        outputFinished.enter()
        task.terminationHandler = { [weak self] process in
            outputFinished.wait()
            DispatchQueue.main.async {
                guard let self else { return }
                self.busy = false
                self.appendOutput("\nEXIT_CODE=\(process.terminationStatus)\n")
                self.refreshState()
                let alert = NSAlert()
                let outcome = InstallerOutcome(exitCode: process.terminationStatus, transcript: transcript.text)
                switch outcome {
                case .configurationRequired:
                    alert.messageText = "Installed — configuration required"
                    alert.informativeText = "Configure the NAS profile and its SMB credential before starting transfers. Engine startup has not been verified."
                    alert.alertStyle = .warning
                case .verified:
                    alert.messageText = "\(operation) completed"
                    alert.informativeText = "The application and Python engine started and responded successfully."
                    alert.alertStyle = .informational
                case .completed:
                    alert.messageText = "\(operation) completed"
                    alert.informativeText = "The operation completed successfully."
                    alert.alertStyle = .informational
                case .failed:
                    alert.messageText = "\(operation) failed"
                    alert.informativeText = "See the installer log for the exact startup failure and rollback result."
                    alert.alertStyle = .critical
                }
                alert.runModal()
            }
        }

        do {
            try task.run()
            DispatchQueue.global(qos: .utility).async { [weak self] in
                let data = pipe.fileHandleForReading.readDataToEndOfFile()
                transcript.append(data)
                self?.appendOutput(String(decoding: data, as: UTF8.self))
                outputFinished.leave()
            }
        } catch {
            outputFinished.leave()
            busy = false
            refreshState()
            appendOutput("ERROR: \(error.localizedDescription)\n")
        }
    }

    @objc private func installAction() {
        guard !fm.fileExists(atPath: installedURL.path) else { refreshState(); return }
        guard confirm(title: "Install ChatGPT Drop", message: "Install ChatGPT Drop into /Applications and start it? macOS will request administrator authorization.") else { return }
        runHelper(installHelperURL, operation: "Install")
    }

    @objc private func updateAction() {
        guard fm.fileExists(atPath: installedURL.path) else { refreshState(); return }
        guard confirm(title: "Update ChatGPT Drop", message: "Safely stop the current version, replace it, verify it, and start it? macOS will request administrator authorization.") else { return }
        runHelper(installHelperURL, operation: "Update")
    }

    @objc private func uninstallAction() {
        guard fm.fileExists(atPath: installedURL.path) else { refreshState(); return }
        guard confirm(
            title: "Uninstall ChatGPT Drop",
            message: "This removes the application, its runtime and LaunchAgents. User state, logs and the SMB Keychain credential are preserved. macOS will request administrator authorization.",
            destructive: true
        ) else { return }
        runHelper(uninstallHelperURL, operation: "Uninstall")
    }

    @objc private func quitInstaller() {
        NSApp.terminate(nil)
    }
}

@main
struct InstallerMain {
    static func main() {
        let app = NSApplication.shared
        let controller = InstallerController()
        app.delegate = controller
        app.run()
    }
}
