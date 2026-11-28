//
//  misc.swift
//  Sound Generator
//
//  Created by Kasper Nielsen on 11/01/2024.
//

import Foundation
import AVFoundation

struct InstrumentSpec {
    // File information
    var url: URL

    // Register information in Midi key numbering
    var keyRange: ClosedRange<Int>

    // The name of the instrument
    var category: String // Category, fx `piano, `viloa`, `violin`, etc.
    var sampleName: String // Fx `Yamaha7C`, 'c-and-p`, etc.

    var gainCorrection: Float?
}

func isBufferAllZeros(buffer: AVAudioPCMBuffer) -> Bool {
    if let bufferData = buffer.floatChannelData {
        for channel in 0..<Int(buffer.format.channelCount) {
            for sample in 0..<Int(buffer.frameLength) {
                let value = bufferData.advanced(by: channel).pointee.advanced(by: sample).pointee
                if value != 0 {
                    return false
                }
            }
        }
        return true
    }
    return true
}

func roundToDecimal(_ value: Double, places: Int) -> Double {
    let multiplier = pow(10.0, Double(places))
    return round(value * multiplier) / multiplier
}

struct TempoSegment {
    let startBeat: Double
    let startSeconds: Double
    var bpm: Double
}

struct TempoMap {
    private let segments: [TempoSegment]

    init(events: [MidiEvent], defaultTempo: Double = 120.0) {
        var tempoEvents: [(beat: Double, order: Int, bpm: Double)] = []
        for (index, event) in events.enumerated() {
            if case let .MessageEvent(timestamp, .Tempo(bpm)) = event,
               bpm.isFinite && bpm > 0.0 {
                tempoEvents.append((beat: timestamp, order: index, bpm: bpm))
            }
        }
        tempoEvents.sort { lhs, rhs in
            if lhs.beat == rhs.beat {
                return lhs.order < rhs.order
            }
            return lhs.beat < rhs.beat
        }

        var built: [TempoSegment] = [
            TempoSegment(startBeat: 0.0, startSeconds: 0.0, bpm: defaultTempo)
        ]
        for change in tempoEvents {
            let beat = max(0.0, change.beat)
            var last = built[built.count - 1]
            if beat == last.startBeat {
                last.bpm = change.bpm
                built[built.count - 1] = last
            } else {
                let elapsedSeconds = (beat - last.startBeat) * 60.0 / last.bpm
                built.append(TempoSegment(
                    startBeat: beat,
                    startSeconds: last.startSeconds + elapsedSeconds,
                    bpm: change.bpm
                ))
            }
        }
        self.segments = built
    }

    func seconds(forBeat beat: Double) -> Double {
        var low = 0
        var high = segments.count - 1
        while low < high {
            let mid = (low + high + 1) / 2
            if segments[mid].startBeat <= beat {
                low = mid
            } else {
                high = mid - 1
            }
        }
        let segment = segments[low]
        return segment.startSeconds + (beat - segment.startBeat) * 60.0 / segment.bpm
    }
}

func beatsToSeconds(_ beats: Double, _ tempo: Double) -> Double {
    return roundToDecimal(beats / (tempo / 60.0), places: 2)
}

func noteEventsToCsv(events: [MidiEvent]) -> String {
    let tempoMap = TempoMap(events: events)

    var csv = ""
    for event in events {
        switch event {
        case .NoteEvent(_, let note):
            let velocityFraction = String(format: "%.2f", Double(note.velocity)/127.0)

            let startSeconds = tempoMap.seconds(forBeat: note.time)
            let endSeconds = tempoMap.seconds(forBeat: note.time + note.duration)
            let timeInSeconds = roundToDecimal(startSeconds, places: 2)
            let durationInSeconds = roundToDecimal(max(0.0, endSeconds - startSeconds), places: 2)

            csv += "\(timeInSeconds),\(durationInSeconds),\(note.key),\(velocityFraction)\n"
        case .MessageEvent(_, let message):
            switch message {
            case .Tempo(let newTempo):
                csv += "%tempo=\(newTempo)\n"
            case .TimeSignature(let newTimeSignature):
                csv += "%timeSignature=\(newTimeSignature.notesPerBar)/\(newTimeSignature.noteValue)\n"
            case .EffectSettings(let effectSettings):
                switch effectSettings {
                case .Compressor(let compressorSpec):
                    csv += "%compressor," + compressorSpec
                case .Eq(let eqSpec):
                    csv += "%eq," + eqSpec
                case .Reverb(let reverbSpec):
                    csv += "%reverb," + reverbSpec
                case .TimePitch(let timePitchSpec):
                    csv += "%timepitch," + timePitchSpec
                }
                csv += "\n"
            }
        }

    }
    return csv
}

func createTemporaryCopyOfFile(originalFilePath: URL) throws -> URL {
    let fileManager = FileManager.default

    // Get the temporary directory
    let tempDirectoryURL = URL(fileURLWithPath: NSTemporaryDirectory(), isDirectory: true)

    // Generate a unique file name (you can also use a more specific name or extension)
    var tempFileURL = tempDirectoryURL.appendingPathComponent(UUID().uuidString)
    tempFileURL = tempFileURL.appendingPathExtension(originalFilePath.pathExtension)

    // Copy the original file to the temporary file path
    try fileManager.copyItem(atPath: originalFilePath.path, toPath: tempFileURL.path)
    return tempFileURL
}
