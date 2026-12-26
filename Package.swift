// swift-tools-version:6.0
import PackageDescription
let package = Package(
    name: "FileSorter", platforms: [.macOS(.v14)],
    targets: [
        .target(name: "SorterCore"),
        .executableTarget(name: "FileSorter", dependencies: ["SorterCore"]),
        .testTarget(name: "SorterCoreTests", dependencies: ["SorterCore"]),
    ],
    swiftLanguageModes: [.v5]
)
