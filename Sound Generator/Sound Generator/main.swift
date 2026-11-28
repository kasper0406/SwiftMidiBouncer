//
//  main.swift
//  Sound Generator
//
//  Created by Kasper Nielsen on 04/01/2024.
//

import Foundation

// TODO: Piano Perfect mix volume can be ultra low

if CommandLine.arguments.count < 3 {
    print("This program must be used as ./sound_generator {generate_random, from_midi} <output_dir> ...")
    print("  if generate_random: ./sound_generator generate_random <output_dir> <partition_number> <samples_per_instrument>")
    print("  if from_midi: ./sound_generator from_midi <output_dir> <midi_file>")
    exit(1)
}

let outputDirectory = URL(fileURLWithPath: CommandLine.arguments[2])

let cwd = FileManager.default.currentDirectoryPath
let pianoKeyRange = 21...108
let instruments = [
    InstrumentSpec(
        url: URL(fileURLWithPath: "\(cwd)/instruments/study_piano.exs"),
        keyRange: pianoKeyRange,
        category: "piano",
        sampleName: "study"
    ),
    InstrumentSpec(
        url: URL(fileURLWithPath: "\(cwd)/instruments/rose_piano.exs"),
        keyRange: pianoKeyRange,
        category: "piano",
        sampleName: "rose"
    ),
    InstrumentSpec(
        url: URL(fileURLWithPath: "\(cwd)/instruments/kawai_casette.exs"),
        keyRange: pianoKeyRange,
        category: "piano",
        sampleName: "kawai_casette"
    ),
    InstrumentSpec(
        url: URL(fileURLWithPath: "\(cwd)/instruments/everett_upright.exs"),
        keyRange: pianoKeyRange,
        category: "piano",
        sampleName: "everett_upright"
    ),
    InstrumentSpec(
        url: URL(fileURLWithPath: "\(cwd)/instruments/the_birdcage.exs"),
        keyRange: pianoKeyRange,
        category: "piano",
        sampleName: "the_birdcage"
    ),
    InstrumentSpec(
        url: URL(fileURLWithPath: "\(cwd)/instruments/broadwood.exs"),
        keyRange: pianoKeyRange,
        category: "piano",
        sampleName: "broadwood",
        gainCorrection: -6.0
    ),
    InstrumentSpec(
        url: URL(fileURLWithPath: "\(cwd)/instruments/yamaha_c2_mvp.exs"),
        keyRange: pianoKeyRange,
        category: "piano",
        sampleName: "yamaha_c2_mvp",
        gainCorrection: -6.0
    ),
    InstrumentSpec(
        url: URL(fileURLWithPath: "\(cwd)/instruments/yamaha_c3_palmmute.exs"),
        keyRange: pianoKeyRange,
        category: "piano",
        sampleName: "yamaha_c3_palmmute",
        gainCorrection: -6.0
    ),
    InstrumentSpec(
        url: URL(fileURLWithPath: "\(cwd)/instruments/church_steinway.exs"),
        keyRange: pianoKeyRange,
        category: "piano",
        sampleName: "church_steinway",
        gainCorrection: -10.0
    ),
    InstrumentSpec(
        url: URL(fileURLWithPath: "\(cwd)/instruments/glad_piano.exs"),
        keyRange: pianoKeyRange,
        category: "piano",
        sampleName: "glad_piano",
        gainCorrection: -6.0
    ),
    InstrumentSpec(
        url: URL(fileURLWithPath: "\(cwd)/instruments/bechstein_felt.exs"),
        keyRange: pianoKeyRange,
        category: "piano",
        sampleName: "bechstein_felt",
        gainCorrection: -6.0
    ),
    InstrumentSpec(
        url: URL(fileURLWithPath: "\(cwd)/instruments/yamaha_c7.exs"),
        keyRange: pianoKeyRange,
        category: "piano",
        sampleName: "yamaha_c7",
        gainCorrection: -6.0
    ),
    InstrumentSpec(
        url: URL(fileURLWithPath: "\(cwd)/instruments/kristiansand_concert_steinway.exs"),
        keyRange: pianoKeyRange,
        category: "piano",
        sampleName: "kristiansand_concert_steinway",
        gainCorrection: -6.0
    ),
    InstrumentSpec(
        url: URL(fileURLWithPath: "\(cwd)/instruments/vibraphone_keys.exs"),
        keyRange: pianoKeyRange,
        category: "keys",
        sampleName: "vibraphone",
        gainCorrection: -4.0
    ),
    InstrumentSpec(
        url: URL(fileURLWithPath: "\(cwd)/instruments/different_phase_clav.exs"),
        keyRange: pianoKeyRange,
        category: "piano",
        sampleName: "different_phase_clav",
        gainCorrection: -6.0
    ),
    InstrumentSpec(
        url: URL(fileURLWithPath: "\(cwd)/instruments/perfect_mix_piano.exs"),
        keyRange: pianoKeyRange,
        category: "piano",
        sampleName: "perfect_mix_piano"
    ),
    InstrumentSpec(
        url: URL(fileURLWithPath: "\(cwd)/instruments/learners_piano.exs"),
        keyRange: pianoKeyRange,
        category: "piano",
        sampleName: "learners_piano",
        gainCorrection: 2.0
    ),
    InstrumentSpec(
        url: URL(fileURLWithPath: "\(cwd)/instruments/pure_digital_keys.exs"),
        keyRange: pianoKeyRange,
        category: "keys",
        sampleName: "pure_digital"
    ),
    InstrumentSpec(
        url: URL(fileURLWithPath: "\(cwd)/instruments/80_keyboard.exs"),
        keyRange: pianoKeyRange,
        category: "keys",
        sampleName: "80_keyboard",
        gainCorrection: -4.0
    ),
    InstrumentSpec(
        url: URL(fileURLWithPath: "\(cwd)/instruments/yamaha_grand.exs"),
        keyRange: pianoKeyRange,
        category: "piano",
        sampleName: "yamaha_grand",
        gainCorrection: 6.0
    ),
    InstrumentSpec(
        url: URL(fileURLWithPath: "\(cwd)/instruments/yamaha_grand_cutoff_velocity.exs"),
        keyRange: pianoKeyRange,
        category: "piano",
        sampleName: "yamaha_grand_cutoff_velocity",
        gainCorrection: 6.0
    ),
    InstrumentSpec(
        url: URL(fileURLWithPath: "\(cwd)/instruments/yamaha_grand_filter_pitch.exs"),
        keyRange: pianoKeyRange,
        category: "piano",
        sampleName: "yamaha_grand_filter_pitch",
        gainCorrection: 6.0
    ),
    InstrumentSpec(
        url: URL(fileURLWithPath: "\(cwd)/instruments/yamaha_grand_tuned_up.exs"),
        keyRange: pianoKeyRange,
        category: "piano",
        sampleName: "yamaha_grand_tuned_up",
        gainCorrection: 6.0
    ),
    InstrumentSpec(
        url: URL(fileURLWithPath: "\(cwd)/instruments/yamaha_grand_tuned_down.exs"),
        keyRange: pianoKeyRange,
        category: "piano",
        sampleName: "yamaha_grand_tuned_down",
        gainCorrection: 6.0
    ),
    InstrumentSpec(
        url: URL(fileURLWithPath: "\(cwd)/instruments/yamaha_grand_like_steinway.exs"),
        keyRange: pianoKeyRange,
        category: "piano",
        sampleName: "yamaha_grand_like_steinway",
        gainCorrection: 6.0
    ),
    InstrumentSpec(
        url: URL(fileURLWithPath: "\(cwd)/instruments/yamaha_grand_key_pitch.exs"),
        keyRange: pianoKeyRange,
        category: "piano",
        sampleName: "yamaha_grand_key_pitch",
        gainCorrection: 6.0
    ),
    InstrumentSpec(
        url: URL(fileURLWithPath: "\(cwd)/instruments/grand_piano.exs"),
        keyRange: pianoKeyRange,
        category: "piano",
        sampleName: "grand_piano",
        gainCorrection: 4.0
    ),
    InstrumentSpec(
        url: URL(fileURLWithPath: "\(cwd)/instruments/bosendorfer_grand.exs"),
        keyRange: pianoKeyRange,
        category: "piano",
        sampleName: "bosendorfer_grand",
        gainCorrection: -8.0
    )
]

