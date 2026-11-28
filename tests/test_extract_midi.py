import csv
import math
from pathlib import Path

import mido
import pytest

import extract_midi


def _save_midi(tmp_path: Path, name: str, midi: mido.MidiFile) -> Path:
    path = tmp_path / name
    midi.save(path)
    return path


def _read_csv(path: Path):
    with open(path, newline="") as f:
        return [
            (float(r[0]), float(r[1]), int(r[2]), float(r[3]))
            for r in csv.reader(f)
        ]


def test_vel0_note_off_closes_notes(tmp_path):
    midi = mido.MidiFile(ticks_per_beat=480)
    track = mido.MidiTrack([
        mido.MetaMessage("set_tempo", tempo=500000, time=0),  # 120 BPM
        mido.Message("note_on", note=60, velocity=100, time=0),
        mido.Message("note_on", note=60, velocity=0, time=480),  # 0.5s
        mido.Message("note_on", note=60, velocity=64, time=480),  # 1.0s (re-attack same pitch)
        mido.Message("note_on", note=60, velocity=0, time=240),  # 1.25s
    ])
    midi.tracks.append(track)

    midi_path = _save_midi(tmp_path, "vel0.mid", midi)
    csv_path = tmp_path / "vel0.csv"
    extract_midi.convert_midi_file(midi_path, csv_path)

    rows = _read_csv(csv_path)
    assert len(rows) == 2
    assert rows[0][0] == pytest.approx(0.0)
    assert rows[0][1] == pytest.approx(0.5)
    assert rows[0][2] == 60
    assert rows[0][3] == pytest.approx(100 / 127.0)

    assert rows[1][0] == pytest.approx(1.0)
    assert rows[1][1] == pytest.approx(0.25)
    assert rows[1][2] == 60
    assert rows[1][3] == pytest.approx(64 / 127.0)


def test_default_tempo_when_no_set_tempo_meta(tmp_path):
    midi = mido.MidiFile(ticks_per_beat=480)
    track = mido.MidiTrack([
        mido.Message("note_on", note=64, velocity=127, time=480),   # beat 1 -> 0.5s at default 120 BPM
        mido.Message("note_off", note=64, velocity=0, time=960),    # beat 3 -> 1.5s
    ])
    midi.tracks.append(track)

    midi_path = _save_midi(tmp_path, "no_tempo.mid", midi)
    csv_path = tmp_path / "no_tempo.csv"
    extract_midi.convert_midi_file(midi_path, csv_path)

    rows = _read_csv(csv_path)
    assert len(rows) == 1
    assert rows[0] == (pytest.approx(0.5), pytest.approx(1.0), 64, pytest.approx(1.0))


def test_meta_message_delta_times_preserved(tmp_path):
    midi = mido.MidiFile(ticks_per_beat=480)
    track = mido.MidiTrack([
        mido.MetaMessage("set_tempo", tempo=500000, time=0),  # 120 BPM
        mido.Message("note_on", note=60, velocity=90, time=0),
        mido.Message("note_off", note=60, velocity=0, time=480),  # 0.5s
        mido.MetaMessage("marker", text="bridge", time=1920),  # +4 beats = +2.0s rest
        mido.MetaMessage("time_signature", numerator=3, denominator=4, time=480),  # +1 beat = +0.5s
        mido.Message("note_on", note=64, velocity=80, time=0),  # 3.0s
        mido.Message("note_off", note=64, velocity=0, time=480),  # 3.5s
    ])
    midi.tracks.append(track)

    midi_path = _save_midi(tmp_path, "meta_delta.mid", midi)
    csv_path = tmp_path / "meta_delta.csv"
    extract_midi.convert_midi_file(midi_path, csv_path)

    rows = _read_csv(csv_path)
    assert len(rows) == 2
    assert rows[0][0] == pytest.approx(0.0)
    assert rows[0][1] == pytest.approx(0.5)
    assert rows[1][0] == pytest.approx(3.0)
    assert rows[1][1] == pytest.approx(0.5)


