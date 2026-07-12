"""
Check completion status and auto-submit Tethys HPC jobs.

Completion detection is based on the ACTUAL checkpoint files produced
by run_calculation.py and run_sensitivity.py:

  Production (run_calculation.py):
    - Audio files:  <site>/data/*.wav
    - Checkpoint:   <site>/output/tethys_checkpoint.json
    - Schema:       {"processed_files": ["file1.wav", ...], ...}
    - Done when:    len(processed_files) >= total audio files

  Sensitivity (run_sensitivity.py):
    - Checkpoint:   <site>/output/sensitivity/sensitivity_checkpoint.json
    - Schema:       {"completed": {"variant_id::filename": {...}}, "metadata": {"total_evals": N}}
    - Done when:    len(completed) >= total_evals

Usage:
    Modify BASE_DIR / TARGET_FOLDER / DO_SUBMIT below, then run in IDE.
    Or on HPC: python submit_jobs.py
"""
import os
import json
import subprocess
import glob

# ===== Settings =====
BASE_DIR = "/lustre/home/acct-yinshan/yinshan"
TARGET_FOLDER = "voice2025"

# Run mode: "both" | "prod" | "sens"
#   "both" = check and submit production + sensitivity
#   "prod" = only production (run_calculation)
#   "sens" = only sensitivity (run_sensitivity)
RUN_MODE = "both"

# Slurm scripts
PROD_SLURM = "run_tethys_calculation.slurm"
SENS_SLURM = "run_tethys_sensitivity.slurm"

# True = actually submit, False = check-only dry run
DO_SUBMIT = True
# ====================

target_path = os.path.join(BASE_DIR, TARGET_FOLDER)

if not os.path.isdir(target_path):
    print(f"[ERROR] Path not found: {target_path}")
    exit()

subfolders = sorted([f.name for f in os.scandir(target_path) if f.is_dir()])
print(f"Root: {target_path}")
print(f"Found {len(subfolders)} site directories")
run_label = {"both": "Production + Sensitivity", "prod": "Production ONLY", "sens": "Sensitivity ONLY"}
print(f"Mode: {'SUBMIT' if DO_SUBMIT else 'DRY-RUN (check only)'}")
print(f"Scope: {run_label.get(RUN_MODE, RUN_MODE)}")
print("=" * 70)

stats = {
    "prod_done": 0, "prod_submit": 0,
    "sens_done": 0, "sens_submit": 0,
    "skip": 0,
}


# =====================================================================
# Production completion: matches run_calculation.py output structure
#   Audio:      <site>/data/*.wav
#   Checkpoint: <site>/output/tethys_checkpoint.json
#   Schema:     {"processed_files": [...], "batch_state": {...}}
# =====================================================================
def check_production(site_path):
    """
    Returns (total_files, processed_files, is_done).
    Robust: handles missing checkpoint, corrupt JSON, missing audio dir.
    """
    # 1. Count total audio files (same logic as run_calculation.py lines 93-96)
    #    CONFIG uses INPUT_DIR = __file__/data, extension = .wav
    #    Also check config.json / harmonic_niche_config.json for audio_dir override
    audio_dir = os.path.join(site_path, "data")
    file_ext = ".wav"

    # Try reading config for audio_dir override
    for cfg_name in ("harmonic_niche_config.json", "config.json"):
        cfg_path = os.path.join(site_path, cfg_name)
        if os.path.isfile(cfg_path):
            try:
                with open(cfg_path, "r", encoding="utf-8") as f:
                    cfg = json.load(f)
                rel_dir = cfg.get("input", {}).get("audio_dir", "data")
                file_ext = cfg.get("input", {}).get("file_extension", ".wav")
                audio_dir = os.path.join(site_path, rel_dir)
            except (json.JSONDecodeError, OSError):
                pass
            break

    if not os.path.isdir(audio_dir):
        return 0, 0, False

    # Count audio files (non-recursive, same as run_calculation.py glob pattern)
    pattern = os.path.join(audio_dir, f"*{file_ext}")
    total = len(glob.glob(pattern))
    if total == 0:
        return 0, 0, False

    # 2. Read checkpoint (matches run_calculation.py line 52:
    #    CHECKPOINT_FILE = OUTPUT_DIR / "tethys_checkpoint.json")
    checkpoint_path = os.path.join(site_path, "output", "tethys_checkpoint.json")
    processed = 0

    if os.path.isfile(checkpoint_path):
        try:
            with open(checkpoint_path, "r", encoding="utf-8") as f:
                data = json.load(f)
            processed = len(data.get("processed_files", []))
        except (json.JSONDecodeError, OSError):
            processed = 0

    return total, processed, (processed >= total)


