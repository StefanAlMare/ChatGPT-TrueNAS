import Foundation
import Security

struct SMBIdentity {
    static let service = "ChatGPT Drop TrueNAS SMB"
    let account: String
    let server: String

    static func load(_ url: URL) throws -> SMBIdentity {
        let object = try JSONSerialization.jsonObject(with: Data(contentsOf: url))
        guard let config = object as? [String: Any],
              let account = config["username"] as? String,
              !account.trimmingCharacters(in: .whitespacesAndNewlines).isEmpty else {
            throw NSError(domain: "ChatGPTDrop.Startup", code: 1,
                          userInfo: [NSLocalizedDescriptionKey: "Configure the SMB account in config.json."])
        }
        return SMBIdentity(account: account, server: config["server"] as? String ?? "")
    }

    var query: [String: Any] {
        [kSecClass as String: kSecClassGenericPassword,
         kSecAttrService as String: Self.service,
         kSecAttrAccount as String: account]
    }
}

final class StartupRecord {
    let token: String
    let directory: URL
    private var state: [String: Any]

    init(support: URL, token: String) {
        self.token = token
        directory = support.appendingPathComponent("startup").appendingPathComponent(token)
        state = ["token": token, "gui_pid": ProcessInfo.processInfo.processIdentifier]
    }

    func publish(_ phase: String, pid: Int32? = nil, exit: Int32? = nil, error: String? = nil) {
        state["state"] = phase
        state["updated_at"] = Date().timeIntervalSince1970
        if let pid { state["helper_pid"] = pid }
        if let exit { state["exit_status"] = exit }
        if let error { state["error"] = error }
        do {
            try FileManager.default.createDirectory(at: directory, withIntermediateDirectories: true,
                                                   attributes: [.posixPermissions: 0o700])
            let data = try JSONSerialization.data(withJSONObject: state, options: [.sortedKeys])
            try data.write(to: directory.appendingPathComponent("gui.json"), options: .atomic)
        } catch {
            NSLog("ChatGPT Drop startup record could not be written: %@", String(describing: error))
        }
    }
}
