import SwiftUI
import DoomsdayCore

/// Chooses the playback vendor behind the port (INV-2) and renders the Apple Music authorization
/// FSM (INV-6). The FSM is shown as an explicit state — Determining / Authorized / Denied /
/// Unavailable — each with the honest next action, never a bare boolean or a silent failure.
struct SourceView: View {
    @EnvironmentObject private var playback: PlaybackStore

    var body: some View {
        NavigationStack {
            VStack(spacing: 0) {
                ScreenTitle("Source")
                VStack(alignment: .leading, spacing: 0) {
                    ForEach(PlaybackSource.allCases) { source in
                        SourceRow(source: source, selected: playback.source == source) {
                            playback.select(source: source)
                        }
                        .hairline(edge: .bottom)
                    }
                    if playback.source == .appleMusic {
                        AuthPanel(state: playback.authState) { playback.authorize() }
                            .padding(.top, 24)
                    }
                    Spacer()
                }
                .padding(.horizontal, 16)
            }
            .doomBackground()
            .navigationBarTitleDisplayMode(.inline)
        }
        .tint(Theme.accent)
    }
}

private struct SourceRow: View {
    let source: PlaybackSource
    let selected: Bool
    let onTap: () -> Void

    var body: some View {
        Button(action: onTap) {
            HStack(alignment: .top, spacing: 14) {
                Image(systemName: selected ? "largecircle.fill.circle" : "circle")
                    .foregroundStyle(selected ? Theme.accent : Theme.faint)
                    .frame(width: 28)
                    .padding(.top, 1)
                VStack(alignment: .leading, spacing: 3) {
                    Text(source.label).font(Theme.row).foregroundStyle(Theme.ink)
                    Text(source.detail).font(Theme.caption).foregroundStyle(Theme.faint)
                        .fixedSize(horizontal: false, vertical: true)
                }
                Spacer()
            }
            .padding(.vertical, 14)
            .contentShape(Rectangle())
        }
        .buttonStyle(.plain)
        .accessibilityIdentifier("source-\(source.rawValue)")
    }
}

/// Renders the `AuthState` FSM directly — one branch per state, recovery where recovery is possible.
private struct AuthPanel: View {
    let state: AuthState
    let retry: () -> Void

    var body: some View {
        VStack(alignment: .leading, spacing: 12) {
            HStack(spacing: 10) {
                icon
                Text(headline).font(Theme.row).foregroundStyle(Theme.ink)
            }
            Text(detail).font(Theme.caption).foregroundStyle(Theme.faint)
                .fixedSize(horizontal: false, vertical: true)
            if canRetry {
                Button(action: retry) {
                    Text("Try again").font(Theme.caption.weight(.semibold)).foregroundStyle(Theme.accent)
                }
                .accessibilityIdentifier("auth-retry")
            }
        }
        .padding(16)
        .frame(maxWidth: .infinity, alignment: .leading)
        .background(Theme.card)
        .clipShape(RoundedRectangle(cornerRadius: 8))
        .accessibilityElement(children: .combine)
        .accessibilityIdentifier("auth-panel")
        .accessibilityLabel("auth:\(stateKey)")
    }

    @ViewBuilder private var icon: some View {
        switch state {
        case is AuthStateDetermining, is AuthStateUnknown:
            ProgressView().tint(Theme.accent)
        case is AuthStateAuthorized:
            Image(systemName: "checkmark.circle").foregroundStyle(Theme.accent)
        default:
            Image(systemName: "exclamationmark.triangle").foregroundStyle(Theme.faint)
        }
    }

    private var canRetry: Bool { state is AuthStateDenied || state is AuthStateUnavailable }

    private var headline: String {
        switch state {
        case is AuthStateAuthorized: return "Connected to Apple Music"
        case is AuthStateDenied: return "Access denied"
        case is AuthStateUnavailable: return "No active subscription"
        default: return "Checking access…"
        }
    }

    private var detail: String {
        switch state {
        case is AuthStateAuthorized:
            return "Tracks will resolve from your subscription by ISRC."
        case is AuthStateDenied:
            return "Enable Music access for Doomsday in Settings, then try again."
        case is AuthStateUnavailable:
            return "You're signed in, but no active Apple Music subscription can play catalog audio."
        default:
            return "Requesting authorization and confirming your subscription."
        }
    }

    private var stateKey: String {
        switch state {
        case is AuthStateAuthorized: return "authorized"
        case is AuthStateDenied: return "denied"
        case is AuthStateUnavailable: return "unavailable"
        case is AuthStateDetermining: return "determining"
        default: return "unknown"
        }
    }
}
