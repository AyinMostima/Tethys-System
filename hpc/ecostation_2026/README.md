# Sharded Ecological Station HPC Pipeline (`hpc/ecostation_2026`)

Sharded SLURM batch computation and stratified sensitivity analysis for large multi-site passive acoustic monitoring (PAM) deployments (designed for ~170,000 one-minute mono WAV recordings across multiple recorders and field batches).

## Workload Sizing and Parallelism

Running nine analyzers takes roughly 13 s per file on a single core (~620 CPU-hours across 170,000 files). In-process thread pools underperform on this workload (8 files: 95.8 s with 1 worker vs. 124.7 s with 8 workers; `madmom` drops to 0.42x under 8 threads). Parallelism therefore operates at the SLURM job-array level: each task runs `num_workers = 1` over one 400-file shard (~87 min) with an independent checkpoint, isolating any failure to a single shard.

Wall-clock duration scales with array concurrency (`--throttle`):

| `--throttle` | Concurrent CPUs (4 per task) | Estimated Wall Clock |
| --- | --- | --- |
| 100 (default) | 400 | ~6.2 h |
| 200 | 800 | ~3.1 h |
| 427 (full array) | 1,708 | ~1.5 h plus queue wait |

Cluster submission quotas (`MaxSubmit` and `MaxArraySize`) cap total array task count. With 400 files per shard (~427 shards plus 1 table-assembly job = 428 tasks), the array stays under a 500-task `MaxSubmit` limit. `submit_jobs.py` queries `sacctmgr` before submitting and recommends a larger `--shard-size` if the planned array exceeds the cluster quota.

```text
Production:  plan   -> run (shard array)    -> tables (per-site master tables)
Sensitivity: sample -> run (variant array)  -> merge (consolidated comparison table)
```

Submit either pipeline with one command (re-running the same command resubmits only unfinished shards):

```bash
python submit_jobs.py
python submit_jobs.py --stage sensitivity
```

## Directory Contents

| File | Role |
| --- | --- |
| `ecostation_config.json` | Production analyzer configuration |
| `ecostation_sensitivity.json` | One-at-a-time (OAT) parameter grid and stratified sampling budget |
| `run_calculation.py` | Shard planner, runner, and status reporter (`plan`, `run`, `status`) |
| `postprocess_build_master_table.py` | Per-site master CSV/PKL builder, monthly slices, and index tables |
| `run_sensitivity.py` | Stratified sampler and sharded sensitivity runner |
| `submit_jobs.py` | SLURM dependency orchestrator for both pipelines |
| `diagnose_failed.py` | Failure inspector for shard error records |
| `verify_run.py` | Post-run integrity checker |
| `site_metadata.json` | Device-to-site, district, and urban-gradient metadata map |
| `run_tethys_plan.slurm` | Phase 0: verify package installation, run pytest, and build shard symlinks |
| `run_tethys_ecostation.slurm` | Production shard array job |
| `run_tethys_postprocess.slurm` | Table assembly job |
| `run_tethys_sensitivity.slurm` | Sensitivity variant array job |
| `run_tethys_sensitivity_merge.slurm` | Sensitivity merge job |
| `run_tethys_diagnose.slurm` | Diagnostic job for failed files |

## Input Directory Layout and Read-Only Guarantee

Field recordings organized by deployment batch (`<batch>/data/origin/*.WAV` or `*.wav`) can span multiple batches per recorder:

```text
data/
  BATCH_A/data/origin/SH_GQ_01_20260506_101000.WAV
  BATCH_B/data/origin/SH_GQ_01_20260608_144000.WAV
  BATCH_C/data/origin/HW02_20260517_232504.wav
```

`run_calculation.py plan` scans recursively, groups files by the device identifier in `<DEVICE_ID>_YYYYMMDD_HHMMSS` filenames, and creates flat symlink directories under `output/shards/<SHARD_ID>/` with lowercase `.wav` link names pointing to the original recordings. Source files remain untouched and can live on a read-only mount. Link creation tries symlinks first, falling back to hard links or copies (`--link-mode`).

Set `TETHYS_ECO_OUTPUT` to redirect all outputs (~23 GB for 170,000 recordings) to scratch storage, and set `TETHYS_CONDA_ENV` to point SLURM scripts at your `tethys-env` prefix:

```bash
export TETHYS_CONDA_ENV=/path/to/conda/envs/tethys-env
export TETHYS_ECO_OUTPUT=/path/to/scratch/ecostation_output
```

## Production Pipeline

### Checkpoint and Manifest Contract

`Orchestrator` keys checkpoints by relative file path within an input directory, so shard membership remains fixed once execution begins:

1. **Deterministic sharding**: sorted files per device split into fixed-size chunks.
2. **Idempotent planning**: `plan` becomes a no-op once `output/shards/manifest.json` exists.
3. **Append-only replanning**: `plan --replan` appends newly uploaded recordings as new shards at the end of the manifest while leaving existing shard indices untouched.
4. **Isolated checkpoints**: each shard writes its own checkpoint pair under `output/checkpoints/<SHARD_ID>/`, allowing single-shard retries without affecting completed shards.

### Running on SLURM

1. Update `--mail-user` and `SCRIPT_DIR` in the `.slurm` scripts (or export `TETHYS_CONDA_ENV` and `TETHYS_ECO_OUTPUT`).
2. Run Phase 0 on a compute node to validate the patched `tethys_system`, run the unit test suite, and create shard symlinks off the login node:

