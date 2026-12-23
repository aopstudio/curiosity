import Capacitor
import UIKit

// Expose only a user-mediated export. The web view cannot name or read arbitrary files.
@objc(CuriosityBackupPlugin)
public final class CuriosityBackupPlugin: CAPPlugin, CAPBridgedPlugin, UIDocumentPickerDelegate {
    public let identifier = "CuriosityBackupPlugin"
    public let jsName = "CuriosityBackup"
    public let pluginMethods: [CAPPluginMethod] = [
        CAPPluginMethod(name: "save", returnType: CAPPluginReturnPromise)
    ]
    private let folder = FileManager.default.temporaryDirectory.appendingPathComponent("CuriosityExport", isDirectory: true)
    private var pending: CAPPluginCall?

    public override func load() {
        // Remove a staging copy left by a process that exited in the picker.
        try? FileManager.default.removeItem(at: folder)
    }

    @objc public func save(_ call: CAPPluginCall) {
        guard let json = call.getString("json"), !json.isEmpty else {
            call.reject("备份为空")
            return
        }
        DispatchQueue.main.async {
            guard let controller = self.bridge?.viewController,
                  controller.presentedViewController == nil, self.pending == nil else {
                call.reject("请先关闭当前窗口再导出")
                return
            }
            self.pending = call
            let file = self.folder.appendingPathComponent("Curiosity-\(Int(Date().timeIntervalSince1970)).json")
            DispatchQueue.global(qos: .userInitiated).async {
                do {
                    try FileManager.default.createDirectory(at: self.folder, withIntermediateDirectories: true)
                    try Data(json.utf8).write(to: file, options: [.atomic, .completeFileProtection])
                    DispatchQueue.main.async {
                        let picker = UIDocumentPickerViewController(forExporting: [file], asCopy: true)
                        picker.delegate = self
                        controller.present(picker, animated: true)
                    }
                } catch {
                    DispatchQueue.main.async { self.finish(saved: false, failed: true) }
                }
            }
        }
    }

    public func documentPicker(_ controller: UIDocumentPickerViewController, didPickDocumentsAt urls: [URL]) {
        finish(saved: !urls.isEmpty)
    }

    public func documentPickerWasCancelled(_ controller: UIDocumentPickerViewController) {
        finish(saved: false)
    }

    private func finish(saved: Bool, failed: Bool = false) {
        try? FileManager.default.removeItem(at: folder)
        if failed { pending?.reject("无法写入备份，请检查剩余空间") }
        else { pending?.resolve(["saved": saved]) }
        pending = nil
    }
}
