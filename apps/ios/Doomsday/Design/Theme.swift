import SwiftUI

/// The look: villainous, metal-mask palette — near-black ground, bone text, a single
/// tarnished-gold accent. One place so every screen reads as one system.
enum Theme {
    static let ground = Color(red: 0.05, green: 0.05, blue: 0.06)
    static let panel = Color(red: 0.10, green: 0.10, blue: 0.12)
    static let bone = Color(red: 0.92, green: 0.90, blue: 0.84)
    static let dim = Color(red: 0.55, green: 0.54, blue: 0.50)
    static let gold = Color(red: 0.82, green: 0.66, blue: 0.30)

    static let title = Font.system(.title2, design: .serif).weight(.bold)
    static let row = Font.system(.body, design: .rounded)
}

extension View {
    /// Standard dark screen chrome.
    func doomBackground() -> some View {
        background(Theme.ground.ignoresSafeArea())
    }
}
