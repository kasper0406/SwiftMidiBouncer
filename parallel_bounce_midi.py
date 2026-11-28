import argparse
import os
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor
from functools import partial
from pathlib import Path


def bounce(midi_file: Path, output_directory: Path, executable: str):
    path = output_directory / midi_file.stem
    path.mkdir(exist_ok=True, parents=True)

    command = [executable, "from_midi", str(path), str(midi_file)]
    proc = subprocess.run(command)

    success = proc.returncode == 0
    if not success:
        print(f"FAILED to convert {midi_file} (exit code {proc.returncode})", file=sys.stderr)

    return midi_file, success


if __name__ == "__main__":
    parser = argparse.ArgumentParser(
        description="bounce all midi files in a directory into different instrument and transpositions"
    )
    parser.add_argument("input_directory", help="The directory with all the midi files")
    parser.add_argument("output_directory", help="The directory to write the generated audio and csv files to")
    parser.add_argument(
        "--executable",
        default=os.environ.get("SOUND_GENERATOR_BIN", "./sound_generator"),
        help="Path to the Sound Generator executable (or set SOUND_GENERATOR_BIN)",
    )
    parser.add_argument("--workers", type=int, default=8, help="Number of parallel worker processes")
    args = parser.parse_args()

    input_dir = Path(args.input_directory)
    midi_files = sorted(list(input_dir.glob("*.mid")) + list(input_dir.glob("*.midi")))
    wrapped_bounce = partial(bounce, output_directory=Path(args.output_directory), executable=args.executable)

    failed = []
    with ThreadPoolExecutor(max_workers=args.workers) as executor:
        for converted, success in executor.map(wrapped_bounce, midi_files):
            if success:
                print(f"Processed {converted}")
            else:
                failed.append(converted)

    if failed:
        sys.exit(1)
