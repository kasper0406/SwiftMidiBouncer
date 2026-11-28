//
//  swift_tests.swift
//  Regression tests for SwiftMidiBouncer Swift renderer, timing, ordering, and generator.
//
//  Run with:
//    swiftc -parse-as-library -o /tmp/swift_tests \
//      "Sound Generator/Sound Generator/misc.swift" \
//      "Sound Generator/Sound Generator/renderer.swift" \
//      "Sound Generator/Sound Generator/generator.swift" \
//      "Sound Generator/Sound Generator/generate_form_midi.swift" \
//      "Sound Generator/Sound Generator/play_random.swift" \
//      tests/swift_tests.swift && /tmp/swift_tests
//

import Foundation
import AVFoundation

private var failedTests = 0
private var passedTests = 0

private func expect(_ condition: Bool, _ message: String, file: String = #file, line: Int = #line) {
    if condition {
        passedTests += 1
    } else {
        failedTests += 1
        fputs("FAIL [\(file):\(line)]: \(message)\n", stderr)
    }
}

private func expectApprox(_ actual: Double, _ expected: Double, tol: Double = 1e-6, _ message: String, file: String = #file, line: Int = #line) {
    expect(abs(actual - expected) <= tol, "\(message) (actual=\(actual), expected=\(expected))", file: file, line: line)
}

private func testTempoMapSingleAndDefaultTempo() {
    let defaultEvents: [MidiEvent] = [
        .NoteEvent(0.0, Note(time: 0.0, duration: 1.0, key: 60, velocity: 100)),
        .NoteEvent(2.0, Note(time: 2.0, duration: 0.5, key: 64, velocity: 127)),
    ]
    let csv = noteEventsToCsv(events: defaultEvents)
    let lines = csv.split(separator: "\n").map(String.init)
    expect(lines == ["0.0,0.5,60,0.79", "1.0,0.25,64,1.00"], "Default 120 BPM CSV mismatch: \(lines)")
}

private func testTempoMapPiecewiseMultiTempo() {
    // 0..4 beats at 60 BPM (4.0s), 4..8 beats at 120 BPM (2.0s -> 6.0s), 8..∞ at 90 BPM (2/3 s/beat)
    let events: [MidiEvent] = [
        .MessageEvent(0.0, .Tempo(60.0)),
        .NoteEvent(3.0, Note(time: 3.0, duration: 2.0, key: 60, velocity: 100)), // [3.0s, 4.5s] -> dur 1.5s
        .MessageEvent(4.0, .Tempo(120.0)),
        .NoteEvent(4.0, Note(time: 4.0, duration: 1.0, key: 62, velocity: 100)), // [4.0s, 4.5s] -> dur 0.5s
        .NoteEvent(6.0, Note(time: 6.0, duration: 3.0, key: 64, velocity: 100)), // [5.0s, 6.6667s] -> dur 1.67s
        .MessageEvent(8.0, .Tempo(90.0)),
        .NoteEvent(10.0, Note(time: 10.0, duration: 1.5, key: 65, velocity: 100)), // [7.3333s, 8.3333s] -> dur 1.0s
    ]

    let tempoMap = TempoMap(events: events)
    let engine = AVAudioEngine()
    let seq = AVAudioSequencer(audioEngine: engine)
    seq.tempoTrack.addEvent(AVExtendedTempoEvent(tempo: 60.0), at: 0.0)
    seq.tempoTrack.addEvent(AVExtendedTempoEvent(tempo: 120.0), at: 4.0)
    seq.tempoTrack.addEvent(AVExtendedTempoEvent(tempo: 90.0), at: 8.0)

    for beat in [0.0, 3.0, 4.0, 5.0, 6.0, 8.0, 9.0, 10.0, 11.5] {
        expectApprox(tempoMap.seconds(forBeat: beat), seq.seconds(forBeats: beat), tol: 1e-6, "TempoMap vs AVAudioSequencer at beat \(beat)")
    }

    let csv = noteEventsToCsv(events: events)
    let noteLines = csv.split(separator: "\n").map(String.init).filter { !$0.hasPrefix("%") }
    expect(noteLines == [
        "3.0,1.5,60,0.79",
        "4.0,0.5,62,0.79",
        "5.0,1.67,64,0.79",
        "7.33,1.0,65,0.79",
    ], "Multi-tempo CSV lines mismatch: \(noteLines)")

    // Verify monotonicity
    let times = noteLines.map { Double($0.split(separator: ",")[0])! }
    for i in 1..<times.count {
        expect(times[i] >= times[i - 1], "Timestamps must be monotonic: \(times)")
    }
}

