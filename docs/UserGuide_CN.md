# Tethys Soundscape Analysis System 使用指南

## 目录

1. [系统概述](#系统概述)
2. [安装与配置](#安装与配置)
3. [基础使用流程](#基础使用流程)
4. [分析器模块详解](#分析器模块详解)
5. [配置参数详解](#配置参数详解)
6. [高级使用技巧](#高级使用技巧)
7. [故障排除](#故障排除)

---

## 系统概述

Tethys Soundscape Analysis System 是一个专业的音景分析系统，专为生态声学研究设计。该系统集成了多种先进的音频分析算法，能够从音频数据中提取丰富的生态、音乐和声学特征。

### 核心特性

- **多维度分析**: 集成声学指标、音乐特征、和弦分析、节奏检测等多种分析方法
- **批处理能力**: 支持大规模音频文件的批量处理
- **断点续传**: 内置检查点机制，支持中断后继续处理
- **灵活配置**: 丰富的配置选项，适应不同研究需求
- **可视化支持**: 内置多种可视化工具，便于结果分析

### 主要应用场景

- 生态声学研究：栖息地质量评估、生物多样性监测
- 音乐信息检索：和弦识别、节奏分析、调性分析
- 声景生态学：城市噪音分析、自然环境监测
- 音频内容分析：音频分类、声音事件检测

---

## 安装与配置

### 环境要求

- Python 3.8 或更高版本
- 推荐使用 Conda 环境管理

### 安装步骤

#### 1. 创建虚拟环境

```bash
conda create --name tethys-env python=3.9 -y
conda activate tethys-env
```

#### 2. 安装依赖

```bash
# 更新pip
python -m pip install --upgrade pip

# 安装核心依赖
pip install Cython numpy==1.23.5

# 安装所有依赖
pip install -r requirements.txt

# 安装TensorFlow Lite（Windows用户）
pip install ".\tflite_runtime-2.5.0.post1-cp39-cp39-win_amd64.whl"
```

#### 3. 安装 Tethys 系统

```bash
pip install -e .
```

### 配置文件说明

系统使用 JSON 格式的配置文件，主要包含以下部分：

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
    "batch_size": 2,
    "batch_output_format": "pkl"
  },
  "analyzer": {
    "acoustic": { "enabled": true },
    "chord": { "enabled": true },
    "tempo": { "enabled": true }
  }
}
```

---

## 基础使用流程

### 1. 快速开始

最简单的使用方式是使用提供的示例脚本：

```python
# 导入必要模块
from pathlib import Path
from tethys_system.utils.config import set_config_path
from tethys_system.pipeline.orchestrator import Orchestrator

# 设置配置文件路径
config_path = "examples/config.json"
set_config_path(config_path)

# 创建编排器实例
orchestrator = Orchestrator(
    input_dir="examples/data",
    output_dir="examples/output"
)

# 运行分析
orchestrator.run()
```

### 2. 单文件分析示例

```python
from tethys_system.analyzer.acoustic import AcousticAnalyzer
from tethys_system.utils.config import get_config

# 获取配置
config = get_config()

# 创建分析器实例
analyzer = AcousticAnalyzer("path/to/audio.wav", config)

# 运行分析
results = analyzer.run()

# 如果启用了per_bin索引，结果是tuple
if isinstance(results, tuple):
    df_indices, df_per_bin = results
    print("标量指标数量:", len(df_indices.columns))
    print("频段指标数量:", len(df_per_bin.columns))
else:
    print("分析结果:", results.head())
```

### 3. 批处理分析

系统支持大规模音频文件的批处理：

```python
# 设置批处理参数
orchestrator = Orchestrator(
    input_dir="large_dataset/",
    output_dir="results/",
    checkpoint_path="checkpoint.json"
)

# 批处理会自动:
# 1. 扫描输入目录下的所有音频文件
# 2. 按配置的batch_size分批处理
# 3. 保存中间结果到intermediate/目录
# 4. 最终合并所有结果
orchestrator.run()
```

---

## 分析器模块详解

### 1. 声学分析器 (AcousticAnalyzer)

#### 功能概述

声学分析器计算一系列标准化的声学指标，用于量化音频的生态声学特性。

#### 数学原理

**时域指标**：

- **ACTcount**: 活动计数，超过阈值的音频段数量
- **ACTfraction**: 活动比例 = ACTcount / 总段数
- **ACTmean**: 活动段的平均声压级
- **EVNcount**: 声音事件计数

**频域指标**：

- **ACI (声学复杂性指数)**:

  ```
  ACI = Σ|I(k,t+1) - I(k,t)| / Σ I(k,t)
  ```

  其中 I(k,t)是频率 k 在时间 t 的强度

- **NDSI (归一化差异声景指数)**:

  ```
  NDSI = (Biophony - Anthrophony) / (Biophony + Anthrophony)
  ```

  其中 Biophony 通常为 1-8kHz，Anthrophony 为 1-2kHz

- **Hf (高频能量比)**:
  频谱重心位置的度量，反映高频成分的相对强度

#### 使用示例

```python
# 基础配置
acoustic_config = {
    "enabled": True,
    "include_per_bin_indices": True,
    "temporal": {
        "db_threshold": 3,
        "reject_duration": 0.01
    },
    "frequency_limits": {
        "low": [0, 1500],
        "mid": [1500, 8000],
        "high": [8000, 20000]
    }
}

# 创建分析器
analyzer = AcousticAnalyzer(audio_path, config)
results = analyzer.run()

# 解析结果
if isinstance(results, tuple):
    scalar_indices, per_bin_indices = results

    # 查看关键指标
    print(f"ACI: {scalar_indices['ACI'].iloc[0]:.3f}")
    print(f"NDSI: {scalar_indices['NDSI'].iloc[0]:.3f}")
    print(f"Hf: {scalar_indices['Hf'].iloc[0]:.3f}")
```

### 2. 和弦分析器 (ChordAnalyzer)

#### 功能概述

基于色度图和隐马尔可夫模型的和弦识别系统，能够识别 24 种大小调三和弦。

#### 数学原理

**色度特征提取**：

1. **STFT**: 短时傅里叶变换

   ```
   X(k,n) = Σ x(m)w(n-m)e^(-j2πkm/N)
   ```

2. **色度映射**: 将频率映射到 12 个半音类别
   ```
   C(p,n) = Σ |X(k,n)|² * M(k,p)
   ```

**谐波模板生成**：

- 基于泛音序列的和弦模板
- 谐波衰减参数 a 控制泛音强度
- 大三和弦：根音 + 大三度 + 五度
- 小三和弦：根音 + 小三度 + 五度

**HMM 平滑**：

- 状态序列：24 种和弦类型
- 观测序列：色度相似度
- Viterbi 算法解码最优和弦序列

#### 使用示例

```python
# 和弦分析配置
chord_config = {
    "enabled": True,
    "template": {
        "harmonic_decay": 0.9  # 谐波衰减系数
    },
    "hmm": {
        "enabled": True,
        "transition_probability": 0.5  # 状态转移概率
    }
}

analyzer = ChordAnalyzer(audio_path, config)
results = analyzer.run()

# 分析结果包含：
# - chord_sequence: 检测到的和弦序列
# - chord_probabilities: 各时刻的和弦概率
# - chord_statistics: 和弦统计信息
```

### 3. 节奏分析器 (TempoAnalyzer)

#### 功能概述

通过新颖性检测和节拍图分析，提取音频的节奏特征。

#### 数学原理

**新颖性检测**：

1. **频谱通量**:

   ```
   SF(n) = Σ max(0, |X(k,n)| - |X(k,n-1)|)
   ```

2. **复域新颖性**:
   结合幅度和相位信息的综合新颖性测量

**节拍图分析**：

- **傅里叶节拍图**: 对新颖性函数进行短时傅里叶变换
- **自相关节拍图**: 基于自相关的周期性检测
- **PLP (主导局部脉冲)**: 检测主要的节拍模式

#### 使用示例

```python
tempo_config = {
    "enabled": True,
    "n_fft": 1024,
    "hop_length": 256,
    "gamma_spectral": 100.0,
    "tempogram_window_length": 500,
    "tempo_min": 30,
    "tempo_max": 600
}

analyzer = TempoAnalyzer(audio_path, config)
results = analyzer.run()

# 结果包含新颖性曲线和节拍图数据
```

### 4. Tonnetz 分析器 (TonnetzAnalyzer)

#### 功能概述

基于音调网络(Tonnetz)的和声分析，提供 Neo-Riemannian 音乐理论的计算实现。

#### 数学原理

**Tonnetz 坐标系**：

- 二维晶格结构
- x 轴：五度关系 (frequency ratio 3:2)
- y 轴：大三度关系 (frequency ratio 5:4)

**和声度量**：

- **重心**: 和声活动的中心位置
- **路径长度**: 和声进行的复杂度
- **PLR 变换**: Parallel, Leading-tone, Relative 变换频率

#### 使用示例

```python
analyzer = TonnetzAnalyzer(audio_path, config)
results = analyzer.run()

# 包含和声轨迹、重心、稳定性等指标
```

### 5. 音乐分析器 (MusicalAnalyzer)

#### 功能概述

提取基础音乐特征，包括调性、节拍和音符起始点。

#### 主要功能

- **调性识别**: 基于 Krumhansl-Schmuckler 算法
- **节拍追踪**: 动态规划节拍跟踪
- **起始点检测**: 基于频谱新颖性的音符起始检测

### 6. 不谐和度分析器 (DissonanceAnalyzer)

#### 功能概述

计算感知不谐和度，基于 Plomp-Levelt 模型。

#### 数学原理

**不谐和度函数**：

```
D(f1,f2) = exp(-σ * |f1-f2|/min(f1,f2)) * sin(π * |f1-f2|/fpeak)²
```

其中 σ 和 fpeak 是模型参数。

### 7. 智能分类器

#### YamNet 分析器

- 基于 Google 的 YamNet 模型
- 可识别 521 种音频事件类别
- 提供置信度分数和嵌入向量

#### BirdNet 分析器

- 专门用于鸟类声音识别
- 基于 Cornell Lab 的 BirdNet 模型
- 支持物种级别的识别

---

## 配置参数详解

### 全局配置 (global)

```json
{
  "global": {
    "device": "cpu", // 计算设备：cpu或cuda
    "gain": 1.0, // 增益系数
    "vadc": 5.0, // ADC电压参考
    "sensitivity": -35.0, // 麦克风灵敏度(dB)
    "lat": 31.0, // 地理纬度
    "lon": 121.0, // 地理经度
    "batch_size": 2, // 批处理大小
    "batch_output_format": "pkl", // 批处理文件格式：pkl或xlsx
    "denoising": {
      "enabled": false // 是否启用降噪 (v1.0.3: 已禁用)
    }
  }
}
```

> [!CAUTION] > **v1.0.3 去噪已禁用**: 原 `denoise_audio` 实现使用功率谱 + ISTFT（无相位），数学上不成立。启用会抛出 `RuntimeError`。

### 声学分析配置详解

```json
{
  "acoustic": {
    "enabled": true,
    "include_per_bin_indices": true, // 是否包含频段索引
    "temporal": {
      "db_threshold": 3, // 声压级阈值(dB)
      "reject_duration": 0.01 // 拒绝的最短时长(s)
    },
    "spectrogram": {
      "window": "hann", // 窗函数类型
      "nperseg": 1024, // 窗长度
      "noverlap_ratio": 0.5 // 重叠比例
    },
    "frequency_limits": {
      "low": [0, 1500], // 低频段范围(Hz)
      "mid": [1500, 8000], // 中频段范围(Hz)
      "high": [8000, 20000] // 高频段范围(Hz)
    },
    "mask": {
      "param1": 6, // 掩蔽参数1
      "param2": 0.5 // 掩蔽参数2
    },
    "r_compatible": "soundecology", // R兼容模式
    "verbose": false // 详细输出
  }
}
```

### 和弦分析配置详解

```json
{
  "chord": {
    "enabled": true,
    "filtering": {
      "enabled": false, // 是否启用滤波
      "highpass_cutoff": 100, // 高通截止频率
      "lowpass_cutoff": 10000, // 低通截止频率
      "filter_order": 4 // 滤波器阶数
    },
    "tuning": {
      "reference_frequency": 440.0 // 参考频率A4(Hz)
    },
    "template": {
      "harmonic_decay": 0.9, // 谐波衰减系数
      "include_nonchord": false // 是否包含非和弦模板
    },
    "hmm": {
      "enabled": true, // 是否启用HMM平滑
      "self_transition_prob": 0.99, // 自保持概率 (v1.0.3修正)
      "observation_method": "softmax", // 观测概率计算方法
      "observation_temperature": 1.0, // Softmax温度参数
      "initial_distribution": "uniform" // 初始状态分布
    },
    "compute_fourier_balance": false // Fourier balance可选 (v1.0.2+)
  }
}
```

> [!WARNING] > **v1.0.3 关键变更**:
>
> - `transition_probability` 已更名为 `self_transition_prob`（自保持概率）
> - 默认值从 0.5 改为 0.99（防止过度状态跳跃）
> - 低于 0.8 的值会触发错误

---

## 高级使用技巧

### 1. 自定义分析流水线

```python
from tethys_system.analyzer.base import BaseAnalyzer

class CustomAnalyzer(BaseAnalyzer):
    def run(self):
        # 加载音频
        waveform, sr = self.load_audio()

        # 自定义分析逻辑
        result = your_custom_analysis(waveform, sr)

        # 返回DataFrame格式结果
        return pd.DataFrame(result)

# 注册到系统
from tethys_system.pipeline.orchestrator import Orchestrator
Orchestrator.register_analyzer('custom', CustomAnalyzer)
```

### 2. 结果后处理

```python
import pandas as pd

# 读取分析结果
results = pd.read_pickle("output/master_analysis_results.pkl")

# 按文件名分组分析
grouped = results.groupby('filename')

# 计算统计指标
stats = grouped.agg({
    'ACI': ['mean', 'std'],
    'NDSI': ['mean', 'std'],
    'Hf': ['mean', 'std']
})

# 导出统计报告
stats.to_excel("statistical_summary.xlsx")
```

### 3. 可视化结果

```python
from tethys_system.utils.visualization import plot_tempogram_and_novelty
import matplotlib.pyplot as plt

# 提取tempo分析结果中的数组数据
tempo_data = results['novelty_curve_spectral'].iloc[0]
tempogram = results['tempogram'].iloc[0]

# 生成可视化
plot_tempogram_and_novelty(
    novelty_curve=tempo_data,
    fs_novelty=100,
    tempogram=tempogram,
    title="音频节奏分析",
    output_path="rhythm_analysis.png"
)
```

### 4. 批处理结果合并

```python
from pathlib import Path
import pandas as pd

# 合并多个批处理结果
intermediate_dir = Path("output/intermediate")
batch_files = list(intermediate_dir.glob("batch_*.pkl"))

all_results = []
for batch_file in batch_files:
    batch_data = pd.read_pickle(batch_file)
    all_results.append(batch_data)

# 合并所有结果
combined_results = pd.concat(all_results, ignore_index=True)

# 保存最终结果
combined_results.to_pickle("final_combined_results.pkl")
combined_results.to_excel("final_combined_results.xlsx", index=False)
```

### 5. 性能优化建议

#### 内存优化

```python
# 对于大型数据集，使用生成器减少内存占用
def process_large_dataset(file_list, batch_size=10):
    for i in range(0, len(file_list), batch_size):
        batch = file_list[i:i+batch_size]
        yield process_batch(batch)

# 及时清理中间结果
import gc
results = analyzer.run()
# 处理结果...
del results
gc.collect()
```

#### 并行处理

```python
# 使用多进程加速处理（注意：需要修改代码支持）
from multiprocessing import Pool

def process_single_file(args):
    audio_path, config = args
    analyzer = AcousticAnalyzer(audio_path, config)
    return analyzer.run()

# 并行处理多个文件
with Pool(processes=4) as pool:
    args_list = [(path, config) for path in audio_files]
    results = pool.map(process_single_file, args_list)
```

---

## 故障排除

### 常见问题及解决方案

#### 1. 依赖包安装问题

**问题**: `pip install` 失败

```bash
ERROR: Failed building wheel for package_name
```

**解决方案**:

```bash
# 更新pip和setuptools
pip install --upgrade pip setuptools wheel

# 安装编译工具（Windows）
pip install Cython numpy==1.23.5

# 逐个安装有问题的包
pip install package_name --no-cache-dir
```

#### 2. 音频文件加载错误

**问题**: `librosa.load()` 失败

```
LibrosaError: audioread is required to load non-wav files
```

**解决方案**:

```bash
# 安装额外的音频解码器
pip install audioread[allaudio]
# 或者
conda install ffmpeg
```

#### 3. 内存不足错误

**问题**: 处理大文件时内存溢出

```
MemoryError: Unable to allocate array
```

**解决方案**:

- 减小 batch_size 配置
- 减小 FFT 窗口大小
- 分段处理长音频文件

```python
# 分段处理示例
def process_long_audio(audio_path, segment_length=30):
    y, sr = librosa.load(audio_path, sr=None)
    duration = len(y) / sr

    results = []
    for start in range(0, int(duration), segment_length):
        end = min(start + segment_length, duration)
        segment = y[int(start*sr):int(end*sr)]

        # 处理片段
        result = process_segment(segment, sr)
        results.append(result)

    return results
```

#### 4. 配置文件错误

**问题**: JSON 格式错误或参数不正确

**解决方案**:

```python
import json
from jsonschema import validate

# 验证配置文件格式
def validate_config(config_path):
    with open(config_path, 'r') as f:
        config = json.load(f)

    # 检查必需字段
    required_fields = ['input', 'global', 'analyzer']
    for field in required_fields:
        if field not in config:
            raise ValueError(f"Missing required field: {field}")

    return config
```

#### 5. 模型加载问题

**问题**: BirdNet 或 YamNet 模型加载失败

**解决方案**:

```python
# 检查模型文件完整性
import os
from pathlib import Path

def check_model_files():
    # BirdNet模型检查
    birdnet_path = Path("~/.birdnet/").expanduser()
    if not birdnet_path.exists():
        print("BirdNet models not found. Running first-time setup...")
        # 首次运行会自动下载

    # YamNet检查
    yamnet_path = Path("models/yamnet.tflite")
    if not yamnet_path.exists():
        print("YamNet model not found. Please download manually.")
```

### 性能诊断

#### 分析运行时间

```python
import time
import cProfile

def profile_analysis():
    start_time = time.time()

    # 运行分析
    profiler = cProfile.Profile()
    profiler.enable()

    results = analyzer.run()

    profiler.disable()
    profiler.print_stats(sort='cumulative')

    elapsed = time.time() - start_time
    print(f"Total execution time: {elapsed:.2f} seconds")
```

#### 内存使用监控

```python
import psutil
import os

def monitor_memory():
    process = psutil.Process(os.getpid())
    memory_info = process.memory_info()
    print(f"RSS: {memory_info.rss / 1024 / 1024:.2f} MB")
    print(f"VMS: {memory_info.vms / 1024 / 1024:.2f} MB")
```

---

## 扩展开发

### 添加新的分析器

1. **继承 BaseAnalyzer 类**:

```python
from tethys_system.analyzer.base import BaseAnalyzer

class NewAnalyzer(BaseAnalyzer):
    def run(self):
        # 实现分析逻辑
        pass
```

2. **注册到系统**:

```python
# 在orchestrator.py中添加
from tethys_system.analyzer.new_analyzer import NewAnalyzer

def _get_enabled_analyzers(self):
    # 添加新分析器的启用检查
    if (hasattr(self.config, 'analyzer') and
        hasattr(self.config.analyzer, 'new_analyzer') and
        self.config.analyzer.new_analyzer.enabled):
        analyzers.append(NewAnalyzer)
```

3. **更新配置文件**:

```json
{
  "analyzer": {
    "new_analyzer": {
      "enabled": true,
      "parameter1": "value1"
    }
  }
}
```

### 自定义可视化

```python
import matplotlib.pyplot as plt
import numpy as np

def custom_visualization(results, output_path):
    fig, axes = plt.subplots(2, 2, figsize=(12, 10))

    # 绘制ACI时间序列
    axes[0,0].plot(results['ACI'])
    axes[0,0].set_title('ACI Time Series')

    # 绘制NDSI分布
    axes[0,1].hist(results['NDSI'], bins=30)
    axes[0,1].set_title('NDSI Distribution')

    # 绘制频率vs复杂度散点图
    axes[1,0].scatter(results['MEANf'], results['ACI'])
    axes[1,0].set_xlabel('Mean Frequency')
    axes[1,0].set_ylabel('ACI')

    # 绘制和弦进行
    if 'chord_sequence' in results.columns:
        chord_data = results['chord_sequence'].iloc[0]
        axes[1,1].plot(chord_data)
        axes[1,1].set_title('Chord Progression')

    plt.tight_layout()
    plt.savefig(output_path, dpi=300, bbox_inches='tight')
    plt.close()
```

---

## 研究应用案例

### 案例 1：城市噪音对鸟类行为的影响

```python
# 比较城市和自然环境的声学指标
urban_results = pd.read_pickle("urban_soundscapes.pkl")
natural_results = pd.read_pickle("natural_soundscapes.pkl")

# 统计分析
from scipy import stats

# 比较ACI值差异
urban_aci = urban_results['ACI']
natural_aci = natural_results['ACI']

t_stat, p_value = stats.ttest_ind(urban_aci, natural_aci)
print(f"ACI差异检验: t={t_stat:.3f}, p={p_value:.6f}")

# 比较NDSI分布
plt.figure(figsize=(10, 6))
plt.hist(urban_aci, alpha=0.7, label='Urban', bins=30)
plt.hist(natural_aci, alpha=0.7, label='Natural', bins=30)
plt.xlabel('ACI')
plt.ylabel('Frequency')
plt.legend()
plt.title('Urban vs Natural Acoustic Complexity')
plt.show()
```

### 案例 2：季节性变化分析

```python
# 按月份分组分析
results['month'] = pd.to_datetime(results['timestamp']).dt.month

monthly_stats = results.groupby('month').agg({
    'ACI': ['mean', 'std'],
    'NDSI': ['mean', 'std'],
    'bird_detection_count': 'sum'
})

# 绘制季节变化图
fig, axes = plt.subplots(1, 3, figsize=(15, 5))

months = range(1, 13)
axes[0].plot(months, monthly_stats['ACI']['mean'])
axes[0].set_title('Monthly ACI Variation')
axes[0].set_xlabel('Month')

axes[1].plot(months, monthly_stats['NDSI']['mean'])
axes[1].set_title('Monthly NDSI Variation')
axes[1].set_xlabel('Month')

axes[2].bar(months, monthly_stats['bird_detection_count']['sum'])
axes[2].set_title('Monthly Bird Detections')
axes[2].set_xlabel('Month')

plt.tight_layout()
plt.show()
```

---

## 总结

Tethys Soundscape Analysis System 提供了一个强大且灵活的音景分析平台。通过本指南，用户可以：

1. **快速上手**: 使用预配置的分析流水线
2. **深度定制**: 根据研究需求调整参数
3. **扩展功能**: 开发自定义分析器和可视化工具
4. **科学研究**: 应用于生态声学和音乐信息检索研究

系统的模块化设计确保了良好的可维护性和扩展性，为声景生态学研究提供了坚实的技术支撑。

更多技术支持和功能更新，请参考项目文档和源代码。
