// swift-tools-version:5.9

import Foundation
import PackageDescription

#if os(macOS)
let portableOnly = ProcessInfo.processInfo.environment["LOOM_PORTABLE"] == "1"
#else
let portableOnly = true
#endif
let linkage: Product.Library.LibraryType? = portableOnly ? nil : .dynamic

let windows = Target.target(name: "PlatformWindows", dependencies: ["PlatformServices"])
#if os(Windows)
windows.dependencies.append("CWindowsAudio")
windows.swiftSettings = [.define("WINDOWS_CALL_AUDIO")]
#endif

let package = Package(
    name: "PlatformServices",
    platforms: [.macOS(.v10_13)],
    products: [
        .library(name: "PlatformServices", type: linkage, targets: ["PlatformServices"]),
        .library(name: "PlatformLinux", targets: ["PlatformLinux"]),
        .library(name: "PlatformWindows", targets: ["PlatformWindows"]),
        .library(name: "IsolatedServiceFixtures", targets: ["IsolatedServiceFixtures"]),
    ],
    targets: [
        .target(name: "PlatformServices"),
        .target(name: "PlatformLinux", dependencies: ["PlatformServices"]),
        windows,
        .target(name: "IsolatedServiceFixtures", path: "Tests/IsolatedServiceFixtures"),
        .testTarget(name: "PlatformServicesTests", dependencies: ["IsolatedServiceFixtures", "PlatformServices"]),
        .testTarget(name: "PlatformLinuxTests", dependencies: ["PlatformLinux", "PlatformServices"], exclude: ["Fixtures"]),
        .testTarget(name: "PlatformWindowsTests", dependencies: ["PlatformServices", "PlatformWindows"]),
    ]
)

#if os(Windows)
package.targets.append(.target(name: "CWindowsAudio", linkerSettings: [.linkedLibrary("ole32")]))
#endif