private func testTempoMapEdgeCases() {
    // Unsorted events, delayed first tempo change (0..2 at default 120 BPM = 1.0s), duplicate beat override, invalid tempo ignored
    let events: [MidiEvent] = [
        .MessageEvent(2.0, .Tempo(60.0)),
        .MessageEvent(2.0, .Tempo(240.0)), // supersedes 60 BPM at beat 2
        .MessageEvent(4.0, .Tempo(0.0)),   // invalid, ignored
        .MessageEvent(4.0, .Tempo(-30.0)), // invalid, ignored
    ]
    let tempoMap = TempoMap(events: events)
    expectApprox(tempoMap.seconds(forBeat: 2.0), 1.0, "Default 120 BPM before first tempo change")
    expectApprox(tempoMap.seconds(forBeat: 6.0), 2.0, "240 BPM supersedes 60 BPM at beat 2 and ignores invalid tempos")
}

private func testNoteStrictWeakOrdering() {
    let sampleNotes: [Note] = [
        Note(time: 0.0, duration: 1.0, key: 60, velocity: 80),
        Note(time: 0.0, duration: 1.0, key: 60, velocity: 100),
        Note(time: 0.0, duration: 0.5, key: 60, velocity: 100),
        Note(time: 0.0, duration: 1.0, key: 64, velocity: 90),
        Note(time: 0.0, duration: 1.0, key: 67, velocity: 90),
        Note(time: 1.0, duration: 0.5, key: 48, velocity: 70),
        Note(time: 1.0, duration: 0.5, key: 60, velocity: 70),
    ]

    for a in sampleNotes {
        expect(!(a < a), "Irreflexivity violated for \(a)")
        for b in sampleNotes {
            if a < b {
                expect(!(b < a), "Asymmetry violated for \(a) and \(b)")
            }
            let eq = !(a < b) && !(b < a)
            expect(eq == (a == b), "Comparable/Equatable consistency violated for \(a) and \(b)")
            for c in sampleNotes {
                if a < b && b < c {
                    expect(a < c, "Transitivity violated for \(a), \(b), \(c)")
                }
            }
        }
    }

    var chord: [Note] = []
    for i in 0..<128 {
        chord.append(Note(time: 1.0, duration: 0.5, key: UInt8(72 - (i % 12)), velocity: UInt8(60 + (i % 5))))
    }
    let sortedChord = chord.sorted()
    for i in 1..<sortedChord.count {
        expect(!(sortedChord[i] < sortedChord[i - 1]), "Sorted chord out of order at index \(i)")
    }
}

private func testMidiEventOrderingAndEquality() {
    let eqEvent = MidiEvent.MessageEvent(0.0, .EffectSettings(.Eq("bypass=true")))
    let revEvent = MidiEvent.MessageEvent(0.0, .EffectSettings(.Reverb("bypass=false")))
    let tempoEvent = MidiEvent.MessageEvent(0.0, .Tempo(120.0))
    let tsEvent = MidiEvent.MessageEvent(0.0, .TimeSignature(TimeSignature(notesPerBar: 4, noteValue: 4)))
    let noteEvent = MidiEvent.NoteEvent(0.0, Note(time: 0.0, duration: 1.0, key: 60, velocity: 100))

    expect(eqEvent != revEvent, "Distinct EffectSettings must not compare equal")
    expect(tempoEvent < tsEvent, "Tempo should sort before TimeSignature")
    expect(tsEvent < eqEvent, "TimeSignature should sort before EffectSettings")
    expect(eqEvent < revEvent, "Eq should sort before Reverb")
    expect(revEvent < noteEvent, "MessageEvent should sort before NoteEvent at same timestamp")

    let sorted = [noteEvent, revEvent, eqEvent, tsEvent, tempoEvent].sorted()
    expect(sorted == [tempoEvent, tsEvent, eqEvent, revEvent, noteEvent], "MidiEvent sorted order mismatch")
}

