import SwiftUI
import DoomsdayCore

/// The headline surface: paraphrase a line, get ranked hits, tap to jump playback to that line.
/// Renders the search FSM; the tap dispatches a jump intent into the playback store (INV-5).
struct SearchView: View {
    @EnvironmentObject private var search: SearchStore
    @EnvironmentObject private var playback: PlaybackStore
    @EnvironmentObject private var library: LibraryStore
    @State private var query = ""

    var body: some View {
        NavigationStack {
            VStack(spacing: 0) {
                ScreenTitle("Search")
                searchField
                content
            }
            .doomBackground()
            .navigationBarTitleDisplayMode(.inline)
        }
        .tint(Theme.accent)
    }

    private var searchField: some View {
        HStack(spacing: 10) {
            Image(systemName: "magnifyingglass").foregroundStyle(Theme.faint)
            TextField("Paraphrase a line…", text: $query)
                .font(Theme.row)
                .textInputAutocapitalization(.never)
                .autocorrectionDisabled()
                .foregroundStyle(Theme.ink)
                .submitLabel(.search)
                .onSubmit { search.submit(query) }
                .accessibilityIdentifier("search-field")
        }
        .padding(.horizontal, 16).padding(.vertical, 14)
        .hairline(edge: .bottom)
    }

    @ViewBuilder private var content: some View {
        switch search.state {
        case is SearchStateEncoding, is SearchStateSearching:
            spinner
        case let failed as SearchStateFailed:
            message(failed.reason == .queryEmpty ? "Type something to search." : "Search failed.")
        case is SearchStateResults:
            resultsList
        default:
            message("Search all lyrics by meaning — then jump to the line.")
        }
    }

    private var resultsList: some View {
        List(Array(search.results.enumerated()), id: \.offset) { index, hit in
            Button { playback.jump(to: hit) } label: { HitRow(hit: hit, title: library.title(forTrack: hit.trackId)) }
                .listRowBackground(Theme.paper)
                .listRowSeparatorTint(Theme.rule)
                .disabled(!hit.isJumpable)
                .accessibilityIdentifier("search-hit-\(index)")
        }
        .listStyle(.plain)
        .scrollContentBackground(.hidden)
    }

    private var spinner: some View {
        ProgressView().tint(Theme.accent).frame(maxHeight: .infinity)
    }

    private func message(_ text: String) -> some View {
        Text(text)
            .font(.footnote).foregroundStyle(Theme.faint)
            .multilineTextAlignment(.center).padding(32)
            .frame(maxHeight: .infinity)
    }
}

private struct HitRow: View {
    let hit: LyricHit
    let title: String

    var body: some View {
        HStack(spacing: 12) {
            VStack(alignment: .leading, spacing: 4) {
                Text(hit.text).font(Theme.row).foregroundStyle(Theme.ink).lineLimit(2)
                HStack(spacing: 6) {
                    if hit.source == HitSource.exact {
                        Text("EXACT").font(.caption2.bold()).foregroundStyle(Theme.accent)
                    }
                    Text(title).font(.caption).foregroundStyle(Theme.faint).lineLimit(1)
                }
            }
            Spacer()
            Image(systemName: hit.isJumpable ? "arrow.down.forward.circle.fill" : "text.alignleft")
                .foregroundStyle(hit.isJumpable ? Theme.accent : Theme.faint)
        }
        .padding(.vertical, 4)
    }
}
