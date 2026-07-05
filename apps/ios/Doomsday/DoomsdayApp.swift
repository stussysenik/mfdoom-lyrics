import SwiftUI

@main
struct DoomsdayApp: App {
    @StateObject private var library = LibraryStore()

    var body: some Scene {
        WindowGroup {
            RootView()
                .environmentObject(library)
                .task { library.open() }
                .preferredColorScheme(.dark)
        }
    }
}
