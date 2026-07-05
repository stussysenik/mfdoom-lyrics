import SwiftUI

/// Album telemetry — per-track feature strips + 1 Hz energy curves rendered from `feature_frame`
/// (design §analysis). Stage-3 audio analysis is deferred (no local audio in this build), so the
/// table ships empty by design (INV-3 graceful degradation): this view states that honestly
/// rather than faking curves.
struct TelemetryView: View {
    var body: some View {
        NavigationStack {
            VStack(spacing: 0) {
                ScreenTitle("Telemetry")
                VStack(spacing: 14) {
                    Image(systemName: "waveform.path.ecg")
                        .font(.system(size: 44)).foregroundStyle(Theme.faint)
                    Text("No telemetry yet")
                        .font(Theme.title).foregroundStyle(Theme.ink)
                    Text("Energy and continuity curves are computed offline from locally-owned audio. "
                         + "Run the ETL analysis stage against your files to populate this view.")
                        .font(Theme.caption).foregroundStyle(Theme.faint)
                        .multilineTextAlignment(.center).padding(.horizontal, 32)
                }
                .frame(maxWidth: .infinity, maxHeight: .infinity)
            }
            .doomBackground()
            .navigationBarTitleDisplayMode(.inline)
        }
    }
}
