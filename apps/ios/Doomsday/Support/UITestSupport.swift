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
        let url = dir.appendingPathComponent("\(trackId).wav")
        guard !FileManager.default.fileExists(atPath: url.path) else { return }

        // Standard float32 PCM: the buffer must be in the file's *processing* format or
        // AVAudioFile.write traps in the audio converter.
        let format = AVAudioFormat(standardFormatWithSampleRate: 44100, channels: 1)!
        let file = try AVAudioFile(forWriting: url, settings: format.settings)
        let buffer = AVAudioPCMBuffer(pcmFormat: file.processingFormat, frameCapacity: 44100)!
        buffer.frameLength = 44100  // one second of zero-filled (silent) frames
        for _ in 0..<seconds { try file.write(from: buffer) }
    }
}
