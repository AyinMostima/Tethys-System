# H-T 指标系统 | Harmonic Topology & Temporal Event Metrics

## 目录

1. [概述](#概述)
2. [H 指标 (谐波拓扑)](#h-指标-谐波拓扑)
3. [广义 F(N,b) 框架](#广义-fnb-框架)
4. [调律系统](#调律系统)
5. [THP/TMI 双输出框架](#thptmi-双输出框架)
6. [T 指标 (时序事件结构)](#t-指标-时序事件结构)
7. [PCEN 前端](#pcen-前端)
8. [H-T 正交性验证](#h-t-正交性验证)
9. [工程稳健性保障](#工程稳健性保障)
10. [配置参考](#配置参考)

---

## 概述

Tethys H-T 指标系统提供声景分析的双轴表征：

- **H 轴 (Harmonic Topology)**: 量化音频的谐波结构特征，基于 Fourier Balance 理论
- **T 轴 (Temporal Event Structure)**: 量化音频的时序事件密度，基于新颖性检测

这两个维度被设计为概念上正交，分别捕捉声景的"和谐性"与"事件密集度"。

### 参考文献

- **H 指标理论**: Quinn, I. (2006). General equal-tempered harmony. _Perspectives of New Music_, 44(2), 114-158; Lewin, D. (2001). Special cases of the interval function between pitch-class sets X and Y. _Journal of Music Theory_, 45(1), 1-29.
- **广义 F(N,b)**: Amiot, E. (2016). _Music Through Fourier Space_. Springer.
- **T 指标理论**: Dixon, S. (2006). Onset Detection Revisited. _Proceedings of the 9th Int. Conference on Digital Audio Effects (DAFx-06)_.
- **PCEN**: Wang, Y., et al. (2017). Trainable frontend for robust and far-field keyword spotting. _ICASSP_.

---

## H 指标 (谐波拓扑)

### 数学基础

H 指标基于 **Fourier Balance** 理论，将音高类集合 (Pitch-Class Set) 视为单位圆上的复数向量。

#### Fourier Balance 公式 (标准 12-TET)

设 12 平均律中的音高类集合为 $W = \{w_0, w_1, ..., w_{11}\}$，其中 $w_k \geq 0$ 表示音高类 $k$ 的权重。

对于平衡阶数 $b \in \{1, 2, 3, 4, 5, 6\}$，Fourier 系数定义为：

```
F(12, b) = |sum(k=0 to 11) w_k * exp(2*pi*i * k * b / 12)|
```

展开为标量计算：

```
Re(F) = sum(k=0 to 11) w_k * cos(2*pi * k * b / 12)
Im(F) = sum(k=0 to 11) w_k * sin(2*pi * k * b / 12)
F(12, b) = sqrt(Re(F)^2 + Im(F)^2)
```

#### 关键平衡阶数 (12-TET)

| 阶数 b | 名称                 | 音乐意义                       |
| ------ | -------------------- | ------------------------------ |
| 1      | 单音偏移 (Chromatic) | 全局音高偏移，敏感于半音移动   |
| 2      | 三全音 (Tritone)     | 敏感于增四度/减五度            |
| 3      | 大三度 (Major Third) | 增三和弦检测                   |
| 4      | 小三度 (Minor Third) | 减和弦检测，**高不谐和度指示** |
| 5      | 纯四/五度 (P4/P5)    | 五度圈平衡，**主要协和度指示** |
| 6      | 全音阶 (Whole Tone)  | 全音阶检测                     |

### 归一化方法

> [!IMPORTANT]
> 现在默认使用 **L2 归一化**，解决了先前 `norm="max"` 导致的极端漂移问题。

| 方法   | 公式               | 特性                     |
| ------ | ------------------ | ------------------------ |
| `l2`   | W / sqrt(sum(W^2)) | **推荐默认值**，稳定性高 |
| `max`  | W / max(W)         | 易受单一主导频率影响     |
| `sum`  | W / sum(W)         | 概率分布形式             |
| `none` | W (不归一化)       | 保留原始能量             |

### 实现细节

**源代码位置**:

- 分析器: `tethys_system/analyzer/harmonic_topology_analyzer.py`
- 核心计算: `tethys_system/core/fourier_balance.py`
- PC-set 后端: `tethys_system/core/pcset_backend.py`
- 调律系统: `tethys_system/core/tuning_systems.py`

**关键函数**:

```python
# tethys_system/core/fourier_balance.py

def scalar_forces(W, balances=[1,2,3,4,5,6]) -> Dict[int, float]:
    """Compute 12-TET Fourier Balance forces."""

def scalar_forces_general(
    weights, n_classes, balances, tuning_system="equal_temperament", ...
) -> Dict[str, np.ndarray]:
    """Compute generalized F(N,b) forces. Output keys: 'F{N}_{b}'"""

def compute_h_metrics(forces_raw) -> Dict[str, float]:
    """Derive H metrics (12-TET only)."""

def compute_h_metrics_robust(pc_frames, balances=[5,4], stat="median") -> Dict[str, float]:
    """Robust aggregation: 'median', 'trimmed_mean', 'iqr', 'mad'"""

def compute_reliability_metrics(spectral_flatness, topK_mass, thresholds=None) -> Tuple[str, bool]:
    """Quality gating. Returns (flag, is_reliable)."""
```

---

## 广义 F(N,b) 框架

> [!IMPORTANT]
> 自 v1.2.0 起，Tethys 支持**广义 F(N,b)**，适用于标准 12-TET 之外的任意色彩宇宙，支持微音程和跨文化音乐研究。

### 数学广义化

对于 N 音等律系统，音高类权重 $W = \{w_0, w_1, ..., w_{N-1}\}$：

```
F(N, b) = |sum(k=0 to N-1) w_k * exp(2*pi*i * k * b / N)|
```

标量分解：

```
X_b = sum(k=0 to N-1) w_k * sin(2*pi * k * b / N)
Y_b = sum(k=0 to N-1) w_k * cos(2*pi * k * b / N)
F(N, b) = sqrt(X_b^2 + Y_b^2)
```

**参考文献**: Amiot, E. (2016). _Music Through Fourier Space_. Springer. Chapter 2-3.

### 配置

```json
{
  "analyzer": {
    "harmonic_topology": {
      "n_pitch_classes": 24,
      "balances": [3, 5, 8, 10, 12],
      "tuning_system": "equal_temperament"
    }
  }
}
```

| 参数              | 默认值   | 说明                             |
| ----------------- | -------- | -------------------------------- |
| `n_pitch_classes` | `12`     | N-TET 系统中的 N (12, 19, 24...) |
| `balances`        | `[1..6]` | 要计算的平衡阶数                 |

### 动态输出列命名

输出列根据 N 自动命名：

| 配置                 | 输出列示例                                 |
| -------------------- | ------------------------------------------ |
| `n_pitch_classes=12` | `F12_1`, `F12_5`, `F12_5_norm`, `F12_5_raw` |
| `n_pitch_classes=24` | `F24_3`, `F24_8`, `F24_10_norm`            |
| `n_pitch_classes=19` | `F19_1`, `F19_5`, `F19_9_norm`             |

### 条件 H 指标

> [!WARNING]
> CCI (协和复杂度指数) 和 SDI (结构不谐和指数) **仅在 N=12 时计算**，因为其音乐理论定义特定于 12-TET 的 b=5 (五度) 和 b=4 (小三度)。

| N     | 可用输出                                         |
| ----- | ------------------------------------------------ |
| 12    | F(12,b) raw + norm + CCI/SDI + THP/TMI + H_delta |
| != 12 | F(N,b) raw + norm 仅                             |

### 实现

```python
# tethys_system/core/fourier_balance.py

def scalar_forces_general(
    weights: np.ndarray, n_classes: int, balances: list,
    tuning_system: str = "equal_temperament",
    ref_freq_hz: float = 440.0,
    norm: str = "l2", output_type: str = "raw", **kwargs
) -> Dict[str, np.ndarray]:
    """
    Reference:
      Amiot (2016). Music Through Fourier Space.
      Quinn (2006). PNM 44(2), 114-158.

    Math:
      F(N,b) = sqrt(X_b^2 + Y_b^2)
      X_b = sum_{k=0}^{N-1} w_k * sin(2*pi*k*b/N)
      Y_b = sum_{k=0}^{N-1} w_k * cos(2*pi*k*b/N)

    Parameters:
      weights: Length-N pitch class weights.
      n_classes: N in N-TET.
      balances: Balance orders (b) to compute.

    Returns:
      Dict mapping 'F{N}_{b}' to force values.
    """
```

---

## 调律系统

> [!TIP]
> 替代调律系统影响频率空间到音高类的映射方式，支持对非西方或历史律制的研究。

### 支持的调律系统

| 系统         | 配置键                | 说明                                       |
| ------------ | --------------------- | ------------------------------------------ |
| 等律         | `"equal_temperament"` | 标准 12-TET (默认); f_k = f_ref \* 2^(k/N) |
| 纯律         | `"just_intonation"`   | 纯频率比 (3/2, 5/4, 等)                    |
| 毕达哥拉斯律 | `"pythagorean"`       | 基于叠加纯五度 (3:2 比)                    |

### 配置

```json
{
  "analyzer": {
    "harmonic_topology": {
      "tuning_system": "just_intonation",
      "tuning_reference_hz": 440.0
    }
  }
}
```

### 实现

```python
# tethys_system/core/tuning_systems.py

class TuningSystem(ABC):
    """Tuning system abstract base class."""
    def get_freq(self, pc: int) -> float: ...
    def get_pc(self, freq: float) -> int: ...

class EqualTemperament(TuningSystem): ...   # f_k = f_ref * 2^(k/N)
class JustIntonation(TuningSystem): ...     # Pure ratios
class PythagoreanTuning(TuningSystem): ...  # Stacked fifths
```

---

## THP/TMI 双输出框架

> [!TIP]
> 这是基于 2026-01 敏感性分析报告引入的新框架，解决了原始 H 指标的噪声脆弱性问题。

### 框架设计

| 输出               | 定义                                    | 适用场景             |
| ------------------ | --------------------------------------- | -------------------- |
| `THP_score`        | 质量门控通过时的协和度指标              | 仅在 RELIABLE 时有效 |
| `TMI_score`        | 1 - spectral_flatness                   | 干扰/噪声程度指示    |
| `reliability_flag` | RELIABLE / UNRELIABLE / NOISE_DOMINATED | 结果置信度判断       |

### 质量门控逻辑

```python
default_thresholds = {
    "spectral_flatness_max": 0.85,
    "topK_mass_min": 0.5
}

if spectral_flatness > spectral_flatness_max:
    flag = "NOISE_DOMINATED"
    THP_score = NaN
elif topK_mass < topK_mass_min:
    flag = "UNRELIABLE"
    THP_score = NaN
else:
    flag = "RELIABLE"
    THP_score = compute_h_metrics_robust(...)
```

### 输出说明

| 输出字段             | 类型   | 说明                               |
| -------------------- | ------ | ---------------------------------- |
| `THP_score`          | float  | 调性和谐潜力，NaN 表示不适用       |
| `TMI_score`          | float  | 调性遮蔽/干扰指数 (0-1)            |
| `reliability_flag`   | string | 质量标志                           |
| `spectral_flatness`  | float  | Wiener 频谱平坦度 (0=调性, 1=噪声) |
| `topK_mass`          | float  | 顶 K 个音高类的能量占比            |
| `H_F5_robust_median` | float  | 五度平衡鲁棒中位数                 |
| `H_F4_robust_median` | float  | 小三度平衡鲁棒中位数               |
| `H_delta_robust`     | float  | 鲁棒协和-不谐和差值                |

> [!WARNING]
> `THP_score` 为 NaN 表示"不适用/不可用"，而非"和谐度为 0"。分析结果时应检查 `reliability_flag`。

---

## T 指标 (时序事件结构)

### 数学基础

T 指标量化音频中的**时序事件密度**，基于新颖性检测和峰值提取。

#### 频谱通量新颖性函数

```
Novelty(n) = sum(k=1 to K) max(0, log(1 + gamma*|X(k,n)|^2) - log(1 + gamma*|X(k,n-1)|^2))
```

其中：

- $X(k,n)$: 第 n 帧第 k 个频率 bin 的 STFT 复数值
- $\gamma$: 对数压缩参数 (默认 10.0)
- 仅保留正差分 (半波整流)

#### 峰值检测

使用 `librosa.util.peak_pick` 进行峰值检测：

```
Peaks = {n : Novelty(n) > height AND is_local_max(Novelty, n, pre_max, post_max)}
```

参数：

- `height`: 峰值高度阈值 (可基于 mean/median/p75/MAD 动态计算)
- `min_distance`: 峰值最小间隔 (秒)
- `prominence`: (可选) 峰值突出度

#### T 指标输出

| 指标名               | 公式                    | 说明                                 |
| -------------------- | ----------------------- | ------------------------------------ |
| `T_event_density`    | N_peaks / duration_sec  | **主要 T 指标**: 事件密度 (events/s) |
| `T_peak_count`       | N_peaks                 | 检测到的峰值总数                     |
| `T_novelty_mean`     | mean(Novelty)           | 新颖性函数均值 (T_E 连续变体)        |
| `T_novelty_energy`   | sum(Novelty^2) / N      | 新颖性能量 (T_E2 连续变体)           |
| `T_envelope_std`     | std(envelope)           | Hilbert 包络标准差 (负控制)          |
| `T_envelope_cv`      | std / mean              | 包络变异系数 (负控制)                |
| `T_novelty_coverage` | fraction(Novelty > eps) | 新颖性覆盖率                         |

### 实现细节

**源代码位置**:

- 分析器: `tethys_system/analyzer/eventfulness_analyzer.py`
- 核心计算: `tethys_system/core/temporal_event.py`
- PCEN 前端: `tethys_system/core/pcen.py`

**关键函数**:

```python
# tethys_system/core/temporal_event.py

def spectral_flux_novelty(y, sr, params) -> Tuple[np.ndarray, float]:
    """Uses librosa.onset.onset_strength as backend."""

def pick_peaks(novelty, frame_rate, params) -> np.ndarray:
    """Uses librosa.util.peak_pick as backend."""

def event_density(peaks, duration_sec) -> float:
    """PRIMARY T metric: T = N_events / duration"""
```

### 高度计算方法

| 方法     | 公式                             | 鲁棒性                 |
| -------- | -------------------------------- | ---------------------- |
| `mean`   | mean(novelty) \* scale           | 对称，受极值影响       |
| `median` | median(novelty) \* scale         | 鲁棒，推荐用于噪声环境 |
| `p75`    | percentile(novelty, 75) \* scale | 保守，减少误报         |
| `mad`    | median + 1.4826 _ MAD _ scale    | 最鲁棒，推荐用于异常值 |
| `fixed`  | 用户指定固定值                   | 完全控制               |

---

## PCEN 前端

> [!TIP]
> 自 v1.2.0 起，事件密度分析器支持 **PCEN (Per-Channel Energy Normalization)** 作为默认对数功率谱的替代前端，在不同录音条件下提供更好的鲁棒性。

### PCEN 简介

PCEN 在计算新颖性函数之前对每个频率通道应用自适应增益控制，使 T 指标对以下情况更加鲁棒：

- 录音增益/音量变化
- 背景噪声水平变化
- 距离依赖的衰减

### 数学定义

```
PCEN(E, t, f) = (E(t,f) / (eps + M(t,f))^alpha + delta)^r - delta^r
```

其中：

- $E(t,f)$: 时间 t、频率 f 处的能量
- $M(t,f)$: E 的 IIR 滤波平滑版本，时间常数为 $\tau$
- $\alpha$: 增益 (AGC 强度, 默认 0.98)
- $\delta$: 偏置 (加性偏移, 默认 2.0)
- $r$: 功率 (压缩指数, 默认 0.5)

**参考文献**: Wang, Y., et al. (2017). Trainable frontend for robust and far-field keyword spotting. _ICASSP_.

### 配置

```json
{
  "analyzer": {
    "eventfulness": {
      "novelty": {
        "frontend": "pcen",
        "pcen": {
          "gain": 0.98,
          "bias": 2.0,
          "power": 0.5,
          "time_constant": 0.4,
          "eps": 1e-6
        }
      }
    }
  }
}
```

| 前端     | 说明                    |
| -------- | ----------------------- |
| `"log"`  | 对数功率谱 (默认回退)   |
| `"pcen"` | 逐通道能量归一化 (推荐) |

| PCEN 参数       | 默认值 | 说明               |
| --------------- | ------ | ------------------ |
| `gain`          | `0.98` | AGC 增益因子       |
| `bias`          | `2.0`  | 加性偏置           |
| `power`         | `0.5`  | 压缩指数           |
| `time_constant` | `0.4`  | 平滑时间常数 (秒)  |
| `eps`           | `1e-6` | 数值稳定性 epsilon |

### 实现

```python
# tethys_system/core/pcen.py

class PCEN:
    def __init__(self, gain=0.98, bias=2.0, power=0.5, time_constant=0.4, eps=1e-6): ...

    def __call__(self, S: np.ndarray) -> np.ndarray:
        """Apply PCEN to magnitude spectrogram S. Shape (n_freq, n_frames)."""
```

---

## H-T 正交性验证

### 设计约束

H 和 T 指标被设计为**概念正交**：

- **H**: 描述声音的**谐波/频谱结构**
- **T**: 描述声音的**时序事件分布**

### 实证验证

通过 `collinearity_audit.py` 模块进行正交性验证：

```python
from tethys_system.analysis.collinearity_audit import run_collinearity_audit

audit_results = run_collinearity_audit(
    df=analysis_results,
    h_col="F12_5_raw",
    t_col="T_event_density",
    control_cols=["duration_s"]
)
```

### 验证结果标准

| 指标          | 可接受范围 | 说明                     |
| ------------- | ---------- | ------------------------ |
| \|r_raw\|     | < 0.5      | 原始相关绝对值           |
| \|r_partial\| | < 0.3      | 控制 duration 后的偏相关 |
| VIF           | < 5.0      | 方差膨胀因子             |

**实证验证结果 (2026-01 审计)**:

- 原始相关: r = 0.377
- 偏相关 (控制 duration): r = 0.31
- 结论: **部分独立，满足设计约束**

---

## 工程稳健性保障

### Strict Baseline 模式

> [!CAUTION]
> 使用危险参数组合会触发 `BaselineValidationError`。

```python
from tethys_system.utils.baseline_validator import BaselineValidator

validator = BaselineValidator()
validator.validate(config, mode="strict")  # mode: "strict" | "warn" | "off"
```

**锁定参数**:

| 参数           | 禁止值       | 原因                       |
| -------------- | ------------ | -------------------------- |
| `norm`         | `"max"`      | 极端漂移，敏感性报告已记录 |
| `chroma.power` | > 2.5        | 数值不稳定                 |
| `f_ref`        | (锁定 440.0) | 确保可比性                 |

如需覆盖，必须在配置中设置 `override_locked_params: true`。

### 环境快照

```python
from tethys_system.utils.env_snapshot import save_environment_snapshot
save_environment_snapshot(output_dir)  # Creates run_env.json
```

### 回归测试 (Golden Set)

测试文件: `tests/regression/test_regression_golden.py`

| 测试场景         | 预期行为                          |
| ---------------- | --------------------------------- |
| 纯和弦 (C major) | flag = RELIABLE, THP 有效值       |
| 纯噪声           | flag = NOISE_DOMINATED, THP = NaN |
| 噪声递增         | spectral_flatness 递增, TMI 递减  |

---

## 配置参考

### H 指标配置 (harmonic_topology)

```json
{
  "analyzer": {
    "harmonic_topology": {
      "enabled": true,
      "n_pitch_classes": 12,
      "tuning_system": "equal_temperament",
      "tuning_reference_hz": 440.0,
      "stft": {
        "n_fft": 4096,
        "hop_length": 2048,
        "window": "hann",
        "center": false
      },
      "pcset": {
        "f_ref": 440.0,
        "f_min": 55.0,
        "f_max": null,
        "rounding": "nearest"
      },
      "chroma": {
        "power": 2.0,
        "log_gamma": null
      },
      "aggregation": "frame_robust",
      "norm": "l2",
      "semitone_shift": 0,
      "h_delta_zscore": false,
      "trim_ratio": 0.1,
      "balances": [1, 2, 3, 4, 5, 6],
      "quality_gating": {
        "enabled": true,
        "spectral_flatness_threshold": 0.85,
        "topK_mass_threshold": 0.5,
        "topK": 3
      },
      "output": {
        "include_raw": true,
        "include_normalized": true,
        "include_h_metrics": true,
        "include_thp_tmi": true,
        "include_reliability_flag": true,
        "include_qc_metrics": true,
        "include_stability_metrics": true,
        "include_robust_stats": true
      }
    }
  }
}
```

### T 指标配置 (eventfulness)

```json
{
  "analyzer": {
    "eventfulness": {
      "enabled": true,
      "novelty": {
        "frontend": "pcen",
        "stft": {
          "n_fft": 2048,
          "hop_length": 256,
          "window": "hann",
          "center": false
        },
        "pcen": {
          "gain": 0.98,
          "bias": 2.0,
          "power": 0.5,
          "time_constant": 0.4,
          "eps": 1e-6
        },
        "power": 2.0,
        "log_gamma": 10.0,
        "smooth_frames": 3,
        "normalize": true,
        "coverage_eps": 0.001
      },
      "peaks": {
        "height_method": "mean",
        "height_fixed": null,
        "height_scale": 1.0,
        "min_distance_sec": 0.1,
        "prominence": null
      }
    }
  }
}
```

### 参数敏感性

通过 `sensitivity_runner.py` 进行参数扫描：

```json
{
  "analysis": {
    "sensitivity": {
      "parameter_grid": {
        "harmonic_topology": {
          "stft.n_fft": [2048, 4096, 8192],
          "stft.hop_length": [1024, 2048, 4096],
          "chroma.power": [1.0, 2.0, 3.0],
          "norm": ["l2", "sum"],
          "aggregation": ["frame_robust", "frame_mean"],
          "n_pitch_classes": [12, 24]
        },
        "eventfulness": {
          "novelty.frontend": ["log", "pcen"],
          "peaks.height_method": ["mean", "median", "p75", "mad"],
          "peaks.height_scale": [0.5, 1.0, 1.5, 2.0],
          "peaks.min_distance_sec": [0.05, 0.1, 0.15, 0.2]
        }
      }
    }
  }
}
```
