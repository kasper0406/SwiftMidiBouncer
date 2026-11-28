import subprocess
import argparse
import csv
import random
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor
from typing import Set, Union

def get_silence_cutoff(input: Path):
    # Disabled after switching to generating one midi file at a time
    return None

def split_audio(input: Union[Path, str], output: Union[Path, str], skip: float, duration: float):
    input_path = Path(input)
    output_path = Path(output)

    command = [ "ffmpeg" ]
    silence_cutoff = get_silence_cutoff(input_path)
    if silence_cutoff is not None:
        command += [ "-t", str(silence_cutoff - skip) ]

    aac_decode_delay = 0
    command += [ "-ss", str(skip + aac_decode_delay), "-i", input_path.as_posix(), "-f", "segment", "-segment_time", str(duration), "-c", "copy", output_path.as_posix() ]
    print(f"Running: {command}")
    subprocess.run(command, check=True)

def split_events(input: str, output: str, skip: float, window_duration: float):
    if window_duration <= 0:
        raise ValueError(f"window_duration must be positive, got {window_duration}")

    rows = []
    with open(input, mode='r', newline='') as infile:
        reader = csv.reader(infile)
        for row in reader:
            if not row or row[0].startswith('%'):
                continue
            rows.append(row)

    idx = 0
    collected = []
    prev_overflow = []
    overflow = []

    def flush_window():
        nonlocal idx, collected, prev_overflow, overflow
        window_rows = []
        next_overflow = []

        for rem_dur, base_row in prev_overflow:
            clipped_dur = min(rem_dur, window_duration)
            emitted = base_row.copy()
            emitted[0] = "0.00"
            emitted[1] = f"{clipped_dur:.2f}"
            window_rows.append(emitted)

            spilled = rem_dur - window_duration
            if spilled >= 0.005:
                next_overflow.append((spilled, base_row))

        window_rows.extend(collected)
        next_overflow.extend(overflow)

        output_filename = str(output) % idx
        with open(output_filename, mode='w', newline='') as outfile:
            writer = csv.writer(outfile)
            writer.writerows(window_rows)

        idx += 1
        collected = []
        prev_overflow = next_overflow
        overflow = []

    for row in sorted(rows, key=lambda x: float(x[0])):
        row_time = float(row[0])
        row_duration = float(row[1])
        if row_time < skip:
            spilled_past_skip = (row_time + row_duration) - skip
            if spilled_past_skip >= 0.005:
                prev_overflow.append((spilled_past_skip, row))
            continue

        start_time = idx * window_duration + skip
        split_time = (idx + 1) * window_duration + skip
        while row_time >= split_time:
            flush_window()
            start_time = idx * window_duration + skip
            split_time = (idx + 1) * window_duration + skip

        clipped_dur = min(row_duration, split_time - row_time)
        spilled = (row_time + row_duration) - split_time
        if spilled >= 0.005:
            overflow.append((spilled, row))

        modified_row = row.copy()
        modified_time = max(0.0, row_time - start_time)  # Update the time to match
        modified_row[0] = f"{modified_time:.2f}"
        modified_row[1] = f"{clipped_dur:.2f}"
        collected.append(modified_row)

    # Write the remaining window and any multi-window overflow tails
    flush_window()
    while prev_overflow:
        flush_window()

class IncompleteSamples(Exception):
    def __init__(self, message: str, audio_no_csv: Set, csv_no_audio: Set):
        super().__init__(message)
        self.audio_no_csv = audio_no_csv
        self.csv_no_audio = csv_no_audio

def load_sample_names(dataset_dir: Path, audio_file_extension: str):
    dataset_dir = Path(dataset_dir)
    ext = audio_file_extension.lstrip('.')
    audio_names = {
        path.relative_to(dataset_dir).with_suffix("").as_posix()
        for path in dataset_dir.rglob(f"*.{ext}")
    }
    label_names = {
        path.relative_to(dataset_dir).with_suffix("").as_posix()
        for path in dataset_dir.rglob("*.csv")
    }

    if audio_names != label_names:
        audio_no_csv = audio_names - label_names
        csv_no_audio = label_names - audio_names
        raise IncompleteSamples("Did not find the same set of labels and samples", audio_no_csv, csv_no_audio)

    return list(sorted(audio_names))

def split(in_dir: Path, out_dir: Path, sample_name: str, skip: float, duration: float, audio_input_extension: str):
    ext = audio_input_extension.lstrip('.')
    output_name = sample_name.split('/')[-1]
    split_audio(in_dir / f"{sample_name}.{ext}", out_dir / f"{output_name}_%03d.{ext}", skip, duration)
    split_events(in_dir / f"{sample_name}.csv", out_dir / f"{output_name}_%03d.csv", skip, duration)

    try:
        load_sample_names(out_dir, ext)
    except IncompleteSamples as e:
        # Sometimes a last audio file is produced with decaying notes still playing.
        # We simply remove this file.
        if len(e.audio_no_csv) == 1 and len(e.csv_no_audio) == 0:
            (left_over_audio,) = e.audio_no_csv
            print(f"Cleaning up left over audio {left_over_audio}.{ext}")
            Path(out_dir / f"{left_over_audio}.{ext}").unlink()
        else:
            # Re-raise e if we are not able to recover
            raise e

if __name__ == "__main__":
    parser = argparse.ArgumentParser(description='split to split an audio files and midi events into 5 second clips')
    parser.add_argument('input_directory', help='The directory with all the files')
    parser.add_argument('output_directory', help='The directory to write files to')
    parser.add_argument('audio_extension', help='The extensions of the audio files')
    args = parser.parse_args()

    def split_sample(sample_name):
        print(f"Converting {sample_name}")
        output_dir = Path(args.output_directory) / sample_name
        output_dir.mkdir(exist_ok=True, parents=True)

        skip = random.uniform(0, 2.5)
        split(Path(args.input_directory), output_dir, sample_name, skip=skip, duration=4.95, audio_input_extension=args.audio_extension)
        return sample_name

    sample_names = load_sample_names(Path(args.input_directory), args.audio_extension)
    with ThreadPoolExecutor(max_workers=8) as executor:
        converts = executor.map(split_sample, sample_names)
        for converted in converts:
            print(f"Processed {converted}")
