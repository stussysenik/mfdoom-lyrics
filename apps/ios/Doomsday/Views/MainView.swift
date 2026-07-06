import SwiftUI
import DoomsdayCore

/// The ready shell: browse + search tabs with a persistent now-playing bar. The bar renders
/// the playback FSM's current state and floats above the tab content when a track is active.
struct MainView: View {
    @EnvironmentObject private var playback: PlaybackStore

    var body: some View {
        TabView {
            LibraryView()
                .tabItem { Label("Library", systemImage: "square.stack") }
            SearchView()
                .tabItem { Label("Search", systemImage: "magnifyingglass") }
            TelemetryView()
                .tabItem { Label("Telemetry", systemImage: "waveform.path.ecg") }
            SourceView()
                .tabItem { Label("Source", systemImage: "dot.radiowaves.left.and.right") }
        }
        .tint(Theme.accent)
        .safeAreaInset(edge: .bottom) {
            if !(playback.playbackState is PlaybackStateIdle) {
                NowPlayingBar()
            }
        }
    }
}

/// A compact transport reflecting `PlaybackState`. Position is shown live for jumps so the
/// "landed on the line" moment is visible.
struct NowPlayingBar: View {
    @EnvironmentObject private var library: LibraryStore
    @EnvironmentObject private var playback: PlaybackStore

    var body: some View {
        HStack(spacing: 12) {
            Image(systemName: "circle.dotted").foregroundStyle(Theme.faint)
            VStack(alignment: .leading, spacing: 2) {
                Text(title).font(Theme.row.weight(.semibold)).foregroundStyle(Theme.ink).lineLimit(1)
                Text(status).font(Theme.caption).monospacedDigit().foregroundStyle(Theme.faint)
                    // Machine-readable position ("posMs:18810") the lyric-jump test reads.
                    .accessibilityIdentifier("playback-position")
                    .accessibilityLabel("posMs:\(positionMs)")
            }
            Spacer()
            Button(action: playback.togglePlayPause) {
                Image(systemName: isPlaying ? "pause.fill" : "play.fill")
                    .font(.title3).foregroundStyle(Theme.accent)
            }
            .accessibilityIdentifier("transport-toggle")
        }
        .padding(.horizontal, 16).padding(.vertical, 12)
        .background(Theme.paper)
        .hairline(edge: .top)
    }

    private var title: String {
        guard let track = playback.currentTrack else { return "—" }
        let name = library.title(forTrack: track.trackId)
        return name.isEmpty ? track.title : name
    }

    private var isPlaying: Bool { playback.playbackState is PlaybackStatePlaying }

    private var positionMs: Int64 {
        switch playback.playbackState {
        case let s as PlaybackStatePlaying: return s.positionMs
        case let s as PlaybackStatePaused: return s.positionMs
        default: return 0
        }
    }

    private var status: String {
        switch playback.playbackState {
        case is PlaybackStateLoading: return "loading…"
        case is PlaybackStateFailed: return "unavailable"
        default: return formatDuration(positionMs)
        }
    }
}
