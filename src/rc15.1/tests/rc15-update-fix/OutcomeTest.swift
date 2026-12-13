import Foundation
@main struct OutcomeTest {
    static func main() {
        precondition(InstallerOutcome(exitCode: 0, transcript: "CHATGPT_DROP_INSTALL_UPDATE=WAITING_FOR_CONFIGURATION") == .configurationRequired)
        precondition(InstallerOutcome(exitCode: 0, transcript: "CORE_VERIFIED=PASS\nCHATGPT_DROP_INSTALL_UPDATE=PASS") == .verified)
        precondition(InstallerOutcome(exitCode: 1, transcript: "CORE_VERIFIED=PASS\nINSTALL_UPDATE_FAIL=CORE_EXITED") == .failed)
        precondition(InstallerOutcome(exitCode: 0, transcript: "UNINSTALL=PASS") == .completed)
        print("INSTALLER_OUTCOME_CLASSIFICATION=PASS")
    }
}
