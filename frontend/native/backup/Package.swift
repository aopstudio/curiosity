// swift-tools-version: 5.9
import PackageDescription

let package = Package(
    name: "CuriosityBackup",
    platforms: [.iOS(.v15)],
    products: [.library(name: "CuriosityBackup", targets: ["CuriosityBackup"])],
    dependencies: [.package(url: "https://github.com/ionic-team/capacitor-swift-pm.git", from: "8.0.0")],
    targets: [
        .target(name: "CuriosityBackup",
                dependencies: [.product(name: "Capacitor", package: "capacitor-swift-pm")],
                path: "ios/Sources/CuriosityBackup")
    ]
)
