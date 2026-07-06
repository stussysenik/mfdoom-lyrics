import Foundation
import AVFoundation
import DoomsdayCore

/// `PlaybackPort` over local audio files (design: proves the port, powers the UI tests, needs
/// no account). Resolves a track to `Documents/audio/<trackId>.<ext>` (where the user drops
/// owned files) or the track's explicit `localFile`. Precise seeking (`.zero` tolerance) makes
/// the lyric-jump land on the line, not the nearest keyframe.
final class LocalFilePlaybackAdapter: NSObject, PlaybackPort {
    private let player = AVPlayer()
    private let holder = MutablePlaybackState(initial: PlaybackStateIdle())
    private var currentTrack: TrackRef?
    private var timeObserver: Any?

    /// Direct Swift observation channel for the store (the Kotlin `StateFlow` in `state` is the
    /// canonical port surface; this avoids collecting a Kotlin flow from Swift).
    var onState: ((PlaybackState) -> Void)?

    var state: any Kotlinx_coroutines_coreStateFlow { holder.flow }

    private static let audioExtensions = ["m4a", "mp3", "wav", "aac", "caf"]

    override init() {
        super.init()
        try? AVAudioSession.sharedInstance().setCategory(.playback)
        try? AVAudioSession.sharedInstance().setActive(true)
        timeObserver = player.addPeriodicTimeObserver(
            forInterval: CMTime(seconds: 0.25, preferredTimescale: 600), queue: .main
        ) { [weak self] time in
            self?.onTick(positionMs: Int64(time.seconds * 1000))
        }
    }

    func load(track: TrackRef, completionHandler: @escaping (LoadResult?, Error?) -> Void) {
        currentTrack = track
        emit(PlaybackStateLoading(track: track))
        guard let url = resolve(track) else {
            emit(PlaybackStateFailed(track: track, reason: PlaybackErrorNoLocalFile()))
            completionHandler(LoadResultFailed(reason: PlaybackErrorNoLocalFile()), nil)
            return
        }
        let item = AVPlayerItem(url: url)
        player.replaceCurrentItem(with: item)
        Task {
            do {
                let seconds = try await item.asset.load(.duration).seconds
                // Report Loaded only once the item is seekable: a precise (.zero tolerance) seek
                // on a not-yet-ready item is silently dropped, so the lyric jump would play from
                // the start. Wait for the status to settle, then surface a real load failure.
                var waited = 0
                while item.status == .unknown && waited < 250 {
                    try await Task.sleep(nanoseconds: 20_000_000); waited += 1
                }
                guard item.status == .readyToPlay else {
                    let reason = item.error.map { PlaybackErrorUnknown(message: $0.localizedDescription) }
                        ?? PlaybackErrorUnknown(message: "item not ready")
                    emit(PlaybackStateFailed(track: track, reason: reason))
                    completionHandler(LoadResultFailed(reason: reason), nil)
                    return
                }
                let durationMs = seconds.isFinite ? KotlinLong(value: Int64(seconds * 1000)) : nil
                completionHandler(LoadResultLoaded(durationMs: durationMs), nil)
            } catch {
                emit(PlaybackStateFailed(track: track, reason: PlaybackErrorUnknown(message: error.localizedDescription)))
                completionHandler(LoadResultFailed(reason: PlaybackErrorUnknown(message: error.localizedDescription)), nil)
            }
        }
    }

    func play() {
        player.play()
        if let track = currentTrack {
            emit(PlaybackStatePlaying(track: track, positionMs: currentPositionMs()))
        }
    }

    func pause() {
        player.pause()
        if let track = currentTrack {
            emit(PlaybackStatePaused(track: track, positionMs: currentPositionMs()))
        }
    }

    func seek(positionMs: Int64, completionHandler: @escaping (Error?) -> Void) {
        let target = CMTime(value: positionMs, timescale: 1000)
        player.seek(to: target, toleranceBefore: .zero, toleranceAfter: .zero) { _ in
            completionHandler(nil)
        }
    }

    // MARK: - Internals

    private func onTick(positionMs: Int64) {
        guard let track = currentTrack, player.timeControlStatus == .playing else { return }
        emit(PlaybackStatePlaying(track: track, positionMs: positionMs))
    }

    private func currentPositionMs() -> Int64 { Int64(player.currentTime().seconds * 1000) }

    private func emit(_ newState: PlaybackState) {
        holder.set(state: newState)
        onState?(newState)
    }

    private func resolve(_ track: TrackRef) -> URL? {
        let fm = FileManager.default
        if let explicit = track.localFile, fm.fileExists(atPath: explicit) {
            return URL(fileURLWithPath: explicit)
        }
        guard let docs = fm.urls(for: .documentDirectory, in: .userDomainMask).first else { return nil }
        let audioDir = docs.appendingPathComponent("audio", isDirectory: true)
        for ext in Self.audioExtensions {
            let candidate = audioDir.appendingPathComponent("\(track.trackId).\(ext)")
            if fm.fileExists(atPath: candidate.path) { return candidate }
        }
        return nil
    }
}
