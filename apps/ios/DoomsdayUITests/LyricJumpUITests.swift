import XCTest

/// G6 — the product. Paraphrase a known line, tap the top hit, and assert playback jumps to
/// that line's timestamp (±1500 ms). Runs entirely in the simulator with no account: a silent
/// fixture audio file is seeded for the target track, so the real encode → search → load → seek
/// → play path executes end to end.
final class LyricJumpUITests: XCTestCase {
    // Accordion (Madvillainy). The line "Living off borrowed time, the clock tick faster" starts
    // at 19110 ms; the jump seeks to line-start − 300 ms padding.
    private let trackId = "9ef2742a-4210-43d8-8879-7b1b99ba3536"
    private let paraphrase = "running out of time as the clock speeds up"
    private let expectedStartMs: Int64 = 19110
    private let toleranceMs: Int64 = 1500

    override func setUp() { continueAfterFailure = false }

    func testParaphraseJumpsToLineTimestamp() {
        let app = XCUIApplication()
        app.launchArguments = ["-uitest-seed-audio", trackId]
        app.launch()

        app.tabBars.buttons["Search"].tap()

        let field = app.textFields["search-field"]
        XCTAssertTrue(field.waitForExistence(timeout: 20), "Search field should appear once the dataset is ready")
        field.tap()
        field.typeText(paraphrase + "\n")

        let topHit = app.buttons["search-hit-0"]
        XCTAssertTrue(topHit.waitForExistence(timeout: 15), "Semantic search should return the paraphrased line")
        topHit.tap()

        let transport = app.buttons["transport-toggle"]
        XCTAssertTrue(transport.waitForExistence(timeout: 10), "Now-playing transport should appear after a jump")

        // Poll the live position until it settles at the seek target, then assert the jump landed.
        let readout = app.staticTexts["playback-position"]
        let deadline = Date().addingTimeInterval(10)
        var lastPos: Int64 = -1
        while Date() < deadline {
            if let pos = positionMs(from: readout.label), pos >= expectedStartMs - toleranceMs {
                lastPos = pos
                break
            }
            usleep(200_000)
        }

        XCTAssertGreaterThanOrEqual(lastPos, expectedStartMs - toleranceMs,
            "Playback should have jumped near the line start (got \(lastPos) ms)")
        XCTAssertLessThanOrEqual(lastPos, expectedStartMs + toleranceMs,
            "Playback should not overshoot the line (got \(lastPos) ms)")
    }

    /// Parses the "posMs:<int>" accessibility label. iOS may inject digit-grouping separators
    /// ("18,810") into accessibility strings, so strip everything but digits.
    private func positionMs(from value: String?) -> Int64? {
        guard let value, let range = value.range(of: "posMs:") else { return nil }
        let digits = value[range.upperBound...].prefix { $0.isNumber || $0 == "," }.filter(\.isNumber)
        return digits.isEmpty ? nil : Int64(digits)
    }
}
