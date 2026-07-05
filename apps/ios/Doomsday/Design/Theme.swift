import SwiftUI

/// iA Writer design language: monospaced type as the hero, a warm paper-white ground, near-black
/// ink, hairline rules, and a single restrained blue accent. Calm, editorial, content-first —
/// hierarchy comes from size and weight, almost never from colour.
enum Theme {
    static let paper = Color(red: 0.99, green: 0.99, blue: 0.975)   // warm white
    static let card = Color(red: 0.965, green: 0.96, blue: 0.945)   // faint panel fill
    static let ink = Color(red: 0.11, green: 0.11, blue: 0.10)      // near-black text
    static let faint = Color(red: 0.46, green: 0.46, blue: 0.44)    // secondary text
    static let rule = Color(red: 0.87, green: 0.86, blue: 0.83)     // hairline separators
    static let accent = Color(red: 0.09, green: 0.47, blue: 0.85)   // iA blue — interactive only

    // Monospaced throughout, as iA Writer's Duo/Mono. Size and weight carry the hierarchy.
    static let display = Font.system(.title, design: .monospaced).weight(.semibold)
    static let title = Font.system(.headline, design: .monospaced).weight(.semibold)
    static let row = Font.system(.callout, design: .monospaced)
    static let caption = Font.system(.caption, design: .monospaced)
}

extension Theme {
    /// Paper navigation + tab bars with monospaced titles and a hairline edge — the iA Writer
    /// chrome, applied globally so every screen inherits it. Called once at launch.
    static func applyChrome() {
        let nav = UINavigationBarAppearance()
        nav.configureWithOpaqueBackground()
        nav.backgroundColor = UIColor(paper)
        nav.shadowColor = UIColor(rule)
        nav.titleTextAttributes = [
            .font: UIFont.monospacedSystemFont(ofSize: 16, weight: .semibold), .foregroundColor: UIColor(ink)]
        nav.largeTitleTextAttributes = [
            .font: UIFont.monospacedSystemFont(ofSize: 30, weight: .bold), .foregroundColor: UIColor(ink)]
        UINavigationBar.appearance().standardAppearance = nav
        UINavigationBar.appearance().scrollEdgeAppearance = nav

        let tab = UITabBarAppearance()
        tab.configureWithOpaqueBackground()
        tab.backgroundColor = UIColor(paper)
        tab.shadowColor = UIColor(rule)
        UITabBar.appearance().standardAppearance = tab
        UITabBar.appearance().scrollEdgeAppearance = tab
    }
}

/// A big monospaced screen title, iA Writer's document-title move. Sits above the content and
/// carries the hierarchy so the system nav bar can stay a quiet inline hairline.
struct ScreenTitle: View {
    let text: String
    init(_ text: String) { self.text = text }

    var body: some View {
        Text(text)
            .font(.system(size: 30, design: .monospaced).weight(.bold))
            .foregroundStyle(Theme.ink)
            .frame(maxWidth: .infinity, alignment: .leading)
            .padding(.horizontal, 16)
            .padding(.top, 8).padding(.bottom, 14)
    }
}

extension View {
    /// Standard paper screen ground.
    func doomBackground() -> some View {
        background(Theme.paper.ignoresSafeArea())
    }

    /// A full-bleed hairline, iA Writer's only divider.
    func hairline(edge: Edge = .bottom) -> some View {
        overlay(alignment: edge == .bottom ? .bottom : .top) {
            Rectangle().fill(Theme.rule).frame(height: 0.5)
        }
    }
}
