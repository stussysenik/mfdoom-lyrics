import Foundation
import DoomsdayCore

/// Drives the playback-session FSM (INV-6): owns the immutable queue+index and the observable
/// `PlaybackState`, applying core reducers to adapter events. The lyric-jump lives here — turn a
/// hit into the album-from-that-track queue (via core), load, seek to the line, play.
@MainActor
final class PlaybackStore: ObservableObject {
    @Published private(set) var session = PlaybackSession(
        queue: [], index: 0, state: PlaybackStateIdle(), pendingSeekMs: nil)

    private let adapter: PlaybackPort
    private let localAdapter: LocalFilePlaybackAdapter
    private weak var library: LibraryStore?

    init() {
        let local = LocalFilePlaybackAdapter()
        self.localAdapter = local
        self.adapter = local
        local.onState = { [weak self] state in self?.apply(adapterState: state) }
    }

    func configure(library: LibraryStore) { self.library = library }

    var playbackState: PlaybackState { session.state }
    var currentTrack: TrackRef? { session.current }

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

        adapter.load(track: queue[0]) { [weak self] result, _ in
            Task { @MainActor in
                guard let self else { return }
                NSLog("DOOMSDAY load result loaded=%d seek=%lld", result is LoadResultLoaded ? 1 : 0, seek)
                if result is LoadResultLoaded {
                    self.session = PlaybackSessionKt.reduce(session: self.session, event: PlaybackEventLoaded())
                    self.adapter.seek(positionMs: seek) { _ in }
                    self.adapter.play()
                } else {
                    self.session = PlaybackSessionKt.reduce(
                        session: self.session, event: PlaybackEventFailed(reason: PlaybackErrorNoLocalFile()))
                }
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