# =====================================================================
# Sensitivity completion: matches run_sensitivity.py output structure
#   Checkpoint: <site>/output/sensitivity/sensitivity_checkpoint.json
#   Schema:     {"completed": {"vid::fname": {...}}, "metadata": {"total_evals": N}}
# =====================================================================
def check_sensitivity(site_path):
    """
    Returns (total_evals, completed_evals, is_done).
    Robust: handles missing checkpoint, corrupt JSON, missing config.
    """
    # Check if sensitivity config exists
    sens_cfg = os.path.join(site_path, "harmonic_niche_sensitivity.json")
    if not os.path.isfile(sens_cfg):
        return -1, 0, False  # -1 = no config

    # Checkpoint location (matches run_sensitivity.py line 179)
    checkpoint_path = os.path.join(
        site_path, "output", "sensitivity", "sensitivity_checkpoint.json"
    )

    if not os.path.isfile(checkpoint_path):
        return 0, 0, False

    try:
        with open(checkpoint_path, "r", encoding="utf-8") as f:
            data = json.load(f)
    except (json.JSONDecodeError, OSError):
        return 0, 0, False

    # Extract completed count and total from checkpoint
    completed_dict = data.get("completed", {})
    completed = len(completed_dict)

    metadata = data.get("metadata", {})
    total_evals = metadata.get("total_evals", 0)

    # Robustness: if total_evals is 0 in metadata but we have completed items,
    # consider it incomplete (metadata wasn't properly written)
    if total_evals <= 0:
        return total_evals, completed, False

    return total_evals, completed, (completed >= total_evals)


def submit_slurm(site_path, slurm_name):
    """Fix DOS line endings and submit via sbatch."""
    script = os.path.join(site_path, slurm_name)
    if not os.path.isfile(script):
        return False, f"{slurm_name} not found"
    try:
        subprocess.run(["sed", "-i", "s/\\r$//", script], check=True)
        subprocess.run(["chmod", "+x", script], check=True)
        result = subprocess.run(
            ["sbatch", script], cwd=site_path,
            check=True, capture_output=True, text=True,
        )
        job_id = result.stdout.strip().split()[-1] if result.stdout else "?"
        return True, job_id
    except (subprocess.CalledProcessError, FileNotFoundError) as e:
        return False, str(e)


# =====================================================================
# Main loop
# =====================================================================
for folder in subfolders:
    site_path = os.path.join(target_path, folder)
    print(f"\n  [{folder}]")

    # --- Production ---
    if RUN_MODE in ("both", "prod"):
        total, processed, prod_done = check_production(site_path)

        if total == 0:
            print(f"    Production:  (no audio files)")
            stats["skip"] += 1
        elif prod_done:
            print(f"    Production:  {processed}/{total} files  [DONE]")
            stats["prod_done"] += 1
        else:
            print(f"    Production:  {processed}/{total} files  [INCOMPLETE]", end="")
            if DO_SUBMIT:
                ok, info = submit_slurm(site_path, PROD_SLURM)
                if ok:
                    print(f" -> submitted (job {info})")
                else:
                    print(f" -> FAILED ({info})")
                stats["prod_submit"] += 1
            else:
                print(f" -> would submit {PROD_SLURM}")
                stats["prod_submit"] += 1

    # --- Sensitivity ---
    if RUN_MODE in ("both", "sens"):
        s_total, s_done, sens_done = check_sensitivity(site_path)

        if s_total == -1:
            print(f"    Sensitivity: (no config)")
        elif sens_done:
            print(f"    Sensitivity: {s_done}/{s_total} evals  [DONE]")
            stats["sens_done"] += 1
        elif s_total == 0 and s_done == 0:
            print(f"    Sensitivity: not started  [PENDING]", end="")
            if DO_SUBMIT:
                ok, info = submit_slurm(site_path, SENS_SLURM)
                if ok:
                    print(f" -> submitted (job {info})")
                else:
                    print(f" -> FAILED ({info})")
                stats["sens_submit"] += 1
            else:
                print(f" -> would submit {SENS_SLURM}")
                stats["sens_submit"] += 1
        else:
            print(f"    Sensitivity: {s_done}/{s_total} evals  [INCOMPLETE]", end="")
            if DO_SUBMIT:
                ok, info = submit_slurm(site_path, SENS_SLURM)
                if ok:
                    print(f" -> submitted (job {info})")
                else:
                    print(f" -> FAILED ({info})")
                stats["sens_submit"] += 1
            else:
                print(f" -> would submit {SENS_SLURM}")
                stats["sens_submit"] += 1

print("\n" + "=" * 70)
print(f"  Production:  {stats['prod_done']} done, {stats['prod_submit']} submitted")
print(f"  Sensitivity: {stats['sens_done']} done, {stats['sens_submit']} submitted")
print(f"  Skipped:     {stats['skip']} (no audio files)")
print("=" * 70)
