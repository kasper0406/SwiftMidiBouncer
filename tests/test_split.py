import csv
from pathlib import Path
from unittest.mock import patch

import pytest

import parallel_generate
import split


def _write_csv(path: Path, rows):
    with open(path, "w", newline="") as f:
        writer = csv.writer(f)
        writer.writerows(rows)


def _read_csv(path: Path):
    with open(path, "r", newline="") as f:
        return list(csv.reader(f))


def test_split_events_silent_windows_stay_synchronized(tmp_path):
    in_csv = tmp_path / "events.csv"
    _write_csv(in_csv, [
        ["%tempo=120.0"],
        [],  # blank line should not crash
        ["1.00", "0.50", "60", "0.80"],   # window 0 [0, 5)
        # window 1 [5, 10) is silent
        # window 2 [10, 15) is silent
        ["16.00", "0.50", "62", "0.80"],  # window 3 [15, 20)
        ["19.50", "1.00", "64", "0.80"],  # window 3 -> spills 0.50 into window 4
        ["21.00", "5.00", "65", "0.80"],  # first note of window 4 -> spills 1.00 into window 5
    ])

    split.split_events(str(in_csv), str(tmp_path / "clip_%03d.csv"), skip=0.0, window_duration=5.0)

    files = sorted(tmp_path.glob("clip_*.csv"))
    assert [f.name for f in files] == [f"clip_{i:03d}.csv" for i in range(6)]
    assert _read_csv(files[0]) == [["1.00", "0.50", "60", "0.80"]]
    assert _read_csv(files[1]) == []
    assert _read_csv(files[2]) == []
    assert _read_csv(files[3]) == [["1.00", "0.50", "62", "0.80"], ["4.50", "0.50", "64", "0.80"]]
    assert _read_csv(files[4]) == [["0.00", "0.50", "64", "0.80"], ["1.00", "4.00", "65", "0.80"]]
    assert _read_csv(files[5]) == [["0.00", "1.00", "65", "0.80"]]


def test_split_events_leading_silent_windows_and_preskip_sustain(tmp_path):
    in_csv = tmp_path / "preskip.csv"
    _write_csv(in_csv, [
        ["0.50", "0.50", "55", "0.70"],   # ends at 1.0 < skip (2.0): dropped
        ["1.00", "8.00", "60", "0.80"],   # sustains past skip=2.0 until 9.0 -> [2, 7) and [7, 9)
        ["13.00", "0.50", "67", "0.90"],  # window 2 [12, 17)
    ])

    split.split_events(str(in_csv), str(tmp_path / "clip_%03d.csv"), skip=2.0, window_duration=5.0)

    files = sorted(tmp_path.glob("clip_*.csv"))
    assert [f.name for f in files] == ["clip_000.csv", "clip_001.csv", "clip_002.csv"]
    assert _read_csv(files[0]) == [["0.00", "5.00", "60", "0.80"]]
    assert _read_csv(files[1]) == [["0.00", "2.00", "60", "0.80"]]
    assert _read_csv(files[2]) == [["1.00", "0.50", "67", "0.90"]]


def test_split_events_long_note_spanning_three_windows(tmp_path):
    in_csv = tmp_path / "long.csv"
    _write_csv(in_csv, [
        ["4.00", "12.00", "60", "0.80"],  # spans [4,5), [5,10), [10,15), [15,16)
    ])

    split.split_events(str(in_csv), str(tmp_path / "clip_%03d.csv"), skip=0.0, window_duration=5.0)

    files = sorted(tmp_path.glob("clip_*.csv"))
    assert [f.name for f in files] == [f"clip_{i:03d}.csv" for i in range(4)]
    assert _read_csv(files[0]) == [["4.00", "1.00", "60", "0.80"]]
    assert _read_csv(files[1]) == [["0.00", "5.00", "60", "0.80"]]
    assert _read_csv(files[2]) == [["0.00", "5.00", "60", "0.80"]]
    assert _read_csv(files[3]) == [["0.00", "1.00", "60", "0.80"]]


def test_load_sample_names_handles_brackets_and_extensions(tmp_path):
    dataset = tmp_path / "set[1]"
    sub = dataset / "nested"
    sub.mkdir(parents=True)
    (sub / "song.aif").write_bytes(b"")
    (sub / "song.csv").write_text("0.0,1.0,60,0.8\n")

    assert split.load_sample_names(dataset, "aif") == ["nested/song"]
    assert split.load_sample_names(dataset, ".aif") == ["nested/song"]


def test_split_preserves_non_aac_extension_and_cleans_leftover(tmp_path):
    in_dir = tmp_path / "in"
    out_dir = tmp_path / "out"
    in_dir.mkdir()
    out_dir.mkdir()

    (in_dir / "piece.aif").write_bytes(b"fake-aif")
    _write_csv(in_dir / "piece.csv", [["1.00", "0.50", "60", "0.80"]])

    captured = []

    def fake_split_audio(inp, out, skip, duration):
        captured.append((Path(inp), Path(out)))
        # Simulate ffmpeg emitting clip 000 + 1 trailing decay clip 001
        for i in range(2):
            Path(str(out) % i).write_bytes(b"chunk")

    with patch.object(split, "split_audio", side_effect=fake_split_audio):
        split.split(in_dir, out_dir, "piece", skip=0.0, duration=5.0, audio_input_extension="aif")

    assert captured[0][1].name == "piece_%03d.aif"
    assert (out_dir / "piece_000.aif").exists()
    assert (out_dir / "piece_000.csv").exists()
    assert not (out_dir / "piece_001.aif").exists()


def test_parallel_generate_progress_parsing_ignores_warnings():
    assert parallel_generate.parse_progress_line("42.125% complete\n") == pytest.approx(42.125)
    assert parallel_generate.parse_progress_line("100.000% complete") == pytest.approx(100.0)
    assert parallel_generate.parse_progress_line("Warning: Encountered unknown event\n") is None
    assert parallel_generate.parse_progress_line("   ") is None


def test_split_events_no_negative_zero_and_validates_window(tmp_path):
    in_csv = tmp_path / "fp.csv"
    _write_csv(in_csv, [
        ["0.30", "0.10", "60", "0.80"],
    ])
    split.split_events(str(in_csv), str(tmp_path / "clip_%03d.csv"), skip=0.1, window_duration=0.2)
    rows = _read_csv(tmp_path / "clip_001.csv")
    assert rows == [["0.00", "0.10", "60", "0.80"]]

    with pytest.raises(ValueError):
        split.split_events(str(in_csv), str(tmp_path / "bad_%03d.csv"), skip=0.0, window_duration=0.0)


def test_split_audio_propagates_ffmpeg_failure(tmp_path):
    import subprocess

    with patch.object(subprocess, "run", side_effect=subprocess.CalledProcessError(1, ["ffmpeg"])):
        with pytest.raises(subprocess.CalledProcessError):
            split.split_audio(tmp_path / "in.aif", tmp_path / "out_%03d.aif", skip=0.0, duration=4.95)

