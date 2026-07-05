import Foundation
import CoreML
import DoomsdayCore

/// `QueryEncoderPort` backed by the bundled MiniLM Core ML model (design: on-device, offline,
/// INV-3). Tokenize → model (masked-mean-pool + L2-normalize are baked into the traced graph,
/// so the 384-dim output drops straight into `SearchEngine`'s cosine, which assumes unit vecs).
final class CoreMLQueryEncoder: QueryEncoderPort {
    private let model: QueryEncoder
    private let tokenizer: WordPieceTokenizer
    private let dims = 384
    private let seqLen = 128

    enum EncoderError: Error { case vocabMissing, modelMissing }

    init() throws {
        guard let vocabURL = Bundle.main.url(forResource: "vocab", withExtension: "txt"),
              let tokenizer = WordPieceTokenizer(vocabURL: vocabURL, maxSeq: 128) else {
            throw EncoderError.vocabMissing
        }
        self.tokenizer = tokenizer
        self.model = try QueryEncoder(configuration: MLModelConfiguration())
    }

    /// Synchronous embed used by the search flow; Core ML inference on a 128-token MiniLM is
    /// sub-10 ms, so no threading ceremony is warranted.
    func vector(for text: String) throws -> KotlinFloatArray {
        let (ids, mask) = tokenizer.encode(text)
        let input = try QueryEncoderInput(
            input_ids: multiArray(ids), attention_mask: multiArray(mask))
        let out = try model.prediction(input: input).embedding

        let result = KotlinFloatArray(size: Int32(dims))
        for i in 0..<dims { result.set(index: Int32(i), value: out[i].floatValue) }
        return result
    }

    // QueryEncoderPort (suspend) — delegate to the synchronous path.
    func encode(text: String, completionHandler: @escaping (KotlinFloatArray?, Error?) -> Void) {
        do { completionHandler(try vector(for: text), nil) }
        catch { completionHandler(nil, error) }
    }

    private func multiArray(_ values: [Int32]) throws -> MLMultiArray {
        let array = try MLMultiArray(shape: [1, NSNumber(value: seqLen)], dataType: .int32)
        let ptr = array.dataPointer.bindMemory(to: Int32.self, capacity: values.count)
        for (i, v) in values.enumerated() { ptr[i] = v }
        return array
    }
}
