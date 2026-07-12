"""
preprocess_global_dataset.py
==============================
Preprocessing script for the global bird species dataset.

The Tethys Orchestrator expects:
  1. Flat directory of *.wav files
  2. Filenames in the format: PREFIX_YYYYMMDD_HHMMSS.wav

This script converts MP3/WAV -> standardized WAV, flattens the
species-subdirectory structure, and encodes the species name into
the filename so it can be recovered later.

Supports both .mp3 and .wav source files (XC dataset has both).

Usage (on HPC):
  python preprocess_global_dataset.py \
      --input  /path/to/globaldataset/data/global_dataset \
      --output /path/to/globaldataset/data/preprocessed_wav

The output directory will contain files like:
  Aegithalos_glaucogularis__Silver-throated_Bushtit___XC128225_00010101_000000.wav

Naming convention:
  {species_safe}___{original_stem}_{dummy_date}_{dummy_time}.wav

  - species_safe: species folder name with spaces -> underscores
  - ___: triple underscore separator (unique, easy to split later)
  - original_stem: original filename stem (e.g., XC128225)
  - dummy_date/time: placeholder 00010101_000000 for Orchestrator compatibility
"""

import argparse
import os
import sys
import json
import time
from pathlib import Path
from concurrent.futures import ProcessPoolExecutor, as_completed


def convert_single_file(args_tuple):
    """Convert a single audio file (MP3 or WAV) to standardized WAV.

    Worker function for multiprocessing.

    Parameters
    ----------
    args_tuple : tuple
        (audio_path_str, output_dir_str, species_folder_name)

    Returns
    -------
    tuple
        (success: bool, audio_path: str, wav_path: str or error_msg: str)
    """
    audio_path_str, output_dir_str, species_folder_name = args_tuple
    audio_path = Path(audio_path_str)
    output_dir = Path(output_dir_str)

    try:
        import librosa
        import soundfile as sf

        # Build safe filename:
        # Replace spaces with underscores in species name
        species_safe = species_folder_name.replace(" ", "_")
        original_stem = audio_path.stem

        # Dummy date/time for Orchestrator compatibility
        # Format: PREFIX_YYYYMMDD_HHMMSS.wav
        # We use: {species}___{original}_{date}_{time}.wav
        dummy_date = "00010101"
        dummy_time = "000000"

        wav_name = f"{species_safe}___{original_stem}_{dummy_date}_{dummy_time}.wav"
        wav_path = output_dir / wav_name

        # Skip if already converted
        if wav_path.exists():
            return (True, audio_path_str, str(wav_path))

        # Load audio with librosa (supports MP3 and WAV natively)
        # Use sr=22050 to match Tethys default sample rate
        y, sr = librosa.load(audio_path_str, sr=22050, mono=True)

        # Save as standardized WAV
        sf.write(str(wav_path), y, sr, subtype='PCM_16')

        return (True, audio_path_str, str(wav_path))

    except Exception as e:
        return (False, audio_path_str, str(e))


def collect_audio_files(input_dir):
    """Collect all audio files (MP3 and WAV) from species subdirectories.

    Parameters
    ----------
    input_dir : Path
        Root directory containing species subdirectories.

    Returns
    -------
    list of tuple
        Each tuple is (audio_path: Path, species_folder_name: str)
    """
    audio_files = []
    input_dir = Path(input_dir)

    for species_dir in sorted(input_dir.iterdir()):
        if not species_dir.is_dir():
            continue
        species_name = species_dir.name
        # Collect both MP3 and WAV source files
        for ext in ["*.mp3", "*.wav"]:
            for audio_file in sorted(species_dir.glob(ext)):
                audio_files.append((audio_file, species_name))

    return audio_files


