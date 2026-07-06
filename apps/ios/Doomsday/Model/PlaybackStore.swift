import Foundation
import DoomsdayCore

/// The two vendors behind the single `PlaybackPort` (INV-2). On-device (AVFoundation) is the
/// default and needs no account; Apple Music (MusicKit) is device-only and gated by the auth FSM.
enum PlaybackSource: String, CaseIterable, Identifiable {
    case local, appleMusic
    var id: String { rawValue }
    var label: String { self == .local ? "On-device" : "Apple Music" }
    var detail: String {
        self == .local
            ? "Plays owned files you drop in the app's audio folder. No account."
            : "Streams from your Apple Music subscription. Requires a device and sign-in."
    }
}

/// Drives the playback-session FSM (INV-6): owns the immutable queue+index and the observable
/// `PlaybackState`, applying core reducers to adapter events. The lyric-jump lives here — turn a
/// hit into the album-from-that-track queue (via core), load, seek to the line, play. It also
/// owns the vendor selection: the same reducers drive either adapter with zero change (INV-1/2).
@MainActor
final class PlaybackStore: ObservableObject {
    @Published private(set) var session = PlaybackSession(
        queue: [], index: 0, state: PlaybackStateIdle(), pendingSeekMs: nil)

    /// Which vendor the port is bound to, and — for Apple Music — where its authorization FSM sits.
    @Published private(set) var source: PlaybackSource = .local
    @Published private(set) var authState: AuthState = AuthStateUnknown()

    private let localAdapter = LocalFilePlaybackAdapter()
    private var musicAdapter: MusicKitPlaybackAdapter?
    private weak var library: LibraryStore?

    /// The port the session currently drives. Apple Music falls back to local until its adapter
    /// is constructed, so `adapter` is never nil.
    private var adapter: PlaybackPort {
        if source == .appleMusic, let musicAdapter { return musicAdapter }
        return localAdapter
    }

    init() {
        localAdapter.onState = { [weak self] state in self?.apply(adapterState: state) }
    }

    func configure(library: LibraryStore) { self.library = library }

    var playbackState: PlaybackState { session.state }
    var currentTrack: TrackRef? { session.current }

    // MARK: - Vendor selection (auth FSM)

    /// Switch the port to another vendor. Selecting Apple Music constructs its adapter on first
    /// use and kicks the authorization FSM; the UI renders whatever state that FSM settles into.
    func select(source new: PlaybackSource) {
        guard new != source else { return }
        adapter.pause()
        source = new
        if new == .appleMusic { authorize() }
    }

    /// (Re)run the Apple Music authorization + subscription check. Also the recovery action the
    /// UI offers from the `Denied`/`Unavailable` states.
    func authorize() {
        let music = musicAdapter ?? makeMusicAdapter()
        musicAdapter = music
        Task { self.authState = await music.authorize() }
    }

    private func makeMusicAdapter() -> MusicKitPlaybackAdapter {
        let music = MusicKitPlaybackAdapter()
        music.onState = { [weak self] state in self?.apply(adapterState: state) }
        music.onAuth = { [weak self] auth in Task { @MainActor in self?.authState = auth } }
        return music
    }

    // MARK: - Lyric jump

    /// The headline: jump playback to a matched line. No-op for unsynced hits (no timestamp).
    func jump(to hit: LyricHit) {
        guard let dataset = library?.dataset, let tStart = hit.tStartMs else { return }
        let queue = dataset.playQueueFrom(trackId: hit.trackId)
        guard !queue.isEmpty else {
            session = PlaybackSessionKt.reduce(
                session: session, event: PlaybackEventFailed(reason: PlaybackErrorNoLocalFile()))
            return
        }
        let seek = Playback.shared.jumpPositionMs(tStartMs: tStart.int64Value)
        session = PlaybackSessionKt.reduce(
            session: session,
            event: PlaybackEventStartQueue(queue: queue, index: 0, seekToMs: KotlinLong(value: seek)))

        let port = adapter
        Task {
            let result = try? await port.load(track: queue[0])
            if result is LoadResultLoaded {
                session = PlaybackSessionKt.reduce(session: session, event: PlaybackEventLoaded())
                // Item is Loaded (⇒ readyToPlay), so the precise seek lands before we start the
                // transport: the line is the first thing heard, not a jump mid-playback.
                try? await port.seek(positionMs: seek)
                port.play()
            } else {
                session = PlaybackSessionKt.reduce(
                    session: session, event: PlaybackEventFailed(reason: PlaybackErrorNoLocalFile()))
            }
        }
    }

    func togglePlayPause() {
        switch session.state {
        case is PlaybackStatePlaying:
            adapter.pause()
        case is PlaybackStatePaused:
            session = PlaybackSessionKt.reduce(session: session, event: PlaybackEventResumed())
            adapter.play()
        default:
            break
        }
    }

    // MARK: - Adapter → FSM

    private func apply(adapterState: PlaybackState) {
        switch adapterState {
        case let playing as PlaybackStatePlaying:
            session = PlaybackSessionKt.reduce(
                session: session, event: PlaybackEventPositionChanged(positionMs: playing.positionMs))
        case is PlaybackStatePaused:
            session = PlaybackSessionKt.reduce(session: session, event: PlaybackEventPaused())
        case let failed as PlaybackStateFailed:
            session = PlaybackSessionKt.reduce(session: session, event: PlaybackEventFailed(reason: failed.reason))
        default:
            break
        }
    }
}
