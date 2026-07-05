import SwiftUI

@main
struct DoomsdayApp: App {
    @StateObject private var library: LibraryStore
    @StateObject private var search: SearchStore
    @StateObject private var playback: PlaybackStore

    init() {
        _library = StateObject(wrappedValue: LibraryStore())
        _search = StateObject(wrappedValue: SearchStore())
        _playback = StateObject(wrappedValue: PlaybackStore())
        Theme.applyChrome()
    }

    var body: some Scene {
        WindowGroup {
            RootView()
                .environmentObject(library)
                .environmentObject(search)
                .environmentObject(playback)
                .task { configure() }
                .preferredColorScheme(.light)
        }
    }

    /// Open the dataset, then wire the search + playback stores to it once. Test builds may seed
    /// a fixture audio file first (see `UITestSupport`).
    private func configure() {
        UITestSupport.seedIfRequested()
        library.open()
        guard let engine = library.searchEngine, let encoder = try? CoreMLQueryEncoder() else { return }
        search.configure(engine: engine, encoder: encoder)
        playback.configure(library: library)
    }
}