def main():
    parser = argparse.ArgumentParser(
        description="Preprocess global bird dataset: MP3 -> WAV, flatten dirs"
    )
    parser.add_argument(
        "--input", "-i",
        required=True,
        help="Input directory containing species subdirectories with MP3 files"
    )
    parser.add_argument(
        "--output", "-o",
        required=True,
        help="Output directory for preprocessed WAV files (flat structure)"
    )
    parser.add_argument(
        "--workers", "-w",
        type=int,
        default=8,
        help="Number of parallel workers (default: 8)"
    )
    parser.add_argument(
        "--progress-file", "-p",
        default=None,
        help="Path to save progress JSON (for resumption tracking)"
    )

    args = parser.parse_args()
    input_dir = Path(args.input).resolve()
    output_dir = Path(args.output).resolve()

    if not input_dir.exists():
        print(f"[ERROR] Input directory does not exist: {input_dir}")
        sys.exit(1)

    output_dir.mkdir(parents=True, exist_ok=True)

    # Collect all audio files (MP3 + WAV)
    print(f"Scanning input directory: {input_dir}")
    audio_files = collect_audio_files(input_dir)
    n_mp3 = sum(1 for f, _ in audio_files if f.suffix.lower() == '.mp3')
    n_wav = sum(1 for f, _ in audio_files if f.suffix.lower() == '.wav')
    n_species = len(set(s for _, s in audio_files))
    print(f"Found {len(audio_files)} audio files ({n_mp3} MP3, {n_wav} WAV) across {n_species} species")

    if not audio_files:
        print("[ERROR] No audio files found in species subdirectories")
        sys.exit(1)

    # Count already converted
    existing_wavs = set(f.name for f in output_dir.glob("*.wav"))
    already_done = 0
    tasks = []
    for audio_path, species_name in audio_files:
        species_safe = species_name.replace(" ", "_")
        wav_name = f"{species_safe}___{audio_path.stem}_00010101_000000.wav"
        if wav_name in existing_wavs:
            already_done += 1
        tasks.append((str(audio_path), str(output_dir), species_name))

    print(f"Already converted: {already_done}/{len(audio_files)}")
    print(f"Remaining to convert: {len(audio_files) - already_done}")
    print(f"Using {args.workers} parallel workers")
    print("=" * 60)

    # Process with multiprocessing
    start_time = time.time()
    success_count = 0
    fail_count = 0
    failed_files = []

    with ProcessPoolExecutor(max_workers=args.workers) as executor:
        futures = {executor.submit(convert_single_file, task): task for task in tasks}

        for i, future in enumerate(as_completed(futures), 1):
            success, mp3_path, result_or_error = future.result()
            if success:
                success_count += 1
            else:
                fail_count += 1
                failed_files.append({"file": mp3_path, "error": result_or_error})
                print(f"  [FAIL] {mp3_path}: {result_or_error}")

            if i % 100 == 0 or i == len(tasks):
                elapsed = time.time() - start_time
                rate = i / elapsed if elapsed > 0 else 0
                print(f"  Progress: {i}/{len(tasks)} ({rate:.1f} files/sec) "
                      f"| OK: {success_count} | FAIL: {fail_count}")

    # Final summary
    elapsed = time.time() - start_time
    print("=" * 60)
    print(f"Preprocessing complete!")
    print(f"  Total files:      {len(tasks)}")
    print(f"  Successful:       {success_count}")
    print(f"  Failed:           {fail_count}")
    print(f"  Elapsed time:     {elapsed:.1f} seconds")
    print(f"  Output directory: {output_dir}")

    # Save progress/failure info
    progress_file = args.progress_file or str(output_dir / "preprocess_progress.json")
    progress_data = {
        "total_files": len(tasks),
        "success_count": success_count,
        "fail_count": fail_count,
        "elapsed_seconds": elapsed,
        "input_dir": str(input_dir),
        "output_dir": str(output_dir),
        "failed_files": failed_files,
    }
    with open(progress_file, "w", encoding="utf-8") as f:
        json.dump(progress_data, f, indent=2, ensure_ascii=False)
    print(f"  Progress saved to: {progress_file}")

    # Also create a species mapping file for post-processing
    species_map = {}
    for audio_path, species_name in audio_files:
        species_safe = species_name.replace(" ", "_")
        wav_name = f"{species_safe}___{audio_path.stem}_00010101_000000.wav"
        species_map[wav_name] = {
            "species_folder": species_name,
            "original_file": audio_path.name,
        }
    map_file = output_dir / "species_file_mapping.json"
    with open(map_file, "w", encoding="utf-8") as f:
        json.dump(species_map, f, indent=2, ensure_ascii=False)
    print(f"  Species mapping saved to: {map_file}")


if __name__ == "__main__":
    main()