def test_type1_multitrack_merged_with_piecewise_tempo_map(tmp_path):
    # Track 0: tempo 120 BPM at beat 0, 60 BPM at beat 2 (1.0s), 240 BPM at beat 4 (3.0s)
    # Track 1 (RH): C4 [beat 0..1] -> [0.0, 0.5], D4 [beat 1..3] spanning tempo change -> [0.5, 1.5]
    # Track 2 (LH): C3 [beat 0..2] -> [0.0, 1.0], E3 [beat 4..6] -> [3.0, 0.5]
    midi = mido.MidiFile(type=1, ticks_per_beat=480)
    t0 = mido.MidiTrack([
        mido.MetaMessage("set_tempo", tempo=500000, time=0),    # 120 BPM
        mido.MetaMessage("set_tempo", tempo=1000000, time=960), # 60 BPM at beat 2 (t=1.0s)
        mido.MetaMessage("set_tempo", tempo=250000, time=960),  # 240 BPM at beat 4 (t=3.0s)
    ])
    t1 = mido.MidiTrack([
        mido.Message("note_on", note=60, velocity=100, time=0),
        mido.Message("note_on", note=60, velocity=0, time=480),   # beat 1 (0.5s)
        mido.Message("note_on", note=62, velocity=100, time=0),   # beat 1 (0.5s)
        mido.Message("note_on", note=62, velocity=0, time=960),   # beat 3 (2.0s -> dur 1.5s)
    ])
    t2 = mido.MidiTrack([
        mido.Message("note_on", note=48, velocity=90, time=0),
        mido.Message("note_off", note=48, velocity=0, time=960),  # beat 2 (1.0s)
        mido.Message("note_on", note=52, velocity=90, time=960),  # beat 4 (3.0s)
        mido.Message("note_off", note=52, velocity=0, time=960),  # beat 6 (3.5s -> dur 0.5s)
    ])
    midi.tracks.extend([t0, t1, t2])

    midi_path = _save_midi(tmp_path, "type1.mid", midi)
    csv_path = tmp_path / "type1.csv"
    extract_midi.convert_midi_file(midi_path, csv_path)

    rows = _read_csv(csv_path)
    assert len(rows) == 4
    # Sorted by (start_time, note, duration)
    assert rows[0][:3] == (pytest.approx(0.0), pytest.approx(1.0), 48)
    assert rows[1][:3] == (pytest.approx(0.0), pytest.approx(0.5), 60)
    assert rows[2][:3] == (pytest.approx(0.5), pytest.approx(1.5), 62)
    assert rows[3][:3] == (pytest.approx(3.0), pytest.approx(0.5), 52)


def test_cross_track_same_pitch_and_octave_fold_no_collision(tmp_path):
    midi = mido.MidiFile(type=1, ticks_per_beat=480)
    t0 = mido.MidiTrack([mido.MetaMessage("set_tempo", tempo=500000, time=0)])
    # Track 1 plays C4 (60) [0.0..1.0] and out-of-range A-1 (9 -> folds to 21) [0.0..0.5]
    t1 = mido.MidiTrack([
        mido.Message("note_on", note=60, velocity=100, time=0),
        mido.Message("note_on", note=9, velocity=100, time=0),
        mido.Message("note_on", note=21, velocity=80, time=0),  # simultaneous A0 (21)
        mido.Message("note_off", note=9, velocity=0, time=480),   # 0.5s
        mido.Message("note_off", note=21, velocity=0, time=480),  # 1.0s
        mido.Message("note_off", note=60, velocity=0, time=0),    # 1.0s
    ])
    # Track 2 ALSO plays C4 (60) [0.25..0.75] on channel 0 concurrently
    t2 = mido.MidiTrack([
        mido.Message("note_on", note=60, velocity=70, time=240),  # 0.25s
        mido.Message("note_off", note=60, velocity=0, time=480),  # 0.75s
    ])
    midi.tracks.extend([t0, t1, t2])

    midi_path = _save_midi(tmp_path, "overlap.mid", midi)
    notes = extract_midi.extract_notes(midi_path)

    assert len(notes) == 4
    # A-1 folded to 21 (dur 0.5) and A0 at 21 (dur 1.0) both preserved
    a0_notes = [(round(n[0], 3), round(n[1], 3)) for n in notes if n[2] == 21]
    assert a0_notes == [(0.0, 0.5), (0.0, 1.0)]
    # Both C4 notes from Track 1 and Track 2 preserved with exact durations
    c4_notes = [(round(n[0], 3), round(n[1], 3)) for n in notes if n[2] == 60]
    assert c4_notes == [(0.0, 1.0), (0.25, 0.5)]


def test_tempo_increase_mid_note_never_negative_duration(tmp_path):
    # Previously, tick2second(cumulative_ticks, tpb, new_tempo) made end_time < start_time
    midi = mido.MidiFile(ticks_per_beat=480)
    track = mido.MidiTrack([
        mido.MetaMessage("set_tempo", tempo=1000000, time=0),    # 60 BPM (1s/beat)
        mido.Message("note_on", note=60, velocity=100, time=480 * 4),  # beat 4 -> 4.0s
        mido.MetaMessage("set_tempo", tempo=250000, time=480),   # 240 BPM at beat 5 -> 5.0s
        mido.Message("note_off", note=60, velocity=0, time=480), # beat 6 -> 5.25s (dur 1.25s)
    ])
    midi.tracks.append(track)

    notes = extract_midi.extract_notes(_save_midi(tmp_path, "tempo_jump.mid", midi))
    assert len(notes) == 1
    assert notes[0][0] == pytest.approx(4.0)
    assert notes[0][1] == pytest.approx(1.25)

