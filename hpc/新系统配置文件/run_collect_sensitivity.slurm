#!/bin/bash
#SBATCH --job-name=col_sens
#SBATCH --partition=huge      
#SBATCH -N 1
#SBATCH --ntasks-per-node=4
#SBATCH --output=col_sens_%j.out
#SBATCH --error=col_sens_%j.err

# 资源申请说明：敏感性分析合并(JSONL解析+Pandas)主要是IO密集型操作，
# 申请4个核心足以满足Python原生库和底层C的优化，避免占用过多导致排队。

module load miniconda3
source activate /lustre/home/acct-yinshan/yinshan/.conda/envs/voiceprocgpu/envs/dataanalysis

# 直接执行同目录下的敏感性收集脚本
python collect_sensitivity_results.py
