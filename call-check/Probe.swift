import XCTest
@testable import PlatformWindows

final class CallRoleProbeTests: XCTestCase {
    func testNativeAdapter() {
        let api = SystemWindowsCaptureRegistry()
        #if CALL_TEST_FIXTURE
        let expected: [String?] = ["C", "R", "", nil, String(repeating: "C", count: 511), "", "", nil, nil, nil, "", "C"]
        for (index, answer) in expected.enumerated() {
            let actual = api.defaultCommunicationsID(capture: index != 1)
            XCTAssertTrue(actual == answer, "Unexpected response at step \(index + 1)")
        }
        #else
        for capture in [true, false] {
            for _ in 0 ..< 2 {
                let id = api.defaultCommunicationsID(capture: capture)
                let state = id.map { $0.isEmpty ? "absent" : "found" } ?? "unavailable"
                print("Call role", capture ? "capture" : "render", state)
                if let id { XCTAssertLessThan(id.utf16.count, 512) }
            }
        }
        #endif
    }
}
