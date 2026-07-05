import XCTest

/// G5 — browse deep-navigation. Proves the bundled dataset drives a real persona → album →
/// track hierarchy: Madvillain → Madvillainy → the "Accordion" track row.
final class BrowseUITests: XCTestCase {
    override func setUp() { continueAfterFailure = false }

    func testDeepNavigateToMadvillainyTrack() {
        let app = XCUIApplication()
        app.launch()

        let persona = app.buttons["persona-Madvillain"]
        XCTAssertTrue(persona.waitForExistence(timeout: 20), "Personas list should load from doom.db")
        persona.tap()

        let album = app.buttons["album-Madvillainy"]
        XCTAssertTrue(album.waitForExistence(timeout: 10), "Madvillain should list the Madvillainy album")
        album.tap()

        let track = app.staticTexts["Accordion"]
        XCTAssertTrue(track.waitForExistence(timeout: 10), "Madvillainy should list the Accordion track")
    }
}
