// Private helper for the signed macOS distribution. No password in argv.
import Foundation
import Security
import LocalAuthentication

let context = LAContext()
context.interactionNotAllowed = true

let args = CommandLine.arguments
guard args.count == 3,
      args[2].range(of: "^[0-9a-f]{32}\\.mc_(bootstrap|(app|temporal|visibility)_(runtime|migrator))$",
                    options: .regularExpression) != nil else { exit(2) }

var query: [String: Any] = [
    kSecClass as String: kSecClassGenericPassword,
    kSecAttrService as String: "MemoryCurator.PostgreSQL.v1",
    kSecAttrAccount as String: args[2],
    kSecAttrSynchronizable as String: false,
    kSecUseAuthenticationContext as String: context
]
switch args[1] {
case "add":
    let bytes = FileHandle.standardInput.readDataToEndOfFile()
    guard bytes.count == 64 else { exit(2) }
    query[kSecValueData as String] = bytes
    guard SecItemAdd(query as CFDictionary, nil) == errSecSuccess else { exit(3) }
case "get":
    query[kSecReturnData as String] = true
    query[kSecMatchLimit as String] = kSecMatchLimitOne
    var item: CFTypeRef?
    guard SecItemCopyMatching(query as CFDictionary, &item) == errSecSuccess,
          let bytes = item as? Data else { exit(3) }
    FileHandle.standardOutput.write(bytes)
default:
    exit(2)
}