private func testSmfTimeSignatureEncoding() throws {
    let renderer = try SampleRenderer()
    let cases: [(TimeSignature, [UInt8])] = [
        (TimeSignature(notesPerBar: 4, noteValue: 4), [0xFF, 0x58, 0x04, 0x04, 0x02, 0x18, 0x08]),
        (TimeSignature(notesPerBar: 6, noteValue: 8), [0xFF, 0x58, 0x04, 0x06, 0x03, 0x18, 0x08]),
        (TimeSignature(notesPerBar: 2, noteValue: 2), [0xFF, 0x58, 0x04, 0x02, 0x01, 0x18, 0x08]),
    ]

    for (ts, expectedPattern) in cases {
        renderer.clearTracks()
        renderer.setTempoAndTimeSignature(tempo: 120.0, timeSignature: ts)
        renderer.stage(note: Note(time: 0.0, duration: 1.0, key: 60, velocity: 100))
        let tmpUrl = URL(fileURLWithPath: NSTemporaryDirectory()).appendingPathComponent("test_ts_\(UUID().uuidString).mid")
        defer { try? FileManager.default.removeItem(at: tmpUrl) }
        try renderer.writeMidiFile(midiFileURL: tmpUrl)
        let bytes = Array(try Data(contentsOf: tmpUrl))
        let found = bytes.indices.contains { idx in
            idx + expectedPattern.count <= bytes.count && Array(bytes[idx..<(idx + expectedPattern.count)]) == expectedPattern
        }
        expect(found, "Expected SMF time signature bytes \(expectedPattern) for \(ts.notesPerBar)/\(ts.noteValue)")
    }
}

private func testTranspositionRangeAndClamp() throws {
    let spec = InstrumentSpec(url: URL(fileURLWithPath: "dummy.exs"), keyRange: 21...108, category: "piano", sampleName: "test")

    // Normal in-range
    let normal: [MidiEvent] = [.NoteEvent(0.0, Note(time: 0.0, duration: 1.0, key: 60, velocity: 100))]
    expect(transpositionRange(spec, normal) == -7...7, "Normal mid-range should allow -7...7")

    // Tight near lower bound (key 24 -> lowerBound = -3)
    let nearLow: [MidiEvent] = [.NoteEvent(0.0, Note(time: 0.0, duration: 1.0, key: 24, velocity: 100))]
    expect(transpositionRange(spec, nearLow) == -3...7, "Near lower bound should allow -3...7")

    // Out-of-range track requiring >7 shift (previously crashed with ClosedRange lower > upper)
    let tooLow: [MidiEvent] = [.NoteEvent(0.0, Note(time: 0.0, duration: 1.0, key: 12, velocity: 100))]
    expect(transpositionRange(spec, tooLow) == nil, "Track with key 12 cannot fit 21...108 within ±7")

    // Wide span exceeding keyRange
    let tooWide: [MidiEvent] = [
        .NoteEvent(0.0, Note(time: 0.0, duration: 1.0, key: 18, velocity: 100)),
        .NoteEvent(1.0, Note(time: 1.0, duration: 1.0, key: 112, velocity: 100)),
    ]
    expect(transpositionRange(spec, tooWide) == nil, "Too-wide track should return nil instead of crashing")

    // Empty events
    expect(transpositionRange(spec, []) == nil, "Empty events should return nil")

    // Transpose clamping
    let renderer = try SampleRenderer()
    renderer.stage(note: Note(time: 0.0, duration: 1.0, key: 3, velocity: 100))
    renderer.transpose(trackSelect: 0, amount: -10)
    let clampedLow = try renderer.getStagedEvents(trackSelect: 0).compactMap { event -> UInt8? in
        if case let .NoteEvent(_, note) = event { return note.key }
        return nil
    }
    expect(clampedLow == [0], "Transpose below 0 should clamp to 0, got \(clampedLow)")
}

