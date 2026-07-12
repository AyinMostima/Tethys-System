# Tethys HPC Deployment Guide

## Quick Start

```bash
# 1. Login and setup (once)
ssh YOUR_USER@login.hpc.sjtu.edu.cn
cd ~/tethys-dynamics
bash hpc/setup_hpc_env.sh

# 2. Submit jobs
sbatch hpc/run_tethys_production.slurm   # ~10,000 files, ~3-8h
sbatch hpc/run_tethys_sensitivity.slurm  # Grid sweep, ~45-90min

# 3. Monitor
squeue -u $USER
```

## Before Submitting

1. Edit `YOUR_EMAIL@sjtu.edu.cn` in both `.slurm` files
2. Verify `PROJECT_DIR` matches your cluster path
3. Confirm audio data is at `./data/origin/Data/` relative to project root

## Resource Allocation Summary

| Script      | Queue | Nodes         | CPUs | Workers | Parallelism                        | Est. Time |
| ----------- | ----- | ------------- | ---- | ------- | ---------------------------------- | --------- |
| Production  | cpu   | 1 (exclusive) | 40   | 32      | ThreadPool (GIL-free via C libs)   | 3-8h      |
| Sensitivity | cpu   | 1 (exclusive) | 40   | 36      | joblib/loky (real multiprocessing) | 45-90min  |

## Checkpoint & Resume

Both scripts support automatic resume. If a job times out or is preempted:

```bash
# Simply re-submit the same script
sbatch hpc/run_tethys_production.slurm
# It will skip already-processed files and continue from the last batch
```

## Output Structure

```
output/
  production/
    harmonic_niche_production/
      Data/
        runs/YYYYMMDD_HHMMSS/
          intermediate/          # Per-batch partial results
          master_analysis_results.xlsx
          tethys_checkpoint.json
  sensitivity/
    harmonic_niche_sensitivity/
      ...
      output/sensitivity_results/
        sensitivity_results.parquet
        sensitivity_summary.csv
        sensitivity_consolidated.xlsx
```
