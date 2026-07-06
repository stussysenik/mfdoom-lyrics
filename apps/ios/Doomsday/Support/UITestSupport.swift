import Foundation
import AVFoundation

/// Test-only fixture seeding, gated strictly behind a launch argument so it is inert in
/// production. The lyric-jump E2E has no bundled audio (INV-9 forbids committing catalog
/// audio), so under `-uitest-seed-audio <trackId>` the app writes a silent local file the
/// `LocalFilePlaybackAdapter` will resolve — exercising the real load → seek → play path.
enum UITestSupport {
    static func seedIfRequested() {
        let args = ProcessInfo.processInfo.arguments
        guard let flag = args.firstIndex(of: "-uitest-seed-audio"), flag + 1 < args.count else { return }
        try? seedSilentAudio(trackId: args[flag + 1], seconds: 40)
    }

    private static func seedSilentAudio(trackId: String, seconds: Int) throws {
        let docs = FileManager.default.urls(for: .documentDirectory, in: .userDomainMask)[0]
        let dir = docs.appendingPathComponent("audio", isDirectory: true)
        try FileManager.default.createDirectory(at: dir, withIntermediateDirectories: true)
        // Always reseed: a stale file from a prior run (different format/container reuse) would
        // otherwise persist and defeat the fixture.
        let url = dir.appendingPathComponent("\(trackId).wav")
        try? FileManager.default.removeItem(at: url)

        // 16-bit integer PCM: a standard WAV that AVPlayer prerolls to `.readyToPlay`, so a
        // precise seek lands deterministically (a float32 WAV fails codec preroll (-12842) and
        // makes the seek race the failure). AVAudioFile always processes in float32, so the
        // buffer stays float32 and is converted to Int16 on write.
        let settings: [String: Any] = [
            AVFormatIDKey: kAudioFormatLinearPCM,
            AVSampleRateKey: 44100.0,
            AVNumberOfChannelsKey: 1,
            AVLinearPCMBitDepthKey: 16,
            AVLinearPCMIsFloatKey: false,
            AVLinearPCMIsBigEndianKey: false,
        ]
        let file = try AVAudioFile(forWriting: url, settings: settings)
        let buffer = AVAudioPCMBuffer(pcmFormat: file.processingFormat, frameCapacity: 44100)!
        buffer.frameLength = 44100  // one second of zero-filled (silent) frames
        for _ in 0..<seconds { try file.write(from: buffer) }
    }
}