private func testSoloTrackRenderLength() throws {
    let renderer = try SampleRenderer()
    renderer.clearTracks()
    renderer.setTempoAndTimeSignature(tempo: 120.0, timeSignature: TimeSignature(notesPerBar: 4, noteValue: 4))
    let t0 = renderer.sequencer.createAndAppendTrack()
    t0.addEvent(AVMIDINoteEvent(channel: 0, key: 60, velocity: 100, duration: 1.0), at: 0.0) // 0.5s
    let t1 = renderer.sequencer.createAndAppendTrack()
    t1.addEvent(AVMIDINoteEvent(channel: 0, key: 72, velocity: 100, duration: 2.0), at: 6.0) // ends at 4.0s

    renderer.soloTrack(trackSelect: 0)
    let wavUrl = URL(fileURLWithPath: NSTemporaryDirectory()).appendingPathComponent("test_solo_\(UUID().uuidString).wav")
    defer { try? FileManager.default.removeItem(at: wavUrl) }
    try renderer.generateWav(outputUrl: wavUrl)

    let audioFile = try AVAudioFile(forReading: wavUrl)
    let durationSec = Double(audioFile.length) / audioFile.fileFormat.sampleRate
    expect(durationSec < 1.0, "Soloed 0.5s track should render < 1.0s (got \(durationSec)s, not unsoloed 4.0s track)")
}

private func testStageRejectsOverlappingSameKey() throws {
    let renderer = try SampleRenderer()
    renderer.clearTracks()
    renderer.stage(note: Note(time: 1.0, duration: 2.0, key: 60, velocity: 100)) // [1.0, 3.0)
    renderer.stage(note: Note(time: 2.0, duration: 1.0, key: 60, velocity: 100)) // overlaps [2.0, 3.0) -> reject
    renderer.stage(note: Note(time: 0.5, duration: 1.0, key: 60, velocity: 100)) // overlaps [1.0, 1.5) -> reject
    renderer.stage(note: Note(time: 3.0, duration: 1.0, key: 60, velocity: 100)) // back-to-back [3.0, 4.0) -> accept
    renderer.stage(note: Note(time: 2.0, duration: 1.0, key: 64, velocity: 100)) // different key -> accept

    let notes = try renderer.getStagedEvents(trackSelect: 0).compactMap { event -> Note? in
        if case let .NoteEvent(_, note) = event { return note }
        return nil
    }
    expect(notes.count == 3, "Expected 3 non-overlapping staged notes, got \(notes.count): \(notes)")
    expect(notes.map { ($0.time, $0.key) }.elementsEqual([(1.0, 60), (2.0, 64), (3.0, 60)], by: ==), "Unexpected staged notes: \(notes)")
}

