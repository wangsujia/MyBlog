import AppKit
import Foundation

// Native arm64 macOS launcher for Ink & Systems Blog Writing Studio.
// Avoids Rosetta/x86_64 fallback that happens with shell-script .app bundles.

let projectDir = ProcessInfo.processInfo.environment["INK_PROJECT_DIR"]
    ?? (Bundle.main.object(forInfoDictionaryKey: "InkProjectDir") as? String)
    ?? "/Users/wangsujia/MyBlog"

let port = ProcessInfo.processInfo.environment["INK_STUDIO_PORT"]
    ?? (Bundle.main.object(forInfoDictionaryKey: "InkStudioPort") as? String)
    ?? "8787"

let studioURLString = "http://127.0.0.1:\(port)/studio"
let statusURLString = "http://127.0.0.1:\(port)/api/status"
let logFilePath = "/tmp/ink-and-systems-studio.log"

let ephemeralSession = URLSession(configuration: .ephemeral)

func isServerRunning() -> Bool {
    guard let url = URL(string: statusURLString) else { return false }
    var req = URLRequest(url: url)
    req.timeoutInterval = 0.8
    let sem = DispatchSemaphore(value: 0)
    var ok = false
    let task = ephemeralSession.dataTask(with: req) { _, resp, err in
        if err == nil, let http = resp as? HTTPURLResponse, http.statusCode == 200 {
            ok = true
        }
        sem.signal()
    }
    task.resume()
    _ = sem.wait(timeout: .now() + 1.0)
    return ok
}

func findPython3() -> String? {
    let fm = FileManager.default
    let candidates = [
        "/Library/Developer/CommandLineTools/Library/Frameworks/Python3.framework/Versions/3.9/bin/python3",
        "/Users/wangsujia/AI_Projects/miniconda3/bin/python3",
        "/opt/homebrew/bin/python3",
        "/usr/local/bin/python3",
        "/usr/bin/python3"
    ]
    for path in candidates where fm.isExecutableFile(atPath: path) {
        return path
    }
    return nil
}

func showAlert(title: String, message: String) {
    let app = NSApplication.shared
    app.setActivationPolicy(.accessory)
    app.activate(ignoringOtherApps: true)
    let alert = NSAlert()
    alert.messageText = title
    alert.informativeText = message
    alert.alertStyle = .warning
    alert.addButton(withTitle: "确定")
    alert.runModal()
}

if !isServerRunning() {
    let fm = FileManager.default
    guard fm.fileExists(atPath: "\(projectDir)/blog.py") else {
        showAlert(title: "未找到博客项目目录", message: "路径不存在或缺少 blog.py：\n\(projectDir)")
        exit(1)
    }
    guard let pythonPath = findPython3() else {
        showAlert(title: "未找到 Python 3", message: "启动 Ink & Systems 写作台需要 python3。")
        exit(1)
    }

    // Create/truncate log file
    fm.createFile(atPath: logFilePath, contents: nil, attributes: nil)
    guard let logHandle = FileHandle(forWritingAtPath: logFilePath) else {
        showAlert(title: "无法创建日志文件", message: logFilePath)
        exit(1)
    }

    let proc = Process()
    proc.executableURL = URL(fileURLWithPath: pythonPath)
    proc.arguments = [
        "\(projectDir)/blog.py",
        "studio",
        "--target", "internal",
        "--host", "127.0.0.1",
        "--port", port
    ]
    proc.currentDirectoryURL = URL(fileURLWithPath: projectDir)
    proc.standardInput = FileHandle.nullDevice
    proc.standardOutput = logHandle
    proc.standardError = logHandle

    var env = ProcessInfo.processInfo.environment
    env["PATH"] = "/usr/bin:/bin:/usr/sbin:/sbin:/usr/local/bin:/opt/homebrew/bin"
    env["PYTHONUNBUFFERED"] = "1"
    proc.environment = env

    do {
        try proc.run()
    } catch {
        showAlert(title: "启动写作台失败", message: error.localizedDescription)
        exit(1)
    }

    // Wait up to 6 seconds for server readiness
    var ready = false
    for _ in 0..<30 {
        if isServerRunning() {
            ready = true
            break
        }
        usleep(200_000)
    }

    if !ready {
        let logText = (try? String(contentsOfFile: logFilePath, encoding: .utf8)) ?? "无日志输出"
        let tail = logText.split(separator: "\n").suffix(10).joined(separator: "\n")
        showAlert(title: "Ink & Systems 启动超时", message: tail)
        exit(1)
    }
}

if ProcessInfo.processInfo.environment["INK_NO_OPEN"] != "1", let url = URL(string: studioURLString) {
    NSWorkspace.shared.open(url)
}
