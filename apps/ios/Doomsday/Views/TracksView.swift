import SwiftUI
import DoomsdayCore

struct TracksView: View {
    let album: Album
    @EnvironmentObject private var library: LibraryStore

    var body: some View {
        List(library.tracks(in: album), id: \.id) { track in
            TrackRow(track: track)
                .listRowBackground(Theme.paper)
                .listRowSeparatorTint(Theme.rule)
                .accessibilityIdentifier("track-\(track.title)")
        }
        .listStyle(.plain)
        .scrollContentBackground(.hidden)
        .doomBackground()
        .navigationTitle(album.title)
        .navigationBarTitleDisplayMode(.inline)
    }
}

private struct TrackRow: View {
    let track: Track

    var body: some View {
        HStack(spacing: 14) {
            Text(String(track.position))
                .font(.caption.monospacedDigit()).foregroundStyle(Theme.faint)
                .frame(width: 22, alignment: .trailing)
            Text(track.title).font(Theme.row).foregroundStyle(Theme.ink)
            Spacer()
            if let ms = track.duration_ms {
                Text(formatDuration(ms.int64Value))
                    .font(.caption.monospacedDigit()).foregroundStyle(Theme.faint)
            }
        }
        .padding(.vertical, 4)
    }
}

func formatDuration(_ ms: Int64) -> String {
    let total = Int(ms / 1000)
    return String(format: "%d:%02d", total / 60, total % 60)
}
