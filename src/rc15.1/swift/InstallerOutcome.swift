import Foundation

final class OperationTranscript {
    private let lock = NSLock()
    private var data = Data()
    func append(_ chunk: Data) {
        lock.lock()
        defer { lock.unlock() }
        data.append(chunk)
    }
    var text: String {
        lock.lock()
        defer { lock.unlock() }
        return String(decoding: data, as: UTF8.self)
    }
}

enum InstallerOutcome {
    case failed, configurationRequired, verified, completed
    init(exitCode: Int32, transcript: String) {
        if exitCode != 0 {
            self = .failed
        } else if transcript.contains("CHATGPT_DROP_INSTALL_UPDATE=WAITING_FOR_CONFIGURATION") {
            self = .configurationRequired
        } else if transcript.contains("CORE_VERIFIED=PASS") {
            self = .verified
        } else {
            self = .completed
        }
    }
}
