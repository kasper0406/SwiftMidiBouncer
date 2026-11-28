import argparse
import csv
from collections import defaultdict, deque
from pathlib import Path

import mido

DEFAULT_TEMPO = 500000  # 120 BPM (microseconds per beat) per SMF specification


def adjust_note_to_range(note: int) -> int:
    # Ensure the note is in the 88-key piano range [21, 108]
    adjusted_note = note
    while adjusted_note < 21:
        adjusted_note += 12
    while adjusted_note > 108:
        adjusted_note -= 12
    return adjusted_note


def _merge_tracks_with_index(midi_file: mido.MidiFile):
    """Merge MIDI tracks into a single tick-ordered stream preserving track indices.

    For SMF type 0 and type 1 files, all tracks run concurrently from tick 0.
    For SMF type 2 files, tracks are independent and concatenated sequentially.
    """
    events = []
    tick_offset = 0

    for track_idx, track in enumerate(midi_file.tracks):
        abs_tick = tick_offset
        for msg_idx, msg in enumerate(track):
            abs_tick += msg.time
            # Process meta messages before channel messages at the same tick,
            # preserving original intra-track message order via msg_idx.
            meta_priority = 0 if msg.is_meta else 1
            events.append((abs_tick, meta_priority, track_idx, msg_idx, msg))
        if midi_file.type == 2:
            tick_offset = abs_tick

    events.sort(key=lambda item: (item[0], item[1], item[2], item[3]))
    return events


def extract_notes(input_midi: Path):
    midi_file = mido.MidiFile(input_midi)
    ticks_per_beat = midi_file.ticks_per_beat

    tempo = DEFAULT_TEMPO
    current_tick = 0
    current_time = 0.0
    notes = []
    active_notes = defaultdict(deque)

    for abs_tick, _meta_priority, track_idx, _msg_idx, msg in _merge_tracks_with_index(midi_file):
        delta_ticks = abs_tick - current_tick
        if delta_ticks > 0:
            current_time += mido.tick2second(delta_ticks, ticks_per_beat, tempo)
            current_tick = abs_tick

        if msg.is_meta:
            if msg.type == "set_tempo" and msg.tempo > 0:
                tempo = msg.tempo
            continue

        if msg.type == "note_on" and msg.velocity > 0:
            note_key = (track_idx, msg.channel, msg.note)
            active_notes[note_key].append({
                "velocity": msg.velocity,
                "start_time": current_time,
            })
        elif msg.type == "note_off" or (msg.type == "note_on" and msg.velocity == 0):
            note_key = (track_idx, msg.channel, msg.note)
            if not active_notes[note_key]:
                continue
            attack = active_notes[note_key].popleft()
            start_time = attack["start_time"]
            duration = current_time - start_time
            adjusted_note = adjust_note_to_range(msg.note)
            velocity = float(attack["velocity"]) / 127.0
            notes.append([start_time, duration, adjusted_note, velocity])

    notes.sort(key=lambda x: (x[0], x[2], x[1]))
    return notes


def convert_midi_file(input_midi: Path, output_file: Path):
    notes = extract_notes(input_midi)

    if len(notes) > 0:
        print(f"Writing file {output_file}")
        with open(output_file, "w", newline="") as file:
            writer = csv.writer(file)
            for event in notes:
                writer.writerow(event)

    return notes


if __name__ == "__main__":
    parser = argparse.ArgumentParser(
        description="Extracts midi events from a midi file and convert them into a csv description"
    )
    parser.add_argument("dir", help="The input directory containing midi files")
    args = parser.parse_args()

    input_dir = Path(args.dir)

    midi_files = sorted(list(input_dir.glob("*.mid")) + list(input_dir.glob("*.midi")))
    for file in midi_files:
        print(f"Extracting events from {file}")
        output_name = f"{file.stem}.csv"
        convert_midi_file(file, input_dir / output_name)
