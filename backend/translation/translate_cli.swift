import Foundation

@main
struct TranslateCLI {
    static func main() {
        let args = CommandLine.arguments
        
        guard args.count == 4 else {
            print("ERROR: Usage: translate_cli <text> <source> <target>", to: &standardError)
            exit(1)
        }
        
        let text = args[1]
        let source = args[2]
        let target = args[3]
        
        // Use macOS `shortcuts` CLI to access Translation
        let script = """
        osascript -e 'tell application "Shortcuts Events"
            run shortcut named "Translate Text" with input "\(text.replacingOccurrences(of: "\"", with: "\\\""))"
        end tell'
        """
        
        let process = Process()
        process.executableURL = URL(fileURLWithPath: "/bin/bash")
        process.arguments = ["-c", script]
        
        let pipe = Pipe()
        process.standardOutput = pipe
        process.standardError = Pipe()
        
        do {
            try process.run()
            process.waitUntilExit()
            
            if process.terminationStatus == 0 {
                let data = pipe.fileHandleForReading.readDataToEndOfFile()
                if let output = String( data, encoding: .utf8)?.trimmingCharacters(in: .whitespacesAndNewlines) {
                    print(output)
                }
            } else {
                print("ERROR: Translation failed", to: &standardError)
                exit(1)
            }
        } catch {
            print("ERROR: \(error)", to: &standardError)
            exit(1)
        }
    }
}

var standardError = FileHandle.standardError

extension FileHandle: TextOutputStream {
    public func write(_ string: String) {
        guard let data = string.data(using: .utf8) else { return }
        self.write(data)
    }
}