```bash
sbatch run_tethys_plan.slurm
tail -40 logs/tethys_plan_*.out
```

3. Submit production shards and monitor progress:

```bash
python submit_jobs.py --skip-plan --dry-run
python submit_jobs.py --skip-plan
python run_calculation.py status
```

After the first shard finishes, inspect `seff <jobid>_0`. If CPU utilization falls well below 100%, lower `--cpus-per-task` from 4 to 2 to double concurrency under the same core budget.

### Common CLI Operations

```bash
python run_calculation.py plan --shard-size 400       # Plan shards only
python run_calculation.py run --shard-index 7         # Run one shard locally
python run_calculation.py run --shards HW01_003       # Run named shard
python run_calculation.py run --all                   # Serial smoke run
python run_calculation.py status --pending            # Emit --array spec
python submit_jobs.py --replan                        # Append new audio files
python submit_jobs.py --tables-only                   # Rebuild tables only
```

### Output Schema

```text
output/
  shards/manifest.json
  shards/<SHARD_ID>/
  checkpoints/<SHARD_ID>/
  ecostation_2026/<SHARD_ID>/runs/<run_id>/master_analysis_results.pkl
  tables/
    by_site/<SITE>_master.csv      # Scalar metrics per device
    by_site/<SITE>_master.pkl      # Full precision including array/dict columns
    by_month/<YYYY-MM>.csv         # Generated with --by-month
    all_sites_master.csv           # Generated with --combine
    index_by_site.csv              # Row counts, date spans, BirdNET detections
    index_by_shard.csv             # Per-shard row/column counts and run_id
```

The first 17 columns record site identity, park/district/gradient metadata, timestamp components, meteorological season (`3-5` spring, `6-8` summer, `9-11` autumn, `12-2` winter), duration, `shard_id`, and `run_id`, followed by the union of all analyzer metric columns (aligned across shards, with missing columns filled as `NaN`). Array-valued columns (`med_chord`, `Onsets`, `dissonance_over_time`, `forces_raw_*`) are preserved in `by_site/<SITE>_master.pkl`.

## Sensitivity Analysis Pipeline

The OAT parameter grid in `ecostation_sensitivity.json` generates 34 variants (1 baseline plus 33 single-parameter perturbations). `run_sensitivity.py` draws a fixed-seed stratified sample across `(device x 6-hour daypart)` (default `n_per_site = 20`, capped by `max_total = 200`), backfilling deficits within each device when a daypart lacks recordings and scaling proportionally when capped.

Key execution properties:

- **Stable sample lock**: the sample is saved to `output/sensitivity/sensitivity_sample.json` and reused across restarts. Resampling with active checkpoints requires explicit `--resample --reset`.
- **Single-analyzer pruning**: each perturbation runs only the perturbed analyzer (baseline runs all 9), cutting per-variant runtime from ~10.7 s/file down to ~1.8–2.3 s/file. Pass `--full-analyzers` to disable pruning.
- **Process-level sharding**: SLURM array tasks distribute variants round-robin (`i % num_shards`), each writing `sensitivity_checkpoint_s<NN>.json` and `sensitivity_results_s<NN>.jsonl`, followed by a merge job producing `sensitivity_results.pkl` and `sensitivity_results.xlsx` (`Results`, `META`, and `Sample` sheets).

```bash
python run_sensitivity.py --plan-only
python submit_jobs.py --stage sensitivity --dry-run
python submit_jobs.py --stage sensitivity
```

## Core System Fixes Validated with This Pipeline

Audit and end-to-end verification on this deployment resolved the following issues across `tethys_system/` (covered by `tests/ecostation/test_ecostation_pipeline.py` and the main test suite):

- **Metric correctness**: fixed `T_event_density` saturation on digital silence (`temporal_event.py`), restored absolute roughness scale and peak-resolution checks in `dissonance.py`, averaged spectra over time before computing spectral flatness in `harmonic_topology_analyzer.py` so white noise triggers `NOISE_DOMINATED`, applied the square-root magnitude frontend expected by YAMNet (`yamnet.py`), fixed `pcen.py` `max_size` frequency-axis default, and added octave wrap-around in `just` and `pythagorean` pitch-class mapping (`tuning_systems.py`).
- **Timestamp parsing**: switched `orchestrator.py` from index-based `_` splitting to a tail-anchored regex so device IDs containing underscores (for example `SH_GQ_01_20260506_070000`) parse accurately.
- **Checkpoint and aggregation integrity**: unified batch commit into a single atomic `commit_batch` write (`checkpoint.py`), preserved valid batch files during recovery, aligned XLSX merges by column name, enforced non-empty inputs, and added final row-count reconciliation (`master rows == unique files == checkpoint processed count`).
- **Configuration and multiprocessing**: promoted `ConfigNode` to module scope with picklable `ConfigManager.__reduce__` (`utils/config.py`), closed singleton mutation leaks, centralized analyzer registration, rejected unknown keys in `acoustic.py`, and aligned `chord.py` fallback defaults with published parameters.
- **Failure propagation and sensitivity rigor**: stopped `musical`, `birdnet`, and `tonnetz` from returning empty placeholder tables on runtime errors; eliminated null sensitivity variants, disambiguated colliding `variant_id` names, enforced strict parameter path lookup, and marked dirty Git trees in `traceability.py`.
