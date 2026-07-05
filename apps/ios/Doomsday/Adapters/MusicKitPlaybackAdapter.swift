import Foundation
import MusicKit
import DoomsdayCore

/// `PlaybackPort` over Apple Music (`ApplicationMusicPlayer`). Catalog resolution is ISRC-first
/// (MusicBrainz gives us ISRCs), falling back to Apple Music id, then a title+artist search.
/// Authorization + subscription are modelled as the core `AuthState` FSM, never booleans (INV-6);
/// no silent fallback — an unresolved track surfaces `Failed(TrackNotInCatalog)` (playback spec).
///
/// Device-only: `ApplicationMusicPlayer` requires a real device signed into an Apple Music
/// subscription, so this adapter is verified manually on device (documented in the PR), not in
/// the CI simulator. It exists to prove the port takes a second, entirely different vendor with
/// zero change to `core/` (INV-1/INV-2).
@MainActor
final class MusicKitPlaybackAdapter: PlaybackPort {
    private let player = ApplicationMusicPlayer.shared
    private let holder = MutablePlaybackState(initial: PlaybackStateIdle())
    private var currentTrack: TrackRef?
    private var ticker: Timer?

    var onState: ((PlaybackState) -> Void)?
    var onAuth: ((AuthState) -> Void)?

    var state: any Kotlinx_coroutines_coreStateFlow { holder.flow }

    /// Drives the adapter-auth FSM from Apple's authorization + subscription status.
    func authorize() async -> AuthState {
        var auth: AuthState = AuthStateKt.reduce(state: AuthStateUnknown(), event: AuthEventRequest())
        emit(auth: auth)
        let status = await MusicAuthorization.request()
        switch status {
        case .authorized:
            let subscription = try? await MusicSubscription.current
            if subscription?.canPlayCatalogContent == true {
                auth = AuthStateKt.reduce(state: auth, event: AuthEventGranted())
            } else {
                auth = AuthStateKt.reduce(state: auth, event: AuthEventSubscriptionMissing())
            }
        default:
            auth = AuthStateKt.reduce(state: auth, event: AuthEventDenied())
        }
        emit(auth: auth)
        return auth
    }

    func load(track: TrackRef, completionHandler: @escaping (LoadResult?, Error?) -> Void) {
        currentTrack = track
        emit(PlaybackStateLoading(track: track))
        Task {
            guard await authorize() is AuthStateAuthorized else {
                fail(track, PlaybackErrorNotAuthorized(), completionHandler)
                return
            }
            do {
                guard let song = try await resolve(track) else {
                    fail(track, PlaybackErrorTrackNotInCatalog(), completionHandler)
                    return
                }
                player.queue = [song]
                try await player.prepareToPlay()
                let durationMs = song.duration.map { KotlinLong(value: Int64($0 * 1000)) }
                completionHandler(LoadResultLoaded(durationMs: durationMs ?? nil), nil)
            } catch {
                fail(track, PlaybackErrorUnknown(message: error.localizedDescription), completionHandler)
            }
        }
    }

    func play() {
        Task {
            try? await player.play()
            startTicker()
            if let track = currentTrack {
                emit(PlaybackStatePlaying(track: track, positionMs: positionMs()))
            }
        }
    }

    func pause() {
        player.pause()
        stopTicker()
        if let track = currentTrack {
            emit(PlaybackStatePaused(track: track, positionMs: positionMs()))
        }
    }

    func seek(positionMs: Int64, completionHandler: @escaping (Error?) -> Void) {
        player.playbackTime = TimeInterval(positionMs) / 1000
        completionHandler(nil)
    }

    // MARK: - Resolution (ISRC → Apple Music id → title+artist)

    private func resolve(_ track: TrackRef) async throws -> Song? {
        if let isrc = track.isrc {
            var request = MusicCatalogResourceRequest<Song>(matching: \.isrc, equalTo: isrc)
            request.limit = 1
            if let song = try await request.response().items.first { return song }
        }
        if let appleId = track.appleMusicId {
            let request = MusicCatalogResourceRequest<Song>(matching: \.id, equalTo: MusicItemID(appleId))
            if let song = try await request.response().items.first { return song }
        }
        var search = MusicCatalogSearchRequest(term: "\(track.artistName) \(track.title)", types: [Song.self])
        search.limit = 1
        return try await search.response().songs.first
    }

    // MARK: - State plumbing

    private func startTicker() {
        stopTicker()
        ticker = Timer.scheduledTimer(withTimeInterval: 0.25, repeats: true) { [weak self] _ in
            Task { @MainActor in
                guard let self, let track = self.currentTrack,
                      self.player.state.playbackStatus == .playing else { return }
                self.emit(PlaybackStatePlaying(track: track, positionMs: self.positionMs()))
            }
        }
    }

    private func stopTicker() { ticker?.invalidate(); ticker = nil }

    private func positionMs() -> Int64 { Int64(player.playbackTime * 1000) }

    private func fail(_ track: TrackRef, _ reason: PlaybackError,
                      _ completion: @escaping (LoadResult?, Error?) -> Void) {
        emit(PlaybackStateFailed(track: track, reason: reason))
        completion(LoadResultFailed(reason: reason), nil)
    }

    private func emit(_ newState: PlaybackState) {
        holder.set(state: newState)
        onState?(newState)
    }

    private func emit(auth: AuthState) { onAuth?(auth) }
}
