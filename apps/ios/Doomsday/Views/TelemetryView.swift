import SwiftUI
import DoomsdayCore

/// Album telemetry — per-track feature strips + 1 Hz energy curves rendered from `audio_features`
/// and `feature_frame` (design §analysis). Stage-3 audio analysis is deferred (no local audio in
/// this build), so the tables are typically empty: this view reads them honestly and states
/// "no analysis" per track rather than fabricating curves (INV-3 graceful degradation).
struct TelemetryView: View {
    @EnvironmentObject private var library: LibraryStore
    @State private var selectedAlbumId: String?

    var body: some View {
        NavigationStack {
            VStack(spacing: 0) {
                ScreenTitle("Telemetry")
                content
            }
            .doomBackground()
            .navigationBarTitleDisplayMode(.inline)
        }
        .tint(Theme.accent)
    }

    @ViewBuilder private var content: some View {
        let albums = library.allAlbums()
        if albums.isEmpty {
            EmptyTelemetry()
        } else {
            let album = albums.first { $0.id == selectedAlbumId } ?? albums[0]
            AlbumPicker(albums: albums, selection: album) { selectedAlbumId = $0.id }
                .padding(.horizontal, 16).padding(.bottom, 8)
                .hairline(edge: .bottom)
            ScrollView {
                LazyVStack(spacing: 0) {
                    ForEach(library.tracks(in: album), id: \.id) { track in
                        TrackTelemetry(
                            track: track,
                            features: library.audioFeatures(for: track),
                            frames: library.featureFrames(for: track))
                            .hairline(edge: .bottom)
                    }
                }
                .padding(.horizontal, 16)
            }
        }
    }
}

/// Menu-based album chooser so telemetry stays a single screen (the browse tree lives in Library).
private struct AlbumPicker: View {
    let albums: [Album]
    let selection: Album
    let onSelect: (Album) -> Void

    var body: some View {
        Menu {
            ForEach(albums, id: \.id) { album in
                Button(album.title) { onSelect(album) }
            }
        } label: {
            HStack(spacing: 8) {
                Text(selection.title).font(Theme.row).foregroundStyle(Theme.ink).lineLimit(1)
                Image(systemName: "chevron.up.chevron.down").font(.caption2).foregroundStyle(Theme.accent)
                Spacer()
            }
            .padding(.vertical, 8)
        }
        .accessibilityIdentifier("telemetry-album-picker")
    }
}

private struct TrackTelemetry: View {
    let track: Track
    let features: Audio_features?
    let frames: [FeatureFramesForTrack]

    var body: some View {
        VStack(alignment: .leading, spacing: 8) {
            Text(track.title).font(Theme.row).foregroundStyle(Theme.ink)
            if features == nil && frames.isEmpty {
                Text("— no analysis").font(Theme.caption).foregroundStyle(Theme.faint)
            } else {
                if let features { FeatureStrip(features: features) }
                if !frames.isEmpty {
                    EnergyCurve(frames: frames).frame(height: 40)
                }
            }
        }
        .padding(.vertical, 14)
        .frame(maxWidth: .infinity, alignment: .leading)
    }
}

/// The scalar summary from `audio_features`; each metric renders "—" when its column is null.
private struct FeatureStrip: View {
    let features: Audio_features

    var body: some View {
        HStack(alignment: .top, spacing: 20) {
            metric("BPM", features.bpm.map { String(format: "%.0f", $0.doubleValue) })
            metric("KEY", key)
            metric("LUFS", features.loudness_lufs.map { String(format: "%.1f", $0.doubleValue) })
            metric("ENERGY", features.energy_mean.map { String(format: "%.2f", $0.doubleValue) })
        }
    }

    private var key: String? {
        let parts = [features.key, features.scale].compactMap { $0 }
        return parts.isEmpty ? nil : parts.joined(separator: " ")
    }

    private func metric(_ label: String, _ value: String?) -> some View {
        VStack(alignment: .leading, spacing: 2) {
            Text(label).font(.system(size: 9, design: .monospaced)).foregroundStyle(Theme.faint)
            Text(value ?? "—").font(Theme.caption).monospacedDigit().foregroundStyle(Theme.ink)
        }
    }
}

/// 1 Hz energy contour from `feature_frame`, normalized to its own peak. Pure Canvas/Path scaling.
private struct EnergyCurve: View {
    let frames: [FeatureFramesForTrack]

    var body: some View {
        Canvas { context, size in
            let energies = frames.map(\.energy)
            guard let peak = energies.max(), peak > 0, frames.count > 1 else { return }
            let stepX = size.width / CGFloat(frames.count - 1)
            var path = Path()
            for (index, energy) in energies.enumerated() {
                let point = CGPoint(x: CGFloat(index) * stepX,
                                    y: size.height * (1 - CGFloat(energy / peak)))
                index == 0 ? path.move(to: point) : path.addLine(to: point)
            }
            context.stroke(path, with: .color(Theme.accent), lineWidth: 1)
        }
        .accessibilityIdentifier("energy-curve")
    }
}

private struct EmptyTelemetry: View {
    var body: some View {
        VStack(spacing: 14) {
            Image(systemName: "waveform.path.ecg")
                .font(.system(size: 44)).foregroundStyle(Theme.faint)
            Text("No catalog loaded")
                .font(Theme.title).foregroundStyle(Theme.ink)
            Text("Telemetry reads energy and continuity curves computed offline from locally-owned "
                 + "audio. Run the ETL analysis stage against your files to populate it.")
                .font(Theme.caption).foregroundStyle(Theme.faint)
                .multilineTextAlignment(.center).padding(.horizontal, 32)
        }
        .frame(maxWidth: .infinity, maxHeight: .infinity)
    }
}
