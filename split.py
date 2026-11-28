import subprocess
import argparse
import csv
import random
import glob
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor, as_completed
from typing import Set

def get_silence_cutoff(input: Path):
    return None

    # Disable after we generate one midi file at a time
    command = [ "ffmpeg", "-i", str(input), "-af", "silencedetect=noise=-30dB:d=1.0", "-f", "null", "-" ]
    result = subprocess.run(command, capture_output=True, text=True)
    lines = result.stderr.split('\n')
    
    last_silence_start = None
    for line in lines:
        if 'silence_start:' in line:
            # Extract the value after 'silence_start:'
            last_silence_start = float(line.split('silence_start:')[1].strip())

    return last_silence_start

def split_audio(input: Path, output: str, skip: float, duration: float):
    command = [ "ffmpeg" ]
    silence_cutoff = get_silence_cutoff(input.as_posix())
    if silence_cutoff is not None:
        command += [ "-t", str(silence_cutoff - skip) ]

    aac_decode_delay = 0
    # if str(input.as_posix()).endswith(".aac"):
    #     # TODO: Consider making this more resilient by using ffprobe
    #     aac_decode_delay = 0.0464399

    command += [ "-ss", str(skip + aac_decode_delay), "-i", input.as_posix(), "-f", "segment", "-segment_time", str(duration), "-c", "copy", output.as_posix() ]
    print(f"Running: {command}")
    subprocess.run(command)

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
    audio_names = set(
        map(lambda path: path[(len(dataset_dir.as_posix()) + 1):-(len(audio_file_extension) + 1)], glob.glob(f"{dataset_dir}/**/*.{audio_file_extension}", recursive=True))
    )
    label_names = set(
        map(lambda path: path[(len(dataset_dir.as_posix()) + 1):-4], glob.glob(f"{dataset_dir}/**/*.csv", recursive=True))
    )

    if audio_names != label_names:
        audio_no_csv = audio_names - label_names
        csv_no_audio = label_names - audio_names
        raise IncompleteSamples("Did not find the same set of labels and samples",  audio_no_csv, csv_no_audio)

    return list(sorted(audio_names))

def split(in_dir: Path, out_dir: Path, sample_name: str, skip: float, duration: float, audio_input_extension: str):
    # print(f"Splitting: skip = {skip}, duration = {duration}")
    output_name = sample_name.split('/')[-1]
    split_audio(in_dir / f"{sample_name}.{audio_input_extension}", out_dir / f"{output_name}_%03d.aac", skip, duration)
    split_events(in_dir / f"{sample_name}.csv", out_dir / f"{output_name}_%03d.csv", skip, duration)

    try:
        load_sample_names(out_dir, audio_input_extension)
    except IncompleteSamples as e:
        # Sometimes a last audio file is produced with decaying notes are being played.
        # We will simply remove this faile.
        if len(e.audio_no_csv) == 1 and len(e.csv_no_audio) == 0:
            # Cleanup
            (left_over_audio,) = e.audio_no_csv
            print(f"Cleaning up left over audio {left_over_audio}.aac")
            Path(out_dir / f"{left_over_audio}.aac").unlink()
        else:
            # Re-reaise e if we are not able to recover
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
