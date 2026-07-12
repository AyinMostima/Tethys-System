# 敏感性分析框架

## 目录

1. [概述](#概述)
2. [敏感性分析方法](#敏感性分析方法)
3. [噪声鲁棒性测试](#噪声鲁棒性测试)
4. [H-T 共线性审计](#h-t-共线性审计)
5. [配置与用法](#配置与用法)

---

## 概述

Tethys 敏感性分析框架提供系统化的参数敏感性评估，支持：

- **网格搜索 (Grid Search)**: 参数空间的完整扫描
- **贝叶斯优化 (Bayesian Optimization)**: 基于 Optuna 的智能搜索
- **全局敏感性分析 (Global Sensitivity Analysis)**: Sobol/Morris 方法
- **噪声鲁棒性测试**: 不同 SNR 水平下的指标稳定性评估
- **T 阈值扫描**: 事件密度阈值的系统评估

### 模块结构

```
tethys_system/analysis/
+-- sensitivity_runner.py     # 主编排器
+-- global_sensitivity.py     # Sobol/Morris 方法
+-- bayesian_sensitivity.py   # Optuna 贝叶斯优化
+-- collinearity_audit.py     # H-T 正交性验证
+-- sensitivity_viz.py        # 可视化工具
+-- sensitivity_report.py     # 报告生成
```

---

## 敏感性分析方法

### 1. 网格搜索敏感性

完整扫描所有参数组合。

**适用场景**: 参数数量有限 (< 4)，需要完整覆盖

```python
from tethys_system.analysis.sensitivity_runner import run_sensitivity

results = run_sensitivity(
    audio_files=file_list,
    analyzer_name="acoustic",
    method="grid",
    param_grid={
        "spectrogram.nperseg": [512, 1024, 2048, 4096],
        "spectrogram.noverlap_ratio": [0.25, 0.5, 0.75]
    }
)
```

**输出**:

- 每组参数组合的指标值
- 参数变化的相对影响
- 可选: 置信区间 (bootstrap)

### 2. 贝叶斯敏感性

基于 Optuna 框架的智能参数搜索。

**适用场景**: 高维参数空间，有限计算资源

```python
results = run_sensitivity(
    audio_files=file_list,
    analyzer_name="harmonic_topology",
    method="bayesian",
    n_calls=50,
    objective="stability"  # or "maximize_ndsi", "minimize_variance"
)
```

**特点**:

- 基于高斯过程的采集函数
- 自动平衡探索与利用
- 支持自定义优化目标

### 3. 全局敏感性分析 (Sobol/Morris)

量化参数对输出的整体贡献。

```python
from tethys_system.analysis.global_sensitivity import run_sobol_analysis

sobol_indices = run_sobol_analysis(
    base_config=config,
    param_bounds={
        "n_fft": (1024, 8192),
        "hop_length": (256, 2048)
    },
    target_index="NDSI",
    n_samples=1024
)
```

**输出指标**:

- **S1 (一阶)**: 单个参数的独立贡献
- **ST (全阶)**: 包含交互作用的参数贡献
- **S2 (二阶)**: 参数间两两交互效应

---

## 噪声鲁棒性测试

评估声学指标在不同噪声条件下的稳定性。

### 测试流程

1. 加载原始音频
2. 添加不同类型/水平的噪声
3. 计算指标并比较

### 支持的噪声类型

| 类型    | 频谱特征   | 典型来源     |
| ------- | ---------- | ------------ |
| `white` | 平坦频谱   | 电子噪声     |
| `pink`  | 1/f 衰减   | 自然环境     |
| `brown` | 1/f^2 衰减 | 风，低频干扰 |

### 配置示例

```json
{
  "analysis": {
    "sensitivity": {
      "noise_robustness": {
        "enabled": true,
        "snr_levels_db": [40, 30, 20, 10, 5],
        "noise_types": ["white", "pink", "brown"],
        "n_trials": 3,
        "seed": 42
      }
    }
  }
}
```

### 稳定性指标

```
Stability(index) = 1 - (std across SNR / mean across SNR)
```

高稳定性 (> 0.9) 表示指标对噪声不敏感。

---

## H-T 共线性审计

验证 H 和 T 指标的统计独立性。

### 审计方法

1. **原始相关分析**: Pearson/Spearman 相关
2. **偏相关分析**: 控制混杂变量 (如 duration)
3. **方差膨胀因子 (VIF)**: 多重共线性诊断

### 用法

```python
from tethys_system.analysis.collinearity_audit import run_collinearity_audit

audit_results = run_collinearity_audit(
    df=analysis_results,
    h_col="F12_5_raw",
    t_col="T_event_density",
    control_cols=["duration_s"]
)

print(f"Raw correlation: {audit_results['raw_correlation']:.3f}")
print(f"Partial correlation: {audit_results['partial_correlation']:.3f}")
```

### 配置参考

```json
{
  "analysis": {
    "collinearity": {
      "enabled": true,
      "h_col": "F12_5_raw",
      "t_col": "T_event_density",
      "control_cols": ["duration_s"],
      "extended_controls": {
        "enabled": false,
        "cols": ["LEQf", "spectral_centroid"]
      },
      "n_cv_folds": 5
    }
  }
}
```

---

## 配置与用法

### 完整配置模板

```json
{
  "analysis": {
    "sensitivity": {
      "enabled": true,
      "method": "grid",
      "compute_ci": true,
      "output_dir": "output/sensitivity_results",

      "indices": {
        "include_all": false,
        "include": ["NDSI", "ACI", "ADI", "BI"],
        "use_categories": []
      },

      "parameter_grid": {
        "acoustic": {
          "spectrogram.nperseg": [512, 1024, 2048, 4096],
          "spectrogram.window": ["hann", "hamming", "blackman"]
        },
        "harmonic_topology": {
          "stft.n_fft": [2048, 4096, 8192]
        },
        "eventfulness": {
          "peaks.height_method": ["mean", "median", "mad"]
        }
      },

      "subset": {
        "n_files": 50,
        "seed": 42,
        "strategy": "random"
      },

      "bayesian": {
        "n_calls": 50,
        "n_initial_points": 10,
        "objective": "stability",
        "acq_func": "gp_hedge"
      },

      "t_threshold_scan": {
        "enabled": false,
        "height_methods": ["mean", "median", "p75", "mad"],
        "min_distances_sec": [0.05, 0.1, 0.2]
      }
    }
  }
}
```

### 编程用法

```python
# examples/parameter_sensitivity_analysis.py

from tethys_system.analysis.sensitivity_runner import run_sensitivity
from tethys_system.utils.config import set_config_path, get_config

set_config_path("examples/config.json")
config = get_config()

# Run sensitivity analysis
results = run_sensitivity(
    config=config,
    audio_dir="examples/data",
    output_dir="output/sensitivity"
)
```

### 使用预设配置

```powershell
# Use preset for sensitivity analysis
python examples\parameter_sensitivity_analysis.py --config defaultconfig\sensitivity_analysis.json
```

---

## 输出格式

### 敏感性结果 DataFrame

| 列           | 说明           |
| ------------ | -------------- |
| `variant_id` | 参数变体标识符 |
| `param_*`    | 参数值         |
| `index_*`    | 计算的指标值   |
| `ci_lower_*` | 置信区间下界   |
| `ci_upper_*` | 置信区间上界   |

### 可视化输出

- `sensitivity_heatmap.png`: 参数-指标热力图
- `stability_barplot.png`: 指标稳定性柱状图
- `noise_robustness.png`: 噪声鲁棒性曲线
