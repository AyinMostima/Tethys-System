#!/bin/bash
#SBATCH --job-name=col_calc
#SBATCH --partition=huge      
#SBATCH -N 1
#SBATCH --ntasks-per-node=4
#SBATCH --output=col_calc_%j.out
#SBATCH --error=col_calc_%j.err

# 资源申请说明：计算结果合并(Pandas)主要是IO密集型和内存单线程操作，
# 申请4个核心足以满足底层C扩展的多线程优化，不会造成HPC资源浪费。

module load miniconda3
source activate /lustre/home/acct-yinshan/yinshan/.conda/envs/voiceprocgpu/envs/dataanalysis

# 直接执行同目录下的数据收集脚本
python collect_calculation_results.py
