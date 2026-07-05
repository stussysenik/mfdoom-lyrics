import Foundation
import DoomsdayCore

/// Drives the search FSM (INV-6): Idle → Encoding → Searching → Results / Failed. Encoding is
/// the on-device Core ML query encoder; searching is the core hybrid engine (FTS5 exact pinned
/// above brute-force cosine). Views render `state`; they never touch the engine or encoder.
@MainActor
final class SearchStore: ObservableObject {
    @Published private(set) var state: SearchState = SearchStateIdle()

    private var engine: SearchEngine?
    private var encoder: CoreMLQueryEncoder?

    func configure(engine: SearchEngine, encoder: CoreMLQueryEncoder) {
        self.engine = engine
        self.encoder = encoder
    }

    var results: [LyricHit] { (state as? SearchStateResults)?.hits ?? [] }

    func submit(_ query: String) {
        state = SearchStateKt.reduce(state: state, event: SearchEventSubmit(query: query))
        guard state is SearchStateEncoding, let engine, let encoder else { return }
        Task {
            do {
                let vec = try encoder.vector(for: query)
                state = SearchStateKt.reduce(state: state, event: SearchEventEncoded())
                let hits = engine.search(queryText: query, queryVec: vec, limit: 20)
                state = SearchStateKt.reduce(state: state, event: SearchEventCompleted(hits: hits))
            } catch {
                state = SearchStateKt.reduce(state: state, event: SearchEventFailed(reason: .encoderFailed))
            }
        }
    }

    func clear() {
        state = SearchStateKt.reduce(state: state, event: SearchEventCleared())
    }
}
