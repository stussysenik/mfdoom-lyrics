import SwiftUI
import DoomsdayCore

/// Renders the dataset-open FSM: an explicit state, never a blank screen or bare spinner
/// (INV-5/INV-6). Only the `Ready` state reveals the library.
struct RootView: View {
    @EnvironmentObject private var library: LibraryStore

    var body: some View {
        switch library.state {
        case is DatasetStateReady:
            MainView()
        case let failed as DatasetStateFailed:
            DatasetFailureView(reason: failed.reason)
        default:
            OpeningView()
        }
    }
}

private struct OpeningView: View {
    var body: some View {
        VStack(spacing: 16) {
            ProgressView().tint(Theme.accent)
            Text("Opening the vault…")
                .font(Theme.row).foregroundStyle(Theme.faint)
        }
        .frame(maxWidth: .infinity, maxHeight: .infinity)
        .doomBackground()
    }
}

private struct DatasetFailureView: View {
    let reason: DatasetError

    var body: some View {
        VStack(spacing: 12) {
            Image(systemName: "exclamationmark.triangle")
                .font(.largeTitle).foregroundStyle(Theme.accent)
            Text("Dataset unavailable")
                .font(Theme.title).foregroundStyle(Theme.ink)
            Text(message)
                .font(.footnote).foregroundStyle(Theme.faint)
                .multilineTextAlignment(.center)
        }
        .padding(32)
        .frame(maxWidth: .infinity, maxHeight: .infinity)
        .doomBackground()
        .accessibilityIdentifier("dataset-failed")
    }

    private var message: String {
        switch reason {
        case .missing: return "The bundled catalog could not be found."
        case .integrity: return "The catalog failed its integrity check."
        default: return "The catalog schema does not match this build."
        }
    }
}