private func testEqBandsAndNormalizeAudio() throws {
    let renderer = try SampleRenderer()
    renderer.pickRandomEffectPreset()
    expect(renderer.eq.bands.allSatisfy { !$0.bypass }, "All EQ bands should be un-bypassed after pickRandomEffectPreset")

    // Test normalizing a WAV file peaks at 1.0
    let wavUrl = URL(fileURLWithPath: NSTemporaryDirectory()).appendingPathComponent("test_norm_\(UUID().uuidString).wav")
    defer { try? FileManager.default.removeItem(at: wavUrl) }
    let format = AVAudioFormat(commonFormat: .pcmFormatFloat32, sampleRate: 44100, channels: 2, interleaved: false)!
    let buf = AVAudioPCMBuffer(pcmFormat: format, frameCapacity: 1024)!
    buf.frameLength = 1024
    for ch in 0..<2 {
        for i in 0..<1024 {
            buf.floatChannelData![ch][i] = Float(sin(Double(i) * 0.1)) * 0.25
        }
    }
    do {
        let outFile = try AVAudioFile(forWriting: wavUrl, settings: renderer.wavSettings, commonFormat: .pcmFormatFloat32, interleaved: false)
        try outFile.write(from: buf)
    }
    try SampleRenderer.normalizeAudioFile(audioFileUrl: wavUrl)
    let readFile = try AVAudioFile(forReading: wavUrl)
    let readBuf = AVAudioPCMBuffer(pcmFormat: readFile.processingFormat, frameCapacity: UInt32(readFile.length))!
    try readFile.read(into: readBuf)
    var peak: Float = 0.0
    for ch in 0..<Int(readBuf.format.channelCount) {
        for i in 0..<Int(readBuf.frameLength) {
            peak = max(peak, abs(readBuf.floatChannelData![ch][i]))
        }
    }
    expectApprox(Double(peak), 1.0, tol: 1e-4, "Normalized WAV peak should be 1.0")
}

private func testEventGeneratorFixes() {
    // Mode.aeolian on C major scale -> C natural minor [0, 2, 3, 5, 7, 8, 10, 12]
    let majorScale = [0, 2, 4, 5, 7, 9, 11, 12]
    let replacements = Mode.aeolian.replacements()
    let aeolianScale = majorScale.map { replacements[$0] ?? $0 }
    expect(aeolianScale == [0, 2, 3, 5, 7, 8, 10, 12], "Mode.aeolian produced wrong scale: \(aeolianScale)")

    // selectElement handles sum slightly < 1.0 without returning nil
    let probs = [0.3333333, 0.3333333, 0.3333333]
    for _ in 0..<1000 {
        expect(selectElement(from: [1, 2, 3], basedOn: probs) != nil, "selectElement should not return nil on valid distribution")
    }
    expect(selectElement(from: [Int](), basedOn: []) == nil, "selectElement on empty array should return nil")

    // humanizeEvents beat jitter scales UP with tempo (beats = seconds * tempo / 60)
    let baseNotes = (0..<400).map { _ in Note(time: 100.0, duration: 10.0, key: 60, velocity: 100) }
    var slowVarSum = 0.0
    var fastVarSum = 0.0
    let trials = 20
    for _ in 0..<trials {
        let slow = humanizeEvents(baseNotes, tempo: 60.0)
        let fast = humanizeEvents(baseNotes, tempo: 240.0)
        slowVarSum += slow.map { pow($0.time - 100.0, 2) }.reduce(0, +) / Double(slow.count)
        fastVarSum += fast.map { pow($0.time - 100.0, 2) }.reduce(0, +) / Double(fast.count)
    }
    // 240 BPM has 4x beats/sec -> ~16x variance in beats compared to 60 BPM
    expect(fastVarSum > slowVarSum * 4.0, "humanizeEvents beat variance should scale up with tempo (fast=\(fastVarSum), slow=\(slowVarSum))")
}

@main
struct SwiftTestsMain {
    static func main() throws {
        testTempoMapSingleAndDefaultTempo()
        testTempoMapPiecewiseMultiTempo()
        testTempoMapEdgeCases()
        testNoteStrictWeakOrdering()
        testMidiEventOrderingAndEquality()
        try testSmfTimeSignatureEncoding()
        try testTranspositionRangeAndClamp()
        try testSoloTrackRenderLength()
        try testStageRejectsOverlappingSameKey()
        try testEqBandsAndNormalizeAudio()
        testEventGeneratorFixes()

        print("Swift regression tests finished: \(passedTests) passed, \(failedTests) failed")
        if failedTests > 0 {
            exit(1)
        }
    }
}
