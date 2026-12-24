import XCTest
@testable import PlatformServices

final class PlatformLocationTests: XCTestCase {
    func testCoordinatesOutsideTheGlobeAreRejected() {
        XCTAssertNil(PlatformCoordinate(latitude: 91, longitude: 0))
        XCTAssertNil(PlatformCoordinate(latitude: 0, longitude: -180.5))
        XCTAssertNil(PlatformCoordinate(latitude: .nan, longitude: 0))
        XCTAssertNotNil(PlatformCoordinate(latitude: -90, longitude: 180))
    }

    func testDistanceMatchesTheGreatCircle() throws {
        let moscow = try XCTUnwrap(PlatformCoordinate(latitude: 55.7558, longitude: 37.6173))
        let petersburg = try XCTUnwrap(PlatformCoordinate(latitude: 59.9343, longitude: 30.3351))
        XCTAssertEqual(moscow.distance(to: petersburg), 634_000, accuracy: 3_000)
        XCTAssertEqual(moscow.distance(to: moscow), 0, accuracy: 0.001)
    }

    func testMetricDistancesKeepTheirScaleAndUseLocalNumbers() {
        let german = Locale(identifier: "de_DE"), canadian = Locale(identifier: "en_CA")
        for (meters, expected) in [(0.0, "0 m"), (994, "994 m"), (995, "1,0 km"), (1234, "1,2 km"), (1500, "1,5 km"), (9940, "9,9 km"), (9950, "10 km")] {
            XCTAssertEqual(portableDistanceString(meters: meters, locale: german), expected)
        }
        XCTAssertEqual(portableDistanceString(meters: 2.5, locale: canadian), "2 m")
        XCTAssertEqual(portableDistanceString(meters: 1250, locale: canadian), "1.2 km")
        XCTAssertEqual(portableDistanceString(meters: 1500, locale: canadian), "1.5 km")
        XCTAssertEqual(portableDistanceString(meters: 1500, locale: Locale(identifier: "en")), "1.5 km")
    }

    func testDistancesUseTheFormatRegionForFeetYardsAndMiles() {
        let us = SystemLanguage(preferred: ["en-GB"], formats: "en-US").locale
        let uk = SystemLanguage(preferred: ["en-US"], formats: "en-GB").locale
        XCTAssertEqual(portableDistanceString(meters: 120, locale: us), "394 ft")
        XCTAssertEqual(portableDistanceString(meters: 120, locale: uk), "131 yd")
        XCTAssertEqual(portableDistanceString(meters: 804.671, locale: us), "2640 ft")
        XCTAssertEqual(portableDistanceString(meters: 804.671, locale: uk), "880 yd")
        for locale in [us, uk] {
            XCTAssertEqual(portableDistanceString(meters: 804.672, locale: locale), "0.5 mi")
            XCTAssertEqual(portableDistanceString(meters: 1609.344, locale: locale), "1.0 mi")
            XCTAssertEqual(portableDistanceString(meters: 16012, locale: locale), "9.9 mi")
            XCTAssertEqual(portableDistanceString(meters: 16012.9728, locale: locale), "10 mi")
        }
    }

    #if !canImport(ObjectiveC)
    func testHeadlessDistanceUsesSystemFormats() {
        XCTAssertEqual(Platform.headless().distanceString(meters: 1500), portableDistanceString(meters: 1500, locale: SystemLanguage.current.locale))
    }
    #endif

    func testHeadlessGeocoderAnswersNothing() {
        let platform = Platform.headless()
        var place: PlatformPlace? = PlatformPlace(street: nil, city: "x", country: nil, countryCode: nil, state: nil)
        var answered = false
        _ = platform.geocoder.place(at: PlatformCoordinate(latitude: 1, longitude: 2)!) { place = $0; answered = true }
        XCTAssertTrue(answered)
        XCTAssertNil(place)
        XCTAssertFalse(platform.biometricsAvailable)
        XCTAssertNil(platform.makeMapView(accessibilityLabel: ""))
        XCTAssertNil(platform.makePreviewMap(showsPitchControl: true))
        XCTAssertFalse(platform.distanceString(meters: 1500).isEmpty)
    }

    private let date = Date(timeIntervalSince1970: 1_000)

    func testAPlaceMustBeOnTheGlobe() {
        for (latitude, longitude, accuracy) in [(90.1, 0, 1), (-90.1, 0, 1), (0, 180.1, 1), (0, -180.1, 1), (.nan, 0, 1), (0, .infinity, 1), (0, 0, -1), (0, 0, .nan), (0, 0, .infinity)] as [(Double, Double, Double)] {
            XCTAssertNil(PlatformLocationFix(latitude: latitude, longitude: longitude, accuracy: accuracy, date: date), "\(latitude) \(longitude) \(accuracy)")
        }
        XCTAssertNotNil(PlatformLocationFix(latitude: -90, longitude: 180, accuracy: 0, date: date))
    }

    func testUnknownMeasurementsAreLeftOut() throws {
        let fix = try XCTUnwrap(PlatformLocationFix(latitude: 1, longitude: 2, accuracy: 3, altitude: -4, altitudeAccuracy: -1, course: -1, courseAccuracy: 5, speed: .nan, speedAccuracy: 6, date: date))
        XCTAssertEqual(fix.altitude, -4)
        XCTAssertEqual([fix.altitudeAccuracy, fix.course, fix.courseAccuracy, fix.speed, fix.speedAccuracy], [nil, nil, nil, nil, nil])
        let moving = try XCTUnwrap(PlatformLocationFix(latitude: 1, longitude: 2, accuracy: 3, altitude: .infinity, course: 359.5, courseAccuracy: 5, speed: 0, speedAccuracy: 6, date: date))
        XCTAssertNil(moving.altitude)
        XCTAssertEqual([moving.course, moving.courseAccuracy, moving.speed, moving.speedAccuracy], [359.5, 5, 0, 6])
        XCTAssertNil(PlatformLocationFix(latitude: 1, longitude: 2, accuracy: 3, course: 360, date: date)?.course)
    }

    func testWithoutAProviderLocationIsDisabledAndCancellable() {
        let location = HeadlessLocation(), answered = expectation(description: "answered")
        var results: [Result<PlatformLocationFix, PlatformLocationError>] = []
        let cancelled = location.requestFix(accuracy: .street) { _ in XCTFail("cancelled") }
        let request = location.requestFix(accuracy: .street) {
            results.append($0)
            answered.fulfill()
        }
        cancelled.cancel()
        XCTAssertEqual(results, [])
        wait(for: [answered], timeout: 5)
        request.cancel()
        XCTAssertEqual(results, [.failure(.disabled)])
    }
}
