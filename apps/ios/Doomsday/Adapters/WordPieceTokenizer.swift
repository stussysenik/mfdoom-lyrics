import Foundation

/// BERT uncased WordPiece tokenizer — the runtime half of the encoder contract. It must map
/// query text to the exact `input_ids` the MiniLM Core ML model was traced against, so it
/// mirrors HuggingFace `BertTokenizer(do_lower_case=True)`: clean → lower → strip accents →
/// split on punctuation → greedy WordPiece. `vocab.txt` (line index = id) is bundled by ETL
/// stage 6; parity with sentence-transformers is asserted there to cosine ≥ 0.999.
struct WordPieceTokenizer {
    private let vocab: [String: Int32]
    private let unk: Int32, cls: Int32, sep: Int32
    private let maxSeq: Int
    private let maxWordChars = 100

    init?(vocabURL: URL, maxSeq: Int = 128) {
        guard let text = try? String(contentsOf: vocabURL, encoding: .utf8) else { return nil }
        var map: [String: Int32] = [:]
        for (i, line) in text.split(separator: "\n", omittingEmptySubsequences: false).enumerated() {
            let tok = String(line)
            if tok.isEmpty && i == text.split(separator: "\n", omittingEmptySubsequences: false).count - 1 { continue }
            map[tok] = Int32(i)
        }
        guard let unk = map["[UNK]"], let cls = map["[CLS]"], let sep = map["[SEP]"] else { return nil }
        self.vocab = map; self.unk = unk; self.cls = cls; self.sep = sep; self.maxSeq = maxSeq
    }

    /// Returns padded `(inputIds, attentionMask)` of length `maxSeq`.
    func encode(_ query: String) -> (ids: [Int32], mask: [Int32]) {
        var ids: [Int32] = [cls]
        outer: for basic in basicTokenize(query) {
            for piece in wordPiece(basic) {
                if ids.count >= maxSeq - 1 { break outer }  // reserve room for [SEP]
                ids.append(piece)
            }
        }
        ids.append(sep)
        let mask = [Int32](repeating: 1, count: ids.count)
        if ids.count < maxSeq {
            ids += [Int32](repeating: 0, count: maxSeq - ids.count)
            return (ids, mask + [Int32](repeating: 0, count: maxSeq - mask.count))
        }
        return (ids, mask)
    }

    // MARK: - Basic tokenization (lower, strip accents, split punctuation)

    private func basicTokenize(_ text: String) -> [String] {
        var out: [String] = []
        for whitespaceToken in cleaned(text).split(whereSeparator: { $0 == " " }) {
            let lowered = whitespaceToken.lowercased()
            var current = ""
            for scalar in lowered.unicodeScalars {
                if scalar.properties.generalCategory == .nonspacingMark { continue }  // strip accents
                if Self.isPunctuation(scalar) {
                    if !current.isEmpty { out.append(current); current = "" }
                    out.append(String(scalar))
                } else {
                    current.unicodeScalars.append(scalar)
                }
            }
            if !current.isEmpty { out.append(current) }
        }
        return out
    }

    /// Replace control chars with nothing and any whitespace with a single space.
    private func cleaned(_ text: String) -> String {
        var out = String.UnicodeScalarView()
        for s in text.unicodeScalars {
            if s == "\u{0}" || s == "\u{FFFD}" { continue }
            if s.properties.generalCategory == .control || s.properties.generalCategory == .format { continue }
            out.append(s.properties.isWhitespace ? " " : s)
        }
        return String(out)
    }

    // MARK: - WordPiece (greedy longest-match with ## continuation)

    private func wordPiece(_ token: String) -> [Int32] {
        if token.count > maxWordChars { return [unk] }
        let chars = Array(token.unicodeScalars)
        var pieces: [Int32] = []
        var start = 0
        while start < chars.count {
            var end = chars.count
            var matched: Int32?
            while start < end {
                var sub = String(String.UnicodeScalarView(chars[start..<end]))
                if start > 0 { sub = "##" + sub }
                if let id = vocab[sub] { matched = id; break }
                end -= 1
            }
            guard let id = matched else { return [unk] }  // any unmatched subpiece ⇒ whole word UNK
            pieces.append(id)
            start = end
        }
        return pieces
    }

    private static func isPunctuation(_ s: Unicode.Scalar) -> Bool {
        let v = s.value
        if (v >= 33 && v <= 47) || (v >= 58 && v <= 64) || (v >= 91 && v <= 96) || (v >= 123 && v <= 126) {
            return true
        }
        switch s.properties.generalCategory {
        case .connectorPunctuation, .dashPunctuation, .openPunctuation, .closePunctuation,
             .initialPunctuation, .finalPunctuation, .otherPunctuation:
            return true
        default:
            return false
        }
    }
}
