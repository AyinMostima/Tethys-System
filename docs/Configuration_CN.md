# 配置参考指南

## 目录

1. [配置文件结构](#配置文件结构)
2. [全局配置](#全局配置)
3. [共享 Chroma 配置](#共享-chroma-配置)
4. [分析器配置](#分析器配置)
   - [谐波拓扑 (H 指标)](#h-指标分析器-harmonic_topology)
   - [事件密度 (T 指标)](#t-指标分析器-eventfulness)
   - [声学指标](#声学分析器-acoustic)
   - [和弦分析](#和弦分析器-chord)
   - [BirdNET](#birdnet-分析器)
   - [YAMNet](#yamnet-分析器)
   - [Musical](#musical-分析器)
   - [不谐和度](#不谐和度分析器-dissonance)
   - [节奏](#节奏分析器-tempo)
   - [Tonnetz](#tonnetz-分析器)
   - [分段分析](#分段分析器-segmented)
5. [敏感性分析配置](#敏感性分析配置)
6. [预设方案](#预设方案)

---

## 配置文件结构

Tethys 使用 JSON 格式配置文件，包含四个顶层节:

```json
{
  "input": { ... },      // 输入设置
  "global": { ... },     // 全局参数
  "analyzer": { ... },   // 分析器配置
  "analysis": { ... }    // 敏感性/共线性分析配置
}
```

**配置文件位置**:

- 参考配置: `examples/config.json`
- 预设方案: `defaultconfig/*.json`

---

## 全局配置

### 完整模板

```json
{
  "input": {
    "audio_dir": "data",
    "file_extension": ".wav"
  },
  "global": {
    "device": "cpu",
    "gain": 1.0,
    "vadc": 5.0,
    "sensitivity": -35.0,
    "lat": 31.0,
    "lon": 121.0,
    "denoising": {
      "enabled": false
    },
    "checkpoint_path": "tethys_checkpoint.json",
    "failed_files_checkpoint": "tethys_failed_files.json",
    "batch_size": 2,
    "batch_output_format": "pkl"
  }
}
```

### 参数说明

| 参数                             | 类型   | 默认值                       | 说明                          |
| -------------------------------- | ------ | ---------------------------- | ----------------------------- |
| `input.audio_dir`                | string | `"data"`                     | 音频文件目录 (相对或绝对路径) |
| `input.file_extension`           | string | `".wav"`                     | 音频文件扩展名过滤            |
| `global.device`                  | string | `"cpu"`                      | 计算设备 (`cpu` / `cuda`)     |
| `global.gain`                    | float  | `1.0`                        | 音频增益系数                  |
| `global.vadc`                    | float  | `5.0`                        | ADC 参考电压 (V)              |
| `global.sensitivity`             | float  | `-35.0`                      | 麦克风灵敏度 (dB)             |
| `global.lat`                     | float  | --                           | 纬度 (BirdNET 使用)           |
| `global.lon`                     | float  | --                           | 经度 (BirdNET 使用)           |
| `global.denoising.enabled`       | bool   | `false`                      | 降噪开关 (v1.0.3 中已禁用)    |
| `global.checkpoint_path`         | string | `"tethys_checkpoint.json"`   | 主检查点文件路径              |
| `global.failed_files_checkpoint` | string | `"tethys_failed_files.json"` | 失败文件检查点路径            |
| `global.batch_size`              | int    | `2`                          | 每批文件数                    |
| `global.batch_output_format`     | string | `"pkl"`                      | 输出格式 (`pkl` / `xlsx`)     |

> [!WARNING]
> `denoising.enabled` 在 v1.0.3 中已禁用。启用将抛出 `RuntimeError`，因为原有的频谱减法实现缺少相位重建。

---

## 共享 Chroma 配置

共享 `chroma` 节设置统一的 chroma 后端，供 `chord` 和 `harmonic_topology` 分析器使用，确保音高类提取的一致性。

```json
{
  "analyzer": {
    "chroma": {
      "backend": "librosa_chroma_stft",
      "n_fft": 4096,
      "hop_length": 2048,
      "window": "hann",
      "center": true,
      "f_ref": 440.0,
      "norm": null
    }
  }
}
```

| 参数         | 默认值                  | 说明                                                   |
| ------------ | ----------------------- | ------------------------------------------------------ |
| `backend`    | `"librosa_chroma_stft"` | Chroma 后端 (`librosa_chroma_stft` 或 `pcset_backend`) |
| `n_fft`      | `4096`                  | FFT 窗口大小                                           |
| `hop_length` | `2048`                  | 跳步长度 (样本数)                                      |
| `window`     | `"hann"`                | 窗函数                                                 |
| `center`     | `true`                  | STFT 中心填充                                          |
| `f_ref`      | `440.0`                 | 调音参考频率 (Hz)                                      |
| `norm`       | `null`                  | 归一化 (null = 不归一化)                               |

---

## 分析器配置

### H 指标分析器 (harmonic_topology)

> [!IMPORTANT]
> 默认 `norm` 为 `"l2"`，`aggregation` 为 `"frame_robust"`，以提高稳定性。系统通过 `n_pitch_classes` 支持任意 N-TET 的广义 F(N,b)。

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

**关键参数**:

| 参数                                         | 默认值                | 说明                                                             |
| -------------------------------------------- | --------------------- | ---------------------------------------------------------------- |
| `n_pitch_classes`                            | `12`                  | 色彩宇宙大小 (12=标准, 24=四分音)                                |
| `tuning_system`                              | `"equal_temperament"` | 调律系统 (`equal_temperament`, `just_intonation`, `pythagorean`) |
| `tuning_reference_hz`                        | `440.0`               | 调律参考频率                                                     |
| `norm`                                       | `"l2"`                | 归一化方法 (`l2`, `max`, `sum`, `none`)                          |
| `aggregation`                                | `"frame_robust"`      | 聚合方法 (`global_sum`, `frame_mean`, `frame_robust`)            |
| `balances`                                   | `[1,2,3,4,5,6]`       | 计算哪些 Fourier Balance 阶数 b                                  |
| `quality_gating.enabled`                     | `true`                | 启用 THP/TMI 质量门控                                            |
| `quality_gating.spectral_flatness_threshold` | `0.85`                | 噪声拒绝的频谱平坦度阈值                                         |
| `quality_gating.topK_mass_threshold`         | `0.5`                 | 顶 K 个音高类最低能量占比                                        |
| `semitone_shift`                             | `0`                   | 分析前应用移调                                                   |
| `trim_ratio`                                 | `0.1`                 | 鲁棒聚合的修剪比例                                               |

> [!WARNING]
> `norm="max"` 被视为危险配置，在严格模式下会触发 `BaselineValidationError`，原因是敏感性报告中记录的极端漂移。

> [!IMPORTANT]
> CCI (协和复杂度指数) 和 SDI (结构不谐和指数) 仅在 `n_pitch_classes=12` 时计算，因为其理论基础特定于 12-TET。对于其他 N 值，仅输出原始/归一化 F(N,b) 力。

**输出指标** (N=12):

- `F12_1` ~ `F12_6`: 每阶 b 的原始 Fourier Balance 值
- `F12_1_norm` ~ `F12_6_norm`: 按理论最大值归一化
- `F12_5_raw` (CCI), `F12_4_raw` (SDI): 主要协和/不谐和指标
- `H_delta_norm`: 归一化协和-不谐和差值
- `THP_score`: 调性和谐潜力 (不可靠时为 NaN)
- `TMI_score`: 调性遮蔽/干扰指数 (1 - spectral_flatness)
- `reliability_flag`: `RELIABLE` / `UNRELIABLE` / `NOISE_DOMINATED`

**输出指标** (N=24, 示例):

- `F24_1`, `F24_3`, `F24_5`, `F24_8`: 配置阶数的原始力
- `F24_1_norm` 等: 归一化值

### T 指标分析器 (eventfulness)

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

**前端选项**:

| 前端     | 说明                    |
| -------- | ----------------------- |
| `"log"`  | 对数功率谱 (默认回退)   |
| `"pcen"` | 逐通道能量归一化 (推荐) |

**峰值高度方法**:

| 方法     | 说明                         |
| -------- | ---------------------------- |
| `mean`   | 均值阈值                     |
| `median` | 中位数阈值 (推荐)            |
| `p75`    | 第 75 百分位阈值             |
| `mad`    | MAD 鲁棒阈值                 |
| `fixed`  | 固定值 (设置 `height_fixed`) |

**PCEN 参数** (当 `frontend="pcen"` 时):

| 参数            | 默认值 | 说明               |
| --------------- | ------ | ------------------ |
| `gain`          | `0.98` | AGC 增益因子       |
| `bias`          | `2.0`  | 加性偏置           |
| `power`         | `0.5`  | 压缩指数           |
| `time_constant` | `0.4`  | 平滑时间常数 (秒)  |
| `eps`           | `1e-6` | 数值稳定性 epsilon |

**输出指标**:

- `T_event_density`: 事件密度 (events/s)
- `T_novelty_mean`, `T_novelty_energy`: 连续新颖性变体
- `T_novelty_coverage`: 超过阈值的时间比例
- `T_silence_ratio`: 静音比例
- `T_effective_duration_sec`: 有效时长

### 声学分析器 (acoustic)

```json
{
  "analyzer": {
    "acoustic": {
      "enabled": true,
      "include_per_bin_indices": true,
      "temporal": {
        "db_threshold": 3,
        "reject_duration": 0.01
      },
      "spectrogram": {
        "window": "hann",
        "nperseg": 1024,
        "noverlap_ratio": 0.5
      },
      "frequency_limits": {
        "low": [0, 1500],
        "mid": [1500, 8000],
        "high": [8000, 20000]
      },
      "mask": {
        "param1": 6,
        "param2": 0.5
      },
      "r_compatible": "soundecology",
      "verbose": false
    }
  }
}
```

| 参数                         | 默认值           | 说明                        |
| ---------------------------- | ---------------- | --------------------------- |
| `include_per_bin_indices`    | `true`           | 输出按频段指标 (返回 Tuple) |
| `temporal.db_threshold`      | `3`              | 活动检测的 dB 阈值          |
| `temporal.reject_duration`   | `0.01`           | 最小事件持续时间 (秒)       |
| `spectrogram.nperseg`        | `1024`           | 频谱图的段长度              |
| `spectrogram.noverlap_ratio` | `0.5`            | 重叠比例                    |
| `frequency_limits`           | 见上             | 低/中/高频段边界 (Hz)       |
| `mask.param1`                | `6`              | MAAD 掩码参数 1             |
| `mask.param2`                | `0.5`            | MAAD 掩码参数 2             |
| `r_compatible`               | `"soundecology"` | R 包兼容模式                |

**输出指标**: ACI, NDSI, ADI, Hf, Ht, LEQf, AnthroEnergy, BioEnergy, SPL，以及启用时的按频段变体。

### 和弦分析器 (chord)

```json
{
  "analyzer": {
    "chord": {
      "enabled": true,
      "use_raw_for_hmm": false,
      "stft": {
        "n_fft": 4096,
        "hop_length": 2048,
        "win_length": 4096,
        "window": "hann",
        "center": true
      },
      "filtering": {
        "enabled": true,
        "highpass_cutoff": 150,
        "lowpass_cutoff": 11000,
        "filter_order": 4
      },
      "tuning": {
        "reference_frequency": 440.0
      },
      "template": {
        "harmonic_decay": 0.9,
        "include_nonchord": false
      },
      "hmm": {
        "enabled": true,
        "self_transition_prob": 0.99,
        "observation_method": "softmax",
        "observation_temperature": 1.0,
        "initial_distribution": "uniform",
        "enable_diagnostics": false
      },
      "smoothing": {
        "enabled": true,
        "method": "median",
        "window": 5,
        "enable_gap_bridging": true
      },
      "pitch_tracking": {
        "enabled": false,
        "threshold_method": "otsu",
        "threshold_value": 1.0
      },
      "outputs": {
        "include_matrices": false,
        "include_details": false,
        "include_summary": true,
        "include_sequence": false
      },
      "compute_fourier_balance": false
    }
  }
}
```

| 参数                          | 默认值      | 说明                                 |
| ----------------------------- | ----------- | ------------------------------------ |
| `hmm.self_transition_prob`    | `0.99`      | 自保持概率 (非转移概率)              |
| `hmm.observation_method`      | `"softmax"` | 观测似然方法                         |
| `hmm.observation_temperature` | `1.0`       | Softmax 温度                         |
| `template.harmonic_decay`     | `0.9`       | 谐波模板衰减率                       |
| `filtering.enabled`           | `true`      | 分析前应用带通滤波                   |
| `filtering.highpass_cutoff`   | `150`       | 高通截止频率 (Hz)                    |
| `filtering.lowpass_cutoff`    | `11000`     | 低通截止频率 (Hz)                    |
| `compute_fourier_balance`     | `false`     | 在和弦分析器内部计算 Fourier Balance |

> [!IMPORTANT]
> `self_transition_prob` 代表**自保持概率**，而非转移概率。低于 0.8 的值将触发 `ValueError`。旧配置键 `transition_probability` 会自动迁移。

**输出指标**: `chord_histogram_24`, `root_distribution_12`, `major_minor_ratio`, `chord_entropy`, `chord_turnover`, `chord_root_pc`, `chord_quality`，以及可选的 JSON 和弦序列。

### BirdNET 分析器

```json
{
  "analyzer": {
    "birdnet": {
      "enabled": true,
      "parameters": {
        "min_confidence": 0.1,
        "max_detections": 10,
        "overlap": 0.5
      },
      "include_time_info": true,
      "include_all_detections": true,
      "aggregate_method": "confidence"
    }
  }
}
```

| 参数                        | 默认值         | 说明                   |
| --------------------------- | -------------- | ---------------------- |
| `parameters.min_confidence` | `0.1`          | 最低置信度阈值         |
| `parameters.max_detections` | `10`           | 每段最大检测数         |
| `parameters.overlap`        | `0.5`          | 分析窗口重叠           |
| `include_time_info`         | `true`         | 包含每次检测的起止时间 |
| `include_all_detections`    | `true`         | 返回所有超过阈值的检测 |
| `aggregate_method`          | `"confidence"` | 多次检测的聚合方法     |

> [!TIP]
> 当 `include_time_info=true` 时，BirdNET 输出的时间检测数据可驱动 SegmentedAnalyzer 中的门控双轨道 (背景/鸟声) 分段工作流。

**输出指标**: `bird_species_top1`, `bird_confidence_top1`, `bird_species_count`, `bird_present_ratio`，以及启用时的逐检测时间窗口。

### YAMNet 分析器

```json
{
  "analyzer": {
    "yamnet": {
      "enabled": true,
      "include_top_classes": true,
      "include_all_scores": false,
      "include_embeddings": false,
      "parameters": {
        "top_k": 5,
        "confidence_threshold": 0.1,
        "max_segments": 30
      }
    }
  }
}
```

| 参数                              | 默认值  | 说明                    |
| --------------------------------- | ------- | ----------------------- |
| `include_top_classes`             | `true`  | 包含前 k 个类名         |
| `include_all_scores`              | `false` | 包含全部 521 个类的分数 |
| `include_embeddings`              | `false` | 包含音频嵌入            |
| `parameters.top_k`                | `5`     | 返回的前 k 个类数量     |
| `parameters.confidence_threshold` | `0.1`   | 最低类置信度            |
| `parameters.max_segments`         | `30`    | 最大处理段数            |

**输出指标**: `yamnet_top1_class`, `yamnet_top1_score`, `yamnet_top{k}_class/score`, `traffic_ratio` (检测到交通类时)。

### Musical 分析器

```json
{
  "analyzer": {
    "musical": {
      "enabled": true,
      "include_key": true,
      "include_tempo": false,
      "include_onsets": true,
      "parameters": {
        "fps_tempo": 100,
        "fps_onset": 100,
        "onset_peak_threshold": 0.5,
        "onset_pre_avg": 0.1,
        "onset_post_avg": 0.1
      }
    }
  }
}
```

| 参数                   | 默认值  | 说明               |
| ---------------------- | ------- | ------------------ |
| `include_key`          | `true`  | 检测调性           |
| `include_tempo`        | `false` | 计算节拍特征       |
| `include_onsets`       | `true`  | 计算起始点统计     |
| `parameters.fps_tempo` | `100`   | 节拍估计每秒帧数   |
| `parameters.fps_onset` | `100`   | 起始点检测每秒帧数 |

> [!TIP]
> 设置 `include_tempo=false` 可避免生成大型节拍图矩阵，建议在生产批处理中使用。

### 不谐和度分析器 (dissonance)

```json
{
  "analyzer": {
    "dissonance": {
      "enabled": true,
      "fft": {
        "hop_length": 2048,
        "n_fft": 4096
      },
      "dissonance_function": {
        "sigma": 15,
        "peak_frequency": 33
      },
      "peak_detection": {
        "threshold_ratio": 0.1,
        "delta_ratio": 0.5,
        "pre_max": 10,
        "post_max": 10,
        "pre_avg": 10,
        "post_avg": 10,
        "wait": 5
      },
      "analysis": {
        "include_time_series": false,
        "include_statistics": true,
        "normalize_output": true
      }
    }
  }
}
```

| 参数                                 | 默认值  | 说明                      |
| ------------------------------------ | ------- | ------------------------- |
| `dissonance_function.sigma`          | `15`    | Plomp-Levelt 曲线宽度参数 |
| `dissonance_function.peak_frequency` | `33`    | 临界带宽峰值频率          |
| `analysis.include_time_series`       | `false` | 输出逐帧不谐和度          |
| `analysis.include_statistics`        | `true`  | 输出汇总统计              |
| `analysis.normalize_output`          | `true`  | 将不谐和度归一化到 [0,1]  |

### 节奏分析器 (tempo)

```json
{
  "analyzer": {
    "tempo": {
      "enabled": true
    }
  }
}
```

> [!WARNING]
> Tempo 分析器会产生大型节拍图矩阵。除非特别需要节拍分析，否则建议在生产批处理中禁用 (`enabled: false`)。

### Tonnetz 分析器

```json
{
  "analyzer": {
    "tonnetz": {
      "enabled": true
    }
  }
}
```

> [!WARNING]
> Tonnetz 分析器会产生大型轨迹矩阵。除非特别需要 Neo-Riemannian 分析，否则建议在生产批处理中禁用 (`enabled: false`)。

### 分段分析器 (segmented)

`SegmentedAnalyzer` 在固定窗口间隔上计算选定指标，同时产生整段录音和逐段结果。

#### 配置模板

```json
{
  "analyzer": {
    "segmented": {
      "enabled": true,
      "compute": {
        "full_record": true,
        "per_segment": true
      },
      "segmentation": {
        "method": "fixed_window",
        "fixed_window_sec": 10.0,
        "fixed_hop_sec": 10.0,
        "min_segment_sec": 1.0,
        "max_segments": 200
      },
      "segment_analyzers": {
        "harmonic_topology": true,
        "acoustic": true,
        "eventfulness": true,
        "chord": true
      },
      "metric_overrides": {
        "chord": {
          "hmm": { "target_chord_duration_sec": 10.0 },
          "outputs": { "include_summary": true, "include_sequence": false }
        }
      },
      "output": {
        "include_summary": true,
        "summary_method": "weighted"
      }
    }
  }
}
```

#### 优先级规则

分段配置使用继承的基础分析器参数加上覆盖增量:

```
effective[group] = deep_merge(analyzer[group], analyzer.segmented.metric_overrides[group])
```

#### 输出控制

| 键                              | 类型   | 说明                            |
| ------------------------------- | ------ | ------------------------------- |
| `compute.full_record`           | bool   | 输出未分段的整段录音指标        |
| `compute.per_segment`           | bool   | 输出逐段指标                    |
| `segment_analyzers`             | dict   | 选择分段计算的指标组            |
| `output.include_summary`        | bool   | 输出跨段聚合摘要                |
| `output.summary_method`         | string | `mean`, `median`, 或 `weighted` |
| `segmentation.method`           | string | 分段方法 (`fixed_window`)       |
| `segmentation.fixed_window_sec` | float  | 窗口持续时间 (秒)               |
| `segmentation.fixed_hop_sec`    | float  | 窗口间跳步 (秒)                 |
| `segmentation.min_segment_sec`  | float  | 最小段持续时间                  |
| `segmentation.max_segments`     | int    | 最大段数                        |

#### 支持的分段分析器组

- `harmonic_topology`
- `acoustic`
- `eventfulness`
- `chord`

不支持的名称会被静默跳过并记录在 `segmented_metrics.meta.unsupported_analyzers`。

详细指南: [Segmented Analysis (EN)](./Segmented_Analysis_EN.md) | [Segmented Analysis (CN)](./Segmented_Analysis_CN.md)

---

## 敏感性分析配置

详见 `docs/Sensitivity_Analysis_CN.md` 完整文档。

### 快速配置

```json
{
  "analysis": {
    "sensitivity": {
      "enabled": true,
      "method": "grid",
      "indices": {
        "include": ["NDSI", "ACI", "F12_5_raw", "T_event_density"]
      },
      "parameter_grid": {
        "acoustic": {
          "spectrogram.nperseg": [512, 1024, 2048]
        },
        "chord": {
          "template.harmonic_decay": [0.6, 0.9],
          "hmm.self_transition_prob": [0.95, 0.99, 0.995]
        },
        "harmonic_topology": {
          "chroma.power": [1.5, 2.0, 2.5],
          "norm": ["l1", "l2"]
        }
      }
    },
    "collinearity": {
      "enabled": false
    }
  }
}
```

### 敏感性方法

| 方法       | 说明                     |
| ---------- | ------------------------ |
| `grid`     | 系统化参数网格探索       |
| `bayesian` | 基于 Optuna 的贝叶斯优化 |
| `morris`   | Morris 初等效应筛选      |
| `sobol`    | Sobol 全局敏感性指标     |

### 共线性审计

```json
{
  "analysis": {
    "collinearity": {
      "enabled": true
    }
  }
}
```

计算 H-T 正交性指标: Pearson/Spearman 相关、偏相关、VIF (方差膨胀因子) 和交叉验证。

---

## 预设方案

`defaultconfig/` 目录提供 **14** 个研究就绪的预设:

| 文件                            | 用途                        |
| ------------------------------- | --------------------------- |
| `soundscape_research.json`      | 通用声景研究                |
| `bird_diversity.json`           | 鸟类多样性监测              |
| `ht_validation.json`            | H-T 指标验证                |
| `full_features.json`            | 全特征提取 (所有分析器)     |
| `sensitivity_analysis.json`     | 参数敏感性研究              |
| `experimental_research.json`    | 实验研究配置                |
| `publication_ready.json`        | 出版就绪输出                |
| `minimal_fast.json`             | 快速初步分析                |
| `quick_scan.json`               | 快速扫描 (最小输出)         |
| `audio_research.json`           | 音频研究配置                |
| `harmonic_niche_research.json`  | 谐波生态位分割 (微音程研究) |
| `harmonic_niche_config.json`    | 谐波生态位配置 (AAH 生产)   |
| `segmented_chord_template.json` | 分段和弦指纹工作流          |
| `README.md`                     | 预设使用指南                |

### 使用方法

```python
from tethys_system.utils.config import set_config_path

# 使用预设配置
set_config_path("defaultconfig/soundscape_research.json")
```

```powershell
# 复制预设到工作配置
copy defaultconfig\ht_validation.json examples\config.json
python examples\full_analysis_example.py
```

### ConfigBuilder (编程方式)

```python
from tethys_system.utils.config import ConfigBuilder

# 构建自定义配置
builder = ConfigBuilder()
builder.set_input("data/my_audio", ".wav")
builder.set_global(batch_size=50, device="cpu")
builder.enable_analyzer("acoustic")
builder.enable_analyzer("harmonic_topology", balances=[1, 3, 4, 5])
builder.save("my_config.json")
```
