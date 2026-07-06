import Foundation
import DoomsdayCore

/// Owns the read-only `Dataset` and drives the dataset-open FSM (INV-6). Every browse
/// screen reads catalog rows through this one store; no view touches SQLite (INV-5).
@MainActor
final class LibraryStore: ObservableObject {
    @Published private(set) var state: DatasetState = DatasetStateOpening()
    @Published private(set) var artists: [Artist] = []

    /// trackId → title, for labelling search hits. Empty until the dataset opens.
    private(set) var trackTitles: [String: String] = [:]

    func title(forTrack id: String) -> String { trackTitles[id] ?? "" }

    private(set) var dataset: Dataset?
    /// Built once at open (loads every line vector into a flat array); shared by search.
    private(set) var searchEngine: SearchEngine?

    /// Opens the bundled dataset once. The app bundle is read-only, so the packed
    /// `doom.db` is copied to Application Support and opened there — never mutated (INV-4).
    func open() {
        guard dataset == nil else { return }
        do {
            let path = try Self.materializeDatabase()
            let ds = Dataset(driver: IosDriverKt.openReadOnlyDriver(path: path))
            guard let version = ds.schemaVersion()?.int32Value, let sha = ds.datasetSha256() else {
                state = DatasetStateKt.reduce(state: state, event: DatasetEventFailed(reason: .integrity))
                return
            }
            dataset = ds
            artists = ds.artists()
            trackTitles = ds.trackTitles()
            searchEngine = ds.searchEngine()
            state = DatasetStateKt.reduce(state: state, event: DatasetEventOpened(schemaVersion: version, datasetSha256: sha))
        } catch {
            state = DatasetStateKt.reduce(state: state, event: DatasetEventFailed(reason: .missing))
        }
    }

    func albums(of artist: Artist) -> [Album] {
        dataset?.albums(artistId: artist.id) ?? []
    }

    func tracks(in album: Album) -> [Track] {
        dataset?.tracks(albumId: album.id) ?? []
    }

    /// Flattened album list, for pickers outside the main browse tree (telemetry).
    func allAlbums() -> [Album] { artists.flatMap { albums(of: $0) } }

    // MARK: - Telemetry (musicology) — deferred stage-3 tables, may be empty (INV-3)

    func audioFeatures(for track: Track) -> Audio_features? { dataset?.audioFeatures(trackId: track.id) }
    func featureFrames(for track: Track) -> [FeatureFramesForTrack] { dataset?.featureFrames(trackId: track.id) ?? [] }

    // MARK: - Bundle → writable copy

    private static func materializeDatabase() throws -> String {
        guard let bundled = Bundle.main.url(forResource: "doom", withExtension: "db") else {
            throw CocoaError(.fileNoSuchFile)
        }
        let support = try FileManager.default.url(
            for: .applicationSupportDirectory, in: .userDomainMask, appropriateFor: nil, create: true)
        let dest = support.appendingPathComponent("doom.db")
        if !FileManager.default.fileExists(atPath: dest.path) {
            try FileManager.default.copyItem(at: bundled, to: dest)
        }
        return dest.path
    }
}
