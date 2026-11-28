//
//  generate_form_midi.swift
//  Sound Generator
//
//  Created by Kasper Nielsen on 09/05/2024.
//

import Foundation
import AVFoundation

func transpositionRange(_ instrument: InstrumentSpec, _ events: [MidiEvent]) -> ClosedRange<Int>? {
    var minNote: Int?
    var maxNote: Int?
    for event in events {
        if case let MidiEvent.NoteEvent(_, note) = event {
            let key = Int(note.key)
            minNote = minNote.map { min($0, key) } ?? key
            maxNote = maxNote.map { max($0, key) } ?? key
        }
    }
    guard let minNote, let maxNote else {
        return nil
    }
    let lowerBound = max(-7, instrument.keyRange.lowerBound - minNote)
    let upperBound = min(7, instrument.keyRange.upperBound - maxNote)
    guard lowerBound <= upperBound else {
        return nil
    }
    // Limit the transposition range to 7 semitones in either direction
    return lowerBound ... upperBound
}

func generate_from_midi(midiFile: URL, instruments: [InstrumentSpec], outputDirectory: URL) throws {
    let renderer = try SampleRenderer()

    try renderer.loadFromMidiFile(midiFileURL: midiFile)
    let trackCount = renderer.getTrackCount()

    for instrument in instruments {
        let instrumentCopy = try createTemporaryCopyOfFile(originalFilePath: instrument.url)
        defer { try? FileManager.default.removeItem(at: instrumentCopy) }
        try renderer.useInstrument(instrumentPack: instrumentCopy, instrument.gainCorrection)

        for track in 0..<trackCount {
            print("Processing track \(track)")
            renderer.soloTrack(trackSelect: track)

            let originalEvents = try renderer.getStagedEvents(trackSelect: track)
            if originalEvents.isEmpty {
                print("Skipping track \(track) as it is empty")
                continue
            }

            guard let transpositions = transpositionRange(instrument, originalEvents) else {
                print("Skipping track \(track) as its note range cannot fit \(instrument.keyRange) within ±7 semitones")
                continue
            }
            print("Doing transpositions \(transpositions) for track \(track)")

            renderer.transpose(trackSelect: track, amount: transpositions.lowerBound)
            var currentShift = transpositions.lowerBound
            defer {
                if currentShift != 0 {
                    renderer.transpose(trackSelect: track, amount: -currentShift)
                }
            }
            for transposition in transpositions {
                print("Bouncing transposition \(transposition) for track \(track)")
                renderer.pickRandomEffectPreset()

                let instrumentName = "\(instrument.category)_\(instrument.sampleName)"
                let fileName = "\(track)_\(instrumentName)_\(transposition)"
                let aacOutputFile = outputDirectory.appending(path: "\(fileName).aac")
                let csvOutputFile = outputDirectory.appending(path: "\(fileName).csv")

                try renderer.generateAac(outputUrl: aacOutputFile)
                try SampleRenderer.normalizeAudioFile(audioFileUrl: aacOutputFile)

                let csvString = noteEventsToCsv(events: try renderer.getStagedEvents(trackSelect: track))
                try csvString.write(to: csvOutputFile, atomically: false, encoding: .utf8)

                if transposition != transpositions.upperBound {
                    renderer.transpose(trackSelect: track, amount: 1)
                    currentShift += 1
                }
            }
        }
    }
}
