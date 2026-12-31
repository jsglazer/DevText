// swift-tools-version:6.2
import PackageDescription

let package = Package(
    name: "DevText",
    platforms: [.macOS(.v14)],
    dependencies: [
        .package(url: "https://github.com/migueldeicaza/SwiftTerm", exact: "1.99.6"),
        .package(url: "https://github.com/jsglazer/devstyle", exact: "1.0.10"),
    ],
    targets: [
        .target(name: "DevTextCore"),
        .executableTarget(
            name: "DevText",
            dependencies: [
                "DevTextCore",
                .product(name: "SwiftTerm", package: "SwiftTerm"),
                .product(name: "DevStyleKit", package: "devstyle"),
            ]
        ),
        .testTarget(name: "DevTextCoreTests", dependencies: ["DevTextCore"]),
    ],
    swiftLanguageModes: [.v6]
)
