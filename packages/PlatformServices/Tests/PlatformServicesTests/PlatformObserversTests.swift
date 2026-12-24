import PlatformServices
import XCTest

final class PlatformObserversTests: XCTestCase {
    func testCancellingHandlerReleasesNestedObservation() {
        let finished = expectation(description: "nested cancellation and delivery")
        DispatchQueue.global().async {
            let observers = PlatformObservers()
            var innerCalls = 0, outerCalls = 0, otherCalls = 0
            let other = observers.add { otherCalls += 1 }
            var inner: PlatformObservation? = observers.add { innerCalls += 1 }
            let innerIsAlive = { [weak inner] in inner != nil }
            let outer = observers.add { [inner] in
                withExtendedLifetime(inner) { outerCalls += 1 }
            }
            inner = nil
            XCTAssertTrue(innerIsAlive())
            outer.cancel()
            XCTAssertFalse(innerIsAlive())
            outer.cancel()
            withExtendedLifetime(other) { observers.notify() }
            XCTAssertEqual([innerCalls, outerCalls, otherCalls], [0, 0, 1])
            finished.fulfill()
        }
        wait(for: [finished], timeout: 2)
    }

    func testOnlyCurrentObserversAreTold() {
        let observers = PlatformObservers()
        var first = 0, second = 0
        let one = observers.add { first += 1 }
        let two = observers.add { second += 1 }
        observers.notify()
        one.cancel()
        observers.notify()
        XCTAssertEqual([first, second], [1, 2])
        two.cancel()
        observers.notify()
        XCTAssertEqual([first, second], [1, 2])
    }
}
