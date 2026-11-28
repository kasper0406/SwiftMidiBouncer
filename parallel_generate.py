import argparse
import json
import os
import subprocess
import sys
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Optional


class ThreadSafeDict:
    def __init__(self):
        self.lock = threading.Lock()
        self.dict = {}

    def set(self, key, value):
        with self.lock:
            self.dict[key] = value

    def get(self, key):
        with self.lock:
            return self.dict.get(key)

    def get_all(self):
        with self.lock:
            return self.dict.copy()


def parse_progress_line(line: str) -> Optional[float]:
    stripped = line.strip()
    if not stripped.endswith("% complete"):
        return None
    number_str = stripped.removesuffix("% complete").strip()
    try:
        return float(number_str)
    except ValueError:
        return None


def print_progress_bar(percentage, prefix="", suffix="", decimals=1, length=50, fill="█", printEnd="\r"):
    clamped = max(0.0, min(1.0, percentage))
    percent = ("{0:." + str(decimals) + "f}").format(100 * clamped)
    filled_length = int(length * clamped)
    bar = fill * filled_length + "-" * (length - filled_length)
    sys.stdout.write(f"\r{prefix} |{bar}| {percent}% {suffix}")
    sys.stdout.flush()
    if clamped >= 1.0:
        print()


def save_completed_partitions(progress_file: Path, completed_partitions):
    tmp_path = progress_file.with_suffix(progress_file.suffix + ".tmp")
    with open(tmp_path, "w") as file:
        json.dump(completed_partitions, file)
    os.replace(tmp_path, progress_file)


def load_completed_partitions(progress_file: Path):
    try:
        with open(progress_file, "r") as file:
            return json.load(file)
    except FileNotFoundError:
        return []


def run_generation(
    executable: str,
    dataset: str,
    workers: int,
    partitions: int,
    samples_per_partition: int,
    progress_file: Path,
    max_retries: int = 5,
):
    os.makedirs(dataset, exist_ok=True)
    progress = ThreadSafeDict()
    stop_event = threading.Event()

    print(f"Generating a total of {partitions * samples_per_partition} samples...")

    def generate_partition(partition):
        attempts = 0
        while not stop_event.is_set():
            attempts += 1
            program = [executable, "generate_random", dataset, str(partition), str(samples_per_partition)]
            process = subprocess.Popen(program, stdout=subprocess.PIPE, text=True)

            assert process.stdout is not None
            while True:
                output = process.stdout.readline()
                if output == "" and process.poll() is not None:
                    break
                pct = parse_progress_line(output)
                if pct is not None:
                    progress.set(partition, pct)

            if process.wait() == 0:
                progress.set(partition, 100.0)
                return partition

            progress.set(partition, 0.0)
            if attempts >= max_retries:
                raise RuntimeError(f"Partition {partition} failed after {attempts} attempts")
            print(f"Partition {partition} failed (attempt {attempts}/{max_retries}). Trying again...")
            time.sleep(min(2.0, 0.5 * attempts))

        return None

    def print_progress():
        print_progress_bar(0.0, prefix="Progress:", suffix="Complete", length=50)
        while not stop_event.is_set():
            current_progress = progress.get_all()
            completed_partitions = [key for key, value in current_progress.items() if value >= 100.0]
            save_completed_partitions(progress_file, completed_partitions)

            progress_values = list(current_progress.values())
            overall_percentage = 0.0
            if progress_values:
                overall_percentage = (sum(progress_values) / len(progress_values)) / 100.0
            print_progress_bar(overall_percentage, prefix="Progress:", suffix="Complete", length=50)

            if progress_values and all(value >= 100.0 for value in progress_values):
                break

            stop_event.wait(0.5)

    with ThreadPoolExecutor(max_workers=(workers + 1)) as executor:
        status_future = None
        try:
            all_partitions = range(partitions)
            completed_partitions = load_completed_partitions(progress_file)
            completed_set = set(completed_partitions)
            for partition in all_partitions:
                progress.set(partition, 100.0 if partition in completed_set else 0.0)

            status_future = executor.submit(print_progress)

            missing_partitions = [partition for partition in all_partitions if partition not in completed_set]
            list(executor.map(generate_partition, missing_partitions))

            stop_event.set()
            status_future.result()
            if progress_file.exists():
                progress_file.unlink()
        except KeyboardInterrupt:
            stop_event.set()
            print("Shutting down executor...")
            executor.shutdown(wait=True, cancel_futures=True)
            print("Executor has been shut down!")
        finally:
            stop_event.set()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Generate random MIDI/audio dataset partitions in parallel")
    parser.add_argument("dataset", help="Output dataset directory")
    parser.add_argument(
        "--executable",
        default=os.environ.get("SOUND_GENERATOR_BIN", "./sound_generator"),
        help="Path to the Sound Generator executable (or set SOUND_GENERATOR_BIN)",
    )
    parser.add_argument("--workers", type=int, default=10, help="Number of parallel worker processes")
    parser.add_argument("--partitions", type=int, default=500, help="Number of dataset partitions")
    parser.add_argument("--samples-per-partition", type=int, default=100, help="Samples per instrument per partition")
    parser.add_argument("--progress-file", default="generate.state", help="Path to progress checkpoint JSON file")
    parser.add_argument("--max-retries", type=int, default=5, help="Maximum retries per failing partition")
    args = parser.parse_args()

    run_generation(
        executable=args.executable,
        dataset=args.dataset,
        workers=args.workers,
        partitions=args.partitions,
        samples_per_partition=args.samples_per_partition,
        progress_file=Path(args.progress_file),
        max_retries=args.max_retries,
    )
