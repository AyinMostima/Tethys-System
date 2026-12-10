# Tethys HPC Deployment Guide

Reusable SLURM scripts and configuration suites for batch soundscape computation and sensitivity analysis on shared Linux clusters.

## Deployment Suites

| Directory | Purpose |
| --- | --- |
| `hpc/` | Base single-node production and sensitivity SLURM templates (`setup_hpc_env.sh`, `run_tethys_calculation.slurm`, `run_tethys_sensitivity.slurm`) |
| `hpc/ecostation_2026/` | Sharded SLURM array pipeline for large multi-site deployments (~170k files), stratified sensitivity runner, and per-site table builder ([guide](ecostation_2026/README.md)) |
| `hpc/global_dataset/` | Preprocessing (`MP3 -> WAV`), production analysis, and species metadata join for global datasets |
| `hpc/harmonic_niche/` | Harmonic niche production and sensitivity configurations, completion checks, and result collectors |

## Quick Start

```bash
# 1. Connect to cluster and install environment once
ssh YOUR_USER@login.hpc.example.edu
cd ~/tethys-dynamics
bash hpc/setup_hpc_env.sh

# 2. Export your Conda environment path (defaults to "tethys-env")
export TETHYS_CONDA_ENV=/path/to/conda/envs/tethys-env

# 3. Submit jobs
sbatch hpc/run_tethys_calculation.slurm
sbatch hpc/run_tethys_sensitivity.slurm

# 4. Monitor queue status
squeue -u $USER
```

## Before Submitting

1. Replace `YOUR_EMAIL@example.com` in the `.slurm` headers with your notification address.
2. Export `TETHYS_CONDA_ENV` (and `TETHYS_ECO_OUTPUT` for `hpc/ecostation_2026/`) or edit the default path inside each `.slurm` script.
3. Verify that input audio data is linked or placed at the path declared in your selected JSON configuration.

## Resource Allocation Summary

| Workflow | Queue | Nodes | CPUs / Task | Workers | Parallelism |
| --- | --- | --- | --- | --- | --- |
| Base production | `cpu` | 1 (exclusive) | 40 | 32 | ThreadPool |
| Base sensitivity | `cpu` | 1 (exclusive) | 40 | 36 | `joblib`/`loky` multiprocessing |
| Sharded array (`ecostation_2026`) | `cpu` | Shared | 4 | 1 | SLURM job array (`--throttle`) |

## Checkpoint and Resume

All production and sharded scripts resume from saved checkpoints after timeouts or preemption. Resubmit the same script (or rerun `python submit_jobs.py` in `hpc/ecostation_2026/`) to skip completed batches and process remaining files.
