import Foundation
import Security
@main struct IdentityTest {
    static func main() throws {
        let original = URL(fileURLWithPath: CommandLine.arguments[1] + "/account-fixture.json")
        let real = try SMBIdentity.load(original)
        precondition(real.account != "user")
        precondition(real.query[kSecAttrAccount as String] as? String == real.account)
        precondition(real.query[kSecAttrService as String] as? String == "ChatGPT Drop TrueNAS SMB")
        let dir = URL(fileURLWithPath: CommandLine.arguments[1])
        for account in [real.account, "user", "domain\\fixture", "équipe@fixture"] {
            let path = dir.appendingPathComponent("identity-fixture.json")
            try JSONSerialization.data(withJSONObject: ["username": account]).write(to: path)
            let identity = try SMBIdentity.load(path)
            precondition(identity.query[kSecAttrAccount as String] as? String == account)
        }
        for value: Any in [[:], ["username": ""], ["username": " "], ["username": 123], []] {
            let path = dir.appendingPathComponent("invalid-fixture.json")
            try JSONSerialization.data(withJSONObject: value).write(to: path)
            do { _ = try SMBIdentity.load(path); fatalError("Invalid identity accepted") } catch {}
        }
        print("SWIFT_CONFIG_AND_KEYCHAIN_QUERY_IDENTITY=PASS; KEYCHAIN_NOT_ACCESSED")
    }
}
