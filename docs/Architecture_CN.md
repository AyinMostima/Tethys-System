# 系统架构文档

## 目录

1. [项目概述](#项目概述)
2. [技术栈](#技术栈)
3. [目录结构](#目录结构)
4. [核心模块 -- tethys_system](#核心模块----tethys_system)
5. [REST / WebSocket API -- tethys_api](#rest--websocket-api----tethys_api)
6. [桌面前端 -- tethys_desktop](#桌面前端----tethys_desktop)
7. [数据流架构](#数据流架构)
8. [检查点系统](#检查点系统)
9. [设计模式](#设计模式)
10. [测试套件](#测试套件)
11. [扩展开发](#扩展开发)

---

## 项目概述

**Tethys** 是专为生态声学和声景生态学研究设计的专业级声景分析系统。它将先进的声学指标、机器学习分类、谐波-时序分析、微音程/替代调律支持、分段间隔指标和全面的敏感性测试集成到一个统一平台中。

### 核心特性

- **多维度分析** -- 集成声学指标、MIR 特征、H-T 指标、ML 分类器
- **广义 Fourier Balance** -- F(N, b) 支持任意色彩宇宙 (12-TET, 24-TET, 纯律, 毕达哥拉斯律)
- **质量门控** -- THP/TMI 双输出，含频谱平坦度和 top-K 质量门控
- **批处理** -- 大规模音频文件处理，支持检查点和可恢复运行
- **分段指标** -- 一次通过的整段录音 + 逐段负载，可配置分段方式
- **敏感性分析** -- Grid、Bayesian (Optuna)、Morris、Sobol 和基于 ML 的敏感性方法
- **共线性审计** -- H-T 正交性验证，含偏相关和 VIF
- **可重复性** -- Run ID、配置哈希、代码版本、环境快照
- **桌面 GUI** -- Vue 3 + pywebview 桌面应用，实时 WebSocket 进度
- **REST API** -- FastAPI 后端，含项目/站点管理、批处理分析和配置服务

---

## 技术栈

| 层       | 技术                                      |
| -------- | ----------------------------------------- |
| 语言     | Python 3.9+                               |
| 音频     | librosa, soundfile                        |
| 声学     | scikit-maad (MAAD indices)                |
| ML 模型  | TFLite (BirdNET, YAMNet)                  |
| 数据     | pandas, numpy, openpyxl                   |
| 敏感性   | SALib (Sobol/Morris), Optuna (Bayesian)   |
| 后端 API | FastAPI, Uvicorn, WebSocket               |
| 前端     | Vue 3, TypeScript, Vite, Pinia, pywebview |
| 测试     | pytest, pytest-cov                        |
| 构建     | setuptools (editable install), npm        |

---

## 目录结构

```
tethys-dynamics/
+-- tethys_system/                     # 核心 Python 包 (可安装)
|   +-- __init__.py
|   +-- __main__.py                    # CLI 入口 (run / sensitivity)
|   +-- analyzer/                      # 分析器模块
|   |   +-- base.py                   # BaseAnalyzer 抽象类
|   |   +-- acoustic.py              # MAAD 声学指标 (ACI, NDSI, ADI, ...)
|   |   +-- birdnet.py               # BirdNET 鸟类物种识别
|   |   +-- yamnet.py                # YAMNet 521 类音频分类
|   |   +-- chord.py                 # HMM 和弦识别
|   |   +-- tempo.py                 # 节拍图和节奏特征
|   |   +-- musical.py               # MIR 特征
|   |   +-- dissonance.py            # Plomp-Levelt 不谐和度
|   |   +-- tonnetz.py               # Neo-Riemannian Tonnetz
|   |   +-- harmonic_topology_analyzer.py  # H 指标 (Fourier Balance)
|   |   +-- eventfulness_analyzer.py       # T 指标 (事件密度)
|   |   +-- fourier_balance.py       # 独立 Fourier Balance 分析器
|   |   +-- segmented.py            # 分段间隔分析器
|   |   +-- __init__.py
|   +-- core/                          # 可复用计算后端
|   |   +-- fourier_balance.py       # Lewin-Quinn F(N,b) 标量力计算
|   |   +-- temporal_event.py        # 频谱通量新颖性、峰值检测
|   |   +-- chroma_backend.py        # 统一 chroma 计算 (librosa)
|   |   +-- pcset_backend.py         # STFT -> 音高类集合转换
|   |   +-- hmm_utils.py            # Viterbi HMM 解码
|   |   +-- pcen.py                  # 逐通道能量归一化 (PCEN)
|   |   +-- tuning_systems.py        # 替代调律 (等律/纯律/毕达哥拉斯律)
|   |   +-- denoise.py               # (v1.0.3 已禁用) 频谱减法
|   |   +-- __init__.py
|   +-- constants/                     # 常量定义 (SSOT)
|   |   +-- fourier_balances.py      # FourierBalanceMeta, b=1..6 元数据
|   |   +-- __init__.py
|   +-- analysis/                      # 敏感性和统计分析
|   |   +-- sensitivity_runner.py    # Grid/Bayesian 敏感性编排
|   |   +-- global_sensitivity.py    # Sobol / Morris 全局敏感性
|   |   +-- bayesian_sensitivity.py  # 基于 Optuna 的贝叶斯优化
|   |   +-- ml_sensitivity.py        # 基于 ML 的敏感性分析
|   |   +-- sensitivity_computer.py  # 核心敏感性计算
|   |   +-- sensitivity_validator.py # 敏感性结果验证
|   |   +-- sensitivity_rating.py    # 稳定性评级引擎
|   |   +-- sensitivity_viz.py       # 敏感性可视化
|   |   +-- sensitivity_report.py    # 出版级报告生成
|   |   +-- sensitivity_dashboard.py # 交互式仪表盘 (matplotlib)
|   |   +-- collinearity_audit.py    # H-T 正交性, VIF, 偏相关
|   |   +-- index_registry.py        # 声学指标类别注册表
|   |   +-- parameter_registry.py    # 参数规范注册表
|   |   +-- time_series_utils.py     # 时间序列分析工具
|   |   +-- __init__.py
|   +-- pipeline/                      # 批处理编排
|   |   +-- orchestrator.py          # 主 Orchestrator 类 (1400+ 行)
|   |   +-- __init__.py
|   +-- postprocess/                   # 后处理辅助
|   |   +-- segment_background_bird.py  # BirdNET 驱动的时序分段
|   |   +-- __init__.py
|   +-- utils/                         # 共享工具
|       +-- config.py                # ConfigManager (单例), get_config, set_config_path
|       +-- config_schema.py         # 类型化配置 dataclass (TethysConfig, 24 个类)
|       +-- config_validate.py       # 配置验证和自动迁移
|       +-- checkpoint.py            # CheckpointManager, SensitivityCheckpointManager
|       +-- audio.py                 # load_audio (归一化标志, 可选降噪)
|       +-- analyzer_runner.py       # AnalyzerRunner, ANALYZER_MAP, run_single_analyzer
|       +-- aggregator.py            # Aggregator, ResultAggregator
|       +-- merger.py                # Merger (批次 -> 主结果)
|       +-- baseline_validator.py    # 严格基准验证 (危险参数)
|       +-- env_snapshot.py          # Python/OS/依赖版本捕获
|       +-- repro.py                 # 全局种子和可重复性
|       +-- run_meta.py              # Run ID, 配置哈希, 代码版本
|       +-- traceability.py          # DataFrame 可追溯元数据
|       +-- logger.py                # 集中日志 (setup_logger)
|       +-- data_parser.py           # 数据解析工具
|       +-- downloader.py            # Xeno-Canto 下载工具
|       +-- fourier_analysis.py      # Fourier 分析可视化辅助
|       +-- tonnetz_visualization.py # Tonnetz 可视化辅助
|       +-- visualization.py         # 通用可视化 (节拍图, PLP)
|       +-- __init__.py
+-- tethys_api/                        # FastAPI 后端
|   +-- main.py                      # App 工厂, Uvicorn 入口
|   +-- __main__.py                  # python -m tethys_api
|   +-- models/                      # Pydantic 数据模型
|   +-- routers/                     # API 路由处理
|   +-- services/                    # 业务逻辑层
|   +-- scripts/
+-- tethys_desktop/                    # Vue 3 桌面 UI
+-- tests/                             # pytest 测试套件 (41 文件)
+-- examples/                          # 演示脚本和样本数据
+-- defaultconfig/                     # 14 个研究就绪预设配置
+-- docs/                              # 项目文档
+-- tools/                             # 辅助工具
+-- scripts/                           # 辅助脚本
+-- launcher.py                        # 桌面应用启动器 (pywebview)
+-- tethys.bat                         # Windows 启动脚本
+-- setup.bat                          # Windows 交互安装器
+-- setup.py                           # 打包元数据 (setuptools)
+-- requirements.txt                   # Python 依赖
+-- pytest.ini                         # 测试配置
+-- README.md                          # 项目自述
```

---

## 核心模块 -- tethys_system

### 1. 分析器模块 (`tethys_system/analyzer/`)

所有分析器继承自 `BaseAnalyzer`：

```python
class BaseAnalyzer(ABC):
    def __init__(self, audio_path: str, config: Any):
        self.audio_path = audio_path
        self.config = config

    @abstractmethod
    def run(self) -> pd.DataFrame:
        """Execute analysis, return DataFrame."""
        pass
```

#### 分析器清单

| 分析器                     | 配置键              | 输出类型        | 说明                                     |
| -------------------------- | ------------------- | --------------- | ---------------------------------------- |
| `AcousticAnalyzer`         | `acoustic`          | DataFrame/Tuple | MAAD 声学指标 (ACI, NDSI, ADI 等)        |
| `BirdNetAnalyzer`          | `birdnet`           | DataFrame       | BirdNET 鸟类识别 (3000+ 种)              |
| `YamNetAnalyzer`           | `yamnet`            | DataFrame       | YAMNet 521 类 AudioSet 分类              |
| `ChordAnalyzer`            | `chord`             | DataFrame       | HMM 和弦识别 + Viterbi 平滑              |
| `TempoAnalyzer`            | `tempo`             | DataFrame       | 节拍图、PLP 和节奏特征                   |
| `MusicalAnalyzer`          | `musical`           | DataFrame       | 调性检测、起始点统计、MIR 特征           |
| `DissonanceAnalyzer`       | `dissonance`        | DataFrame       | Plomp-Levelt 感官不谐和度                |
| `TonnetzAnalyzer`          | `tonnetz`           | DataFrame       | Neo-Riemannian Tonnetz 空间特征          |
| `HarmonicTopologyAnalyzer` | `harmonic_topology` | DataFrame       | H 指标 (Fourier Balance F(N,b), THP/TMI) |
| `EventfulnessAnalyzer`     | `eventfulness`      | DataFrame       | T 指标 (事件密度, 新颖性能量)            |
| `FourierBalanceAnalyzer`   | (独立)              | DataFrame       | 独立 Fourier Balance 分析                |
| `SegmentedAnalyzer`        | `segmented`         | DataFrame       | 整段录音 + 逐段间隔指标                  |

### 2. 核心计算模块 (`tethys_system/core/`)

分析器调用的底层计算逻辑，独立于库且可单元测试。

| 模块                 | 关键函数                                                                                          | 说明                                      |
| -------------------- | ------------------------------------------------------------------------------------------------- | ----------------------------------------- |
| `fourier_balance.py` | `scalar_forces()`, `scalar_forces_general()`, `compute_h_metrics()`, `compute_h_metrics_robust()` | Lewin-Quinn F(N,b) 力计算，支持任意 N-TET |
| `temporal_event.py`  | `spectral_flux_novelty()`, `pick_peaks()`, `event_density()`                                      | 频谱通量起始/新颖性检测                   |
| `chroma_backend.py`  | `compute_chroma_unified()`                                                                        | 通过 librosa 的统一 chroma 计算           |
| `pcset_backend.py`   | `stft_power()`, `normalize_pc_vector()`                                                           | STFT 功率谱图, PC-set 聚合                |
| `hmm_utils.py`       | `viterbi_decode()`, `softmax_stable()`                                                            | Viterbi HMM 解码, 数值稳定 softmax        |
| `pcen.py`            | `apply_pcen()`                                                                                    | 逐通道能量归一化 (PCEN)                   |
| `tuning_systems.py`  | `TuningSystem`, `EqualTemperament`, `JustIntonation`, `PythagoreanTuning`                         | 替代调律系统支持                          |

#### 广义 F(N,b) 架构

Fourier Balance 引擎支持任意色彩宇宙：

```
scalar_forces(pc_vector_12)          # 经典 12-TET F(12,b)
scalar_forces_general(pc_vector_N, N) # 广义 F(N,b) 用于任意 N
scalar_forces_general_time_series(chroma_matrix, N, balances) # 逐帧
```

- `N=12` (默认): 标准 12-TET; CCI/SDI/H_delta 指标启用
- `N=24`: 四分音系统; 仅输出原始/归一化力
- 调律系统: `equal_temperament`, `just_intonation`, `pythagorean`

### 3. 常量 (`tethys_system/constants/`)

| 模块                  | 关键导出                                                           | 说明                                            |
| --------------------- | ------------------------------------------------------------------ | ----------------------------------------------- |
| `fourier_balances.py` | `FourierBalanceMeta`, `FOURIER_BALANCES`, `PRIMARY_CONSONANCE_B=5` | b=1..6 元数据、理论最大值、原型集合的唯一真实源 |

### 4. 敏感性分析模块 (`tethys_system/analysis/`)

多层敏感性分析架构：

```
                    +----------------------------------+
                    |  sensitivity_runner.py             |
                    |  (Grid / Bayesian / T-threshold)   |
                    +----------+-----------+------------+
                               |           |
                    +----------v--+  +-----v----------+
                    |  Global SA   |  |  Collinearity  |
                    | Sobol/Morris |  |  H-T Audit     |
                    +----------+--+  +-----+----------+
                               |           |
              +----------------v-----------v--------------+
              |  Support Layer                             |
              |  index_registry, parameter_registry,       |
              |  sensitivity_computer, sensitivity_rating,  |
              |  sensitivity_validator, ml_sensitivity       |
              +----------------+---------------------------+
                               |
              +----------------v---------------------------+
              |  Output Layer                              |
              |  sensitivity_viz, sensitivity_report,       |
              |  sensitivity_dashboard                      |
              +--------------------------------------------+
```

### 5. 管道模块 (`tethys_system/pipeline/`)

`Orchestrator` 类 (1400+ 行) 处理完整批处理：

```python
class Orchestrator:
    def __init__(self, input_dir, output_dir, checkpoint_path=None):
        # Initializes config, checkpoint managers, analyzer list, run metadata
        ...

    def run(self) -> pd.DataFrame:
        """
        Full pipeline:
        1. Scan audio files
        2. Filter processed files via checkpoint
        3. Process in batches
        4. Save intermediate results (batch_N_results.pkl/xlsx)
        5. Aggregate final -> master_analysis_results.xlsx/.pkl
        """
```

关键方法：

| 方法                               | 说明                             |
| ---------------------------------- | -------------------------------- |
| `run()`                            | 完整管道执行                     |
| `_get_enabled_analyzers()`         | 配置驱动的分析器实例化           |
| `_process_file()`                  | 单文件 -> 所有启用的分析器       |
| `_process_batch()`                 | 文件批次 -> 中间结果             |
| `_aggregate_results()`             | 合并所有批次 -> 主 DataFrame     |
| `_export_dataframe_xlsx_full()`    | 多工作表 Excel 导出 (含分段数据) |
| `_validate_checkpoint_integrity()` | 交叉验证检查点 vs 实际文件       |
| `get_run_info()`                   | 返回 run_id, config_hash 等      |

输出目录结构：

```
output/
+-- <project>/<site>/runs/<timestamp>/
    +-- intermediate/
    |   +-- batch_1_results.pkl
    |   +-- batch_2_results.pkl
    +-- master_analysis_results.xlsx   # 多工作表工作簿
    +-- master_analysis_results.pkl    # Pickle
    +-- tethys_checkpoint.json
    +-- tethys_batch_state.json
    +-- run_env.json                   # 环境快照
    +-- config_archive/
        +-- config_used.json           # 归档配置
```

### 6. 后处理 (`tethys_system/postprocess/`)

| 模块                         | 说明                                                      |
| ---------------------------- | --------------------------------------------------------- |
| `segment_background_bird.py` | BirdNET 驱动的时序分段后端; 为 SegmentedAnalyzer 生成间隔 |

### 7. 工具模块 (`tethys_system/utils/`)

| 模块                    | 关键导出                                                              | 说明                      |
| ----------------------- | --------------------------------------------------------------------- | ------------------------- |
| `config.py`             | `ConfigManager`, `get_config()`, `set_config_path()`, `ConfigBuilder` | 配置加载、管理、预设      |
| `config_schema.py`      | `TethysConfig` + 24 个 dataclass                                      | 类型化配置模式            |
| `config_validate.py`    | `validate_config()`                                                   | 配置验证和自动迁移        |
| `checkpoint.py`         | `CheckpointManager`, `SensitivityCheckpointManager`                   | 检查点持久化和恢复        |
| `audio.py`              | `load_audio()`                                                        | 音频加载 (含归一化和降噪) |
| `analyzer_runner.py`    | `AnalyzerRunner`, `ANALYZER_MAP`                                      | 单文件分析器执行          |
| `aggregator.py`         | `Aggregator`, `ResultAggregator`                                      | 跨分析器结果聚合          |
| `merger.py`             | `Merger`                                                              | 批次合并为主 DataFrame    |
| `baseline_validator.py` | 基准参数验证                                                          | 严格模式: 阻止危险参数    |
| `env_snapshot.py`       | 环境捕获                                                              | Python 版本, OS, 依赖版本 |
| `traceability.py`       | `get_traceability_metadata()`, `add_traceability_to_df()`             | DataFrame 可追溯列        |

---

## REST / WebSocket API -- tethys_api

`tethys_api/` 包为桌面应用提供 FastAPI 后端。

### 关键 API 端点

| 方法 | 路径              | 说明                   |
| ---- | ----------------- | ---------------------- |
| POST | `/api/analysis`   | 启动音频目录分析       |
| POST | `/api/batch`      | 批处理操作             |
| GET  | `/api/config`     | 获取当前配置           |
| POST | `/api/config`     | 更新配置               |
| GET  | `/api/filesystem` | 浏览本地文件系统       |
| GET  | `/api/preview`    | 预览音频文件元数据     |
| CRUD | `/api/projects`   | 项目管理               |
| CRUD | `/api/sites`      | 项目内站点管理         |
| GET  | `/api/system`     | 健康检查、版本信息     |
| WS   | `/ws`             | WebSocket 实时进度推送 |

---

## 桌面前端 -- tethys_desktop

| 项目     | 细节                                   |
| -------- | -------------------------------------- |
| 框架     | Vue 3 + TypeScript + Vite              |
| 状态管理 | Pinia stores                           |
| UI 组件  | 自定义 Vue 组件                        |
| 窗口     | pywebview 原生窗口                     |
| 入口     | `launcher.py` -> API + Frontend 服务器 |

---

## 数据流架构

```mermaid
graph TD
    A[Audio Files] --> B[Audio Loader<br>utils/audio.py]
    B --> C{Denoising?}
    C -->|disabled| D[Raw Audio + SR]
    C -->|enabled| E["RuntimeError (v1.0.3)"]
    D --> F[Orchestrator<br>pipeline/orchestrator.py]

    F --> G1[AcousticAnalyzer]
    F --> G2[ChordAnalyzer]
    F --> G3[HarmonicTopologyAnalyzer]
    F --> G4[EventfulnessAnalyzer]
    F --> G5[BirdNetAnalyzer]
    F --> G6[YamNetAnalyzer]
    F --> G7[SegmentedAnalyzer]

    G3 --> H1[core/fourier_balance.py<br>F_N_b scalar forces]
    G3 --> H2[core/tuning_systems.py<br>Equal/Just/Pythagorean]
    G4 --> H4[core/temporal_event.py<br>novelty + peaks]
    G2 --> H5[core/hmm_utils.py<br>Viterbi HMM]

    G1 --> I[Result Aggregator]
    G2 --> I
    G3 --> I
    G4 --> I
    G5 --> I
    G6 --> I
    G7 --> I

    I --> J[Batch Manager]
    J --> K[Checkpoint Manager]
    K --> L[Intermediate Results<br>batch_N_results.pkl/xlsx]
    L --> M[Merger]
    M --> N[master_analysis_results.xlsx]
```

---

## 检查点系统

### 检查点文件模式

```json
{
  "version": 2,
  "processed_files": ["site1/file1.wav", "site1/file2.wav"],
  "batch_state": {
    "last_batch_num": 3,
    "batch_files": {
      "1": ["file1.wav", "file2.wav"],
      "2": ["file3.wav", "file4.wav"]
    },
    "completed_batches": [1, 2]
  }
}
```

### 检查点文件

| 文件                       | 用途                           |
| -------------------------- | ------------------------------ |
| `tethys_checkpoint.json`   | 主检查点 (已处理文件 + 批状态) |
| `tethys_batch_state.json`  | 批状态的兼容性镜像             |
| `tethys_failed_files.json` | 失败文件追踪                   |

### 恢复行为

1. 启动时，`CheckpointManager` 加载现有检查点
2. 已处理文件被跳过
3. 部分完成的批次从头重新处理
4. `_validate_checkpoint_integrity()` 交叉验证检查点 vs 磁盘文件

---

## 设计模式

### 1. Strategy 模式 -- 分析器作为可替换策略

```python
ANALYZER_MAP = {
    'acoustic': AcousticAnalyzer,
    'birdnet': BirdNetAnalyzer,
    'chord': ChordAnalyzer,
    'dissonance': DissonanceAnalyzer,
    'musical': MusicalAnalyzer,
    'tempo': TempoAnalyzer,
    'yamnet': YamNetAnalyzer,
}
```

### 2. Factory 模式 -- 配置驱动实例化

```python
def _get_enabled_analyzers(self):
    enabled = []
    for name, cls in ANALYZER_MAP.items():
        if config.analyzer[name].enabled:
            enabled.append(cls)
    return enabled
```

### 3. Singleton 模式 -- 配置管理器

```python
class ConfigManager:
    _instance = None
    _config = None

    def __new__(cls):
        if cls._instance is None:
            cls._instance = super().__new__(cls)
        return cls._instance
```

### 4. Template Method 模式 -- BaseAnalyzer 处理流程

```python
class BaseAnalyzer(ABC):
    def run(self):
        audio, sr = self.load_audio()
        features = self.extract_features(audio, sr)
        return self.format_output(features)
```

### 5. Deep Merge / Override 模式 -- 分段分析

```python
effective[group] = deep_merge(analyzer[group], analyzer.segmented.metric_overrides[group])
```

### 6. Quality Gating -- THP/TMI 双轨道

```
if spectral_flatness > 0.85 or topK_mass < 0.5:
    reliability_flag = "NOISE_DOMINATED" or "UNRELIABLE"
    THP_score = NaN
else:
    reliability_flag = "RELIABLE"
    THP_score = computed value
```

---

## 测试套件

测试套件包含 **41 个测试文件**，分布在 **7 个目录** (+ 6 个根级测试)：

### tests/analyzer/ (12 文件)

| 测试文件                                 | 测试内容                     |
| ---------------------------------------- | ---------------------------- |
| `test_acoustic.py`                       | 声学分析器输出形状, 静音音频 |
| `test_birdnet.py`                        | BirdNET 基本操作             |
| `test_chord.py`                          | 和弦识别精度                 |
| `test_dissonance.py`                     | 不谐和度分析器               |
| `test_eventfulness_institutionalized.py` | 事件密度分析器契约           |
| `test_fourier_balance.py`                | 独立 Fourier Balance         |
| `test_pitch_profile.py`                  | 音高轮廓测试                 |
| `test_quality_gating.py`                 | THP/TMI 质量门控             |
| `test_segmented.py`                      | 分段分析器契约               |
| `test_tempo.py`                          | 节奏分析器                   |
| `test_tonnetz.py`                        | Tonnetz 分析器               |
| `test_yamnet.py`                         | YAMNet 分析器                |

### tests/core/ (7 文件)

| 测试文件                       | 测试内容               |
| ------------------------------ | ---------------------- |
| `test_chroma_backend.py`       | 统一 chroma 计算       |
| `test_denoise.py`              | 降噪禁用行为           |
| `test_fourier_balance_core.py` | 核心 F(N,b) 标量力计算 |
| `test_l2_normalization.py`     | L2 归一化正确性        |
| `test_pcen.py`                 | PCEN 预处理            |
| `test_pcset_backend.py`        | PC-set 聚合            |
| `test_temporal_event.py`       | 新颖性和峰值检测       |

### tests/analysis/ (4 文件)

| 测试文件                      | 测试内容             |
| ----------------------------- | -------------------- |
| `test_collinearity_audit.py`  | H-T 正交性           |
| `test_sensitivity_modules.py` | 敏感性模块集成       |
| `test_sensitivity_runner.py`  | Grid/Bayesian 敏感性 |
| `test_sensitivity_viz.py`     | 可视化输出           |

### tests/pipeline/ (3 文件)

| 测试文件                  | 测试内容                     |
| ------------------------- | ---------------------------- |
| `test_analyzer_runner.py` | AnalyzerRunner 启用/禁用行为 |
| `test_data_pipeline.py`   | 合并 + 聚合辅助              |
| `test_orchestrator.py`    | 完整管道集成                 |

### tests/utils/ (6 文件)

| 测试文件                        | 测试内容             |
| ------------------------------- | -------------------- |
| `test_audio.py`                 | 音频加载, 归一化标志 |
| `test_checkpoint.py`            | 检查点状态和批编号   |
| `test_checkpoint_robustness.py` | 检查点文件完整性     |
| `test_config.py`                | 配置加载和验证       |
| `test_traceability.py`          | 可追溯性元数据       |
| `test_utils_integration.py`     | 跨工具集成           |

### 其他测试目录

| 目录                 | 文件数 | 说明                        |
| -------------------- | ------ | --------------------------- |
| `tests/postprocess/` | 1      | 分段后端间隔测试            |
| `tests/regression/`  | 1      | Golden-set 回归 (和弦/噪声) |

---

## 扩展开发

### 添加自定义分析器

1. 创建 `tethys_system/analyzer/my_analyzer.py`:

   ```python
   from .base import BaseAnalyzer
   import pandas as pd

   class MyAnalyzer(BaseAnalyzer):
       def run(self) -> pd.DataFrame:
           audio, sr = self.load_audio()
           # Custom analysis logic
           return pd.DataFrame({"my_metric": [result]})
   ```

2. 在 `tethys_system/analyzer/__init__.py` 中注册:

   ```python
   from .my_analyzer import MyAnalyzer
   ```

3. 添加到 `tethys_system/utils/analyzer_runner.py` 的 `ANALYZER_MAP`:

   ```python
   ANALYZER_MAP['my_analyzer'] = MyAnalyzer
   ```

4. 在配置 JSON 中添加 `enabled` 开关:

   ```json
   { "analyzer": { "my_analyzer": { "enabled": true } } }
   ```

5. 在 `config_schema.py` 中添加类型化配置 (可选但推荐)

6. 在 `orchestrator.py` 的 `_get_enabled_analyzers()` 中注册 (用于批处理管道)

### 添加敏感性分析方法

1. 在 `sensitivity_runner.py` 中添加方法分支
2. 实现核心逻辑 (可扩展 `sensitivity_computer.py`)
3. 更新 `parameter_registry.py` 中的参数规范
4. 更新 `config_schema.py` 中的配置模式

### 添加新调律系统

1. 在 `core/tuning_systems.py` 中继承 `TuningSystem`:
   ```python
   class MyTuning(TuningSystem):
       # 实现抽象方法
       pass
   ```
2. 在 `_TUNING_REGISTRY` 中注册
3. 在 `harmonic_topology_analyzer.py` 中添加支持