func resolveAvailableInstruments(_ specs: [InstrumentSpec], cwd: String) -> [InstrumentSpec] {
    let available = specs.filter { spec in
        if FileManager.default.fileExists(atPath: spec.url.path) {
            return true
        }
        fputs("Warning: Skipping missing instrument file '\(spec.url.path)'\n", stderr)
        return false
    }
    if available.isEmpty {
        fputs("Error: No instrument .exs files found under '\(cwd)/instruments'\n", stderr)
        exit(1)
    }
    return available
}

switch CommandLine.arguments[1] {
case "generate_random":
    guard CommandLine.arguments.count >= 5,
          let samplesPerInstrument = Int(CommandLine.arguments[4]),
          samplesPerInstrument > 0 else {
        fputs("Usage: ./sound_generator generate_random <output_dir> <partition_number> <samples_per_instrument>\n", stderr)
        exit(1)
    }
    let partitionNumber = CommandLine.arguments[3]
    let availableInstruments = resolveAvailableInstruments(instruments, cwd: cwd)
    try play_random(
        partitionNumber: partitionNumber,
        samplesPerInstrument: samplesPerInstrument,
        instruments: availableInstruments,
        datasetDirectory: outputDirectory)

case "from_midi":
    guard CommandLine.arguments.count >= 4 else {
        fputs("Usage: ./sound_generator from_midi <output_dir> <midi_file>\n", stderr)
        exit(1)
    }
    let midiFile = URL(fileURLWithPath: CommandLine.arguments[3])
    let availableInstruments = resolveAvailableInstruments(instruments, cwd: cwd)
    try generate_from_midi(midiFile: midiFile, instruments: availableInstruments, outputDirectory: outputDirectory)

default:
    fputs("Unknown option '\(CommandLine.arguments[1])'\n", stderr)
    exit(1)
}
