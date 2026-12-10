# Tethys System Changelog

## v2.1.0 (2026-12-10) -- Tethys Harmony Studio, Scientific Integrity Audit & Sharded HPC Pipeline

### Tethys Harmony Studio (`tethys_harmony_studio/`)

- **Interactive Web Workstation**: FastAPI server and dual-theme (`abyssal_dark` / `manuscript_light`) 60 FPS Canvas + WebAudio frontend with English and Simplified Chinese interface switching.
- **Prefix-Sum Window Engine**: Multi-resolution waveform pyramid (`L0`/`L1`/`L2`) and $O(1)$ chroma prefix sums supporting five windowing modes (`fixed_sliding`, `beat_aligned`, `event_adaptive`, `harmonic_change_adaptive`, `custom_intervals`) in under 10 ms per re-aggregation.
- **Tonality and Composition Advisor**: 24 major/minor keys, 7 church modes, 5 pentatonic modes, dual-track HMM/median chords, Neo-Riemannian P/L/R transitions, phase-locked scale recommendations, Forte pitch-class sets, ICV, parsimonious voice leading, and transposition-invariant composition basket.
- **Composer Studio & Chord Markov Model**: Bidirectional Balance Lab (forward pitch-class weights and inverse $F_1$–$F_6$ solver), sectional arrangement planner, first-order 24-triad Markov chord progression model (Meeus 2000 root-motion rules or MIDI corpus learning), 4-timbre stereo WAV synthesizer, and structured AI composer prompt builder.
- **Composer Export Suite**: 5-track Standard MIDI with CC 1/11/74/71/73 automation, grand-staff MusicXML 3.1, Reaper and Audition marker CSVs, 4-sheet Excel/CSV/JSON/Markdown cue workbooks, tapered WAV stems, vector publication figures, and MP4 renderer.
- **Portable Conda Bridge**: Dynamic `tethys-env` discovery (`TETHYS_PYTHON`, `CONDA_PREFIX`, `~/.conda/environments.txt`, `conda info`) with warm JSON-RPC worker dispatch.

### Core Scientific & Pipeline Reliability Fixes (`tethys_system/`)

- **Signal-Processing & Metric Accuracy**:
  - `core/temporal_event.py`: prevented `T_event_density` saturation on constant/silent signals.
  - `analyzer/dissonance.py`: validated peak-detection bin spacing against the Helmholtz roughness kernel support.
  - `analyzer/harmonic_topology_analyzer.py`: computed spectral flatness on the time-averaged PSD so white noise triggers `NOISE_DOMINATED`.
  - `analyzer/yamnet.py`: applied the square-root magnitude transform expected by YAMNet's log-mel frontend.
  - `core/pcen.py`: restored frequency-axis `max_size` default (`1`).
  - `core/tuning_systems.py`: added octave wrap-around to `just` and `pythagorean` pitch-class assignment.
  - `analyzer/chord.py`: aligned fallback defaults (`harmonic_decay = 0.6`, `smoothing.window = 43`, `hop_length = 512`) with published parameters.
- **Orchestration, Checkpoints & Config Safety**:
  - `pipeline/orchestrator.py`: parsed recording timestamps via tail-anchored regex for underscore-bearing device IDs, unified analyzer registration, rejected empty input directories, aligned XLSX merges by column name, and enforced final row-count reconciliation.
  - `utils/checkpoint.py`: merged batch recording and completion into an atomic `commit_batch` write and preserved valid batch files during recovery.
  - `utils/config.py`: moved `ConfigNode` to module scope with picklable `ConfigManager.__reduce__` for `joblib`/`loky` multiprocessing and eliminated singleton mutation leaks.
  - `analyzer/__init__.py`: added lazy module imports via `__getattr__`.
  - `analyzer/musical.py`, `birdnet.py`, `tonnetz.py`, `acoustic.py`: propagated runtime exceptions into failed-file tracking instead of writing empty placeholder rows; scoped `warnings.filterwarnings` to `maad` and rejected unknown acoustic config keys.
  - `analysis/sensitivity_runner.py`, `sensitivity_computer.py`: fixed baseline variant deduplication, disambiguated colliding `variant_id` strings, enforced strict nested parameter path validation, and added typed cache-key freezing for sensitivity memoization.
  - `utils/data_parser.py`, `merger.py`, `traceability.py`: fixed non-RangeIndex row alignment, propagated batch read errors, and appended `-dirty` to modified Git commit hashes.

### Sharded HPC Pipelines (`hpc/`)

- Consolidated cluster deployment suites under ASCII paths: `hpc/ecostation_2026/`, `hpc/global_dataset/`, and `hpc/harmonic_niche/`.
- Added sharded SLURM array execution, stratified `(device x daypart)` sensitivity sampling, per-site master table assembly, and 49 deployment invariant tests (`tests/ecostation/test_ecostation_pipeline.py`).

---

## v1.2.0 (2026-02-07) -- Generalized F(N,b), Tuning Systems & Documentation Overhaul

### Generalized Fourier Balance F(N,b)

- **Arbitrary N-TET Support**: `scalar_forces_general()` and `scalar_forces_general_time_series()` accept any chromatic universe size N (12, 24, 31, 53, etc.)
- **Dynamic Output Columns**: Column names are generated dynamically (e.g., `F24_8_raw`, `F24_10_norm` for 24-TET)
- **Conditional H-Metrics**: CCI (F12_5) and SDI (F12_4) are only computed when N=12; other N values output raw/normalized forces only
- **Configuration**: New `n_pitch_classes` and `tuning_system` config fields in `harmonic_topology` analyzer

### Tuning System Support

- **New Module**: `core/tuning_systems.py` with `EqualTemperament`, `JustIntonation`, `PythagoreanTuning` classes
- **Integration**: Tuning system selection via `tuning_system` config parameter
- **Reference Frequency**: Configurable `tuning_reference_hz` (default 440.0)

### PCEN Integration

- **New Module**: `core/pcen.py` for Per-Channel Energy Normalization
- **Eventfulness Frontend**: `frontend: "pcen"` option in eventfulness analyzer for improved noise robustness
- **Parameters**: Configurable `gain`, `bias`, `power`, `time_constant`, `eps`

### New Presets

- **`harmonic_niche_config.json`**: AAH production config for harmonic niche partitioning paper
- **`harmonic_niche_research.json`**: Microtonal research with 24-TET support

### Desktop Application

- **Dynamic Port Allocation**: Auto-detect available ports for API and UI (fallback from 17890/1420)
- **Frontend Config Sync**: Full synchronization of `config.ts` defaults with backend schema

### Documentation Overhaul

- **`Architecture_EN.md`**: Complete rewrite covering all 66 source files, 12 analyzers, 8 core modules, 15 analysis modules, 20 utils, API/desktop stacks, and 41 test files
- **`Configuration_EN.md`**: Complete rewrite with all analyzer configs, N-TET parameters, PCEN frontend, shared chroma section, and 14 presets
- **`docs/README.md`**: Index updated to list all 44 documentation files
- **`README.md`**: Updated preset table (14 entries), architecture tree with module counts, project structure with file counts

---

## H-Metric System Revision (2026-01-23) — Robustness & Quality Gating

### Phase 1: Core Implementation

#### L2 归一化 (Normalization Stability Fix)

- **默认值变更**: `norm` 从 `"max"` 改为 `"l2"`
- **新增支持**: `pcset_backend.normalize_pc_vector()` 支持 `mode="l2"`
- **原因**: 解决 `norm="max"` 导致的极端漂移问题 (见敏感性报告 2026-01-22)

#### THP/TMI 双输出框架

- **`THP_score`**: Tonal Harmony Potential，仅在 RELIABLE 时有效
- **`TMI_score`**: Tonal Masking/Interference，定义为 `1 - spectral_flatness`
- **`reliability_flag`**: 输出 `RELIABLE`、`UNRELIABLE` 或 `NOISE_DOMINATED`

#### 质量门控 (Quality Gating)

- **新增函数**: `compute_spectral_flatness()` — Wiener 频谱平坦度
- **新增函数**: `compute_topk_mass()` — 顶 K 音高类能量占比
- **新增函数**: `compute_reliability_metrics()` — 门控判定
- **阈值**: `spectral_flatness_max=0.85`, `topK_mass_min=0.5`

#### 鲁棒聚合 (Robust Aggregation)

- **默认值变更**: `aggregation` 从 `"global_sum"` 改为 `"frame_robust"`
- **新增函数**: `compute_h_metrics_robust()` — 支持 median/trimmed_mean/iqr/mad
- **原因**: 减少瞬态异常值对全局指标的影响

#### 参数锁定

- **`chroma.power`**: 锁定为 `2.0`
- **`f_ref`**: 锁定为 `440.0`

### Phase 2: Engineering Robustness

#### Strict Baseline 模式

- **新增模块**: `tethys_system/utils/baseline_validator.py`
- **功能**: 验证参数是否符合基线要求
- **危险参数**: `norm="max"`, `chroma.power>2.5` 会触发 `BaselineValidationError`
- **覆盖机制**: 需设置 `override_locked_params: true`

#### 环境快照

- **新增模块**: `tethys_system/utils/env_snapshot.py`
- **功能**: 捕获 Python 版本、OS 信息、关键依赖版本
- **输出**: `run_env.json`

#### 回归测试 (Golden Set)

- **新增测试**: `tests/regression/test_regression_golden.py`
- **测试场景**:
  - 纯和弦 → RELIABLE, THP 有效
  - 纯噪声 → NOISE_DOMINATED, THP = NaN
  - 噪声递增 → spectral_flatness 递增

### 测试结果

- **L2 归一化测试**: 14 passed
- **质量门控测试**: 8 passed
- **回归测试**: 9 passed
- **完整套件**: 364 passed

### 文档更新

- `docs/H_T_Metrics_CN.md`: 新增 THP/TMI、质量门控、工程稳健性章节
- `docs/H_T_Metrics_EN.md`: 同步英文版本
- `docs/Configuration_CN.md`: 更新 harmonic_topology 配置
- `docs/Configuration_EN.md`: 更新 harmonic_topology 配置

---

## v1.0.3 (2026-01-13) — Phase 2 Major Revision (Critical Fixes)

### 致命问题修复 (F2-F4)

#### F2: Chroma/PC-set 多实现统一

- **新增 `tethys_system/core/chroma_backend.py`**: 统一 chroma 计算入口
  - 默认后端: `librosa.feature.chroma_stft`
  - 可选后端: `pcset_backend`（用于敏感性对比）
  - 所有分析器（chord, tonnetz, harmonic_topology）均改用统一后端
- **移除双重归一化**: tonnetz 中移除 L1 + L2 双重归一化问题
- **配置新增**: `analyzer.chroma.backend`, `analyzer.chroma.f_ref`

#### F3: denoise_audio 无效实现修复

- **禁用无效实现**: 原实现使用功率谱 + ISTFT（无相位，数学不成立）
- **行为变更**: 启用去噪时抛出 `RuntimeError`，防止静默污染指标
- **配置确认**: `global.denoising.enabled: false` 为默认值

#### F4: load_audio normalize 破坏阈值

- **新增参数**: `normalize=False` 默认值（保护能量/阈值计算）
- **文档警告**: LEQf、SPL、频段能量计算必须使用 `normalize=False`

### 主要问题修复 (M1)

#### M1: 敏感性分析参数网格扩展

- 新增关键参数:
  - `analyzer.chroma.f_ref`: `[430.54, 440.0, 466.16]` (±1 semitone)
  - `analyzer.acoustic.frequency_limits.anthro_cut_hz`: `[500, 1000, 2000]`
  - `analyzer.chord.hmm.self_transition_prob`: `[0.95, 0.99, 0.995]`

### 文档更新

- `docs/configuration_guide.md`: 新增 chroma 配置节
- `docs/CHANGELOG.md`: Phase 2 更新

---

## v1.0.2 (2026-01-13) — Major Revision (Code Audit)

### 致命问题修复 (F1)

- **HMM 转移矩阵语义修复**:
  - 新增 `tethys_system/core/hmm_utils.py` 作为 HMM 工具单一真源
  - `transition_probability` → `self_transition_prob`（保持概率，非转移概率）
  - 默认值 0.01 → 0.99（自保持概率）
  - 新增验证：低于 0.8 的值会触发 ValueError
  - 新增向后兼容：旧配置自动映射，低值自动修正并警告

### 主要问题修复 (M1-M4)

- **M1 Fourier Balance 冗余**: ChordAnalyzer 内 Fourier balance 改为可选（`compute_fourier_balance: false`）
- **M2 Softmax 稳定性**: 新增 `softmax_stable()` 使用 x - max(x) 技巧防止溢出
- **M4 单位命名**: `Lewins (Lw)` → `dimensionless (normalized)`

### 测试

- 新增 `tests/test_hmm_utils.py`（10 个测试用例）
- 验证转移矩阵行随机性、自保持概率单调性、softmax 数值稳定性

---

## v1.0.1 (2026-01-13) — Reviewer Response (F3/F4)

### 新增功能

#### 参数透明度 (F3)

- **chord.stft 配置节**: 和弦分析器 STFT 参数现在完全从配置读取
  - `n_fft`, `hop_length`, `win_length`, `window`, `center`
  - 修复了原有 `hop_length=2048` 硬编码问题

- **Table S0 导出工具** (`tools/export_params_table_s0.py`)
  - 自动从配置文件生成参数表 (CSV + Markdown)
  - 用于论文补充材料

#### 转调不变表征 (F4)

- **ChordAnalyzer 新增输出字段**:
  - `chord_root_pc`: 根音 pitch class 序列 (0-11, C=0)
  - `chord_quality`: 和弦质量序列 (major/minor/other)

#### 敏感性分析扩展

- **analysis.sensitivity.parameter_grid**: 新增 chord 参数网格
  - `analyzer.chord.template.harmonic_decay`
  - `analyzer.chord.hmm.transition_probability`
  - `analyzer.chord.hmm.observation_temperature`

### 文档更新

- `docs/configuration_guide.md`: 新增 chord.stft 配置文档

---

## v1.0.0 (2026-01-12) — Publication-Level Release

### 新增功能

#### 核心分析器

- **HarmonicTopologyAnalyzer** (`tethys_system.analyzer.harmonic_topology_analyzer`)
  - 基于 Ian Quinn Fourier Balance 理论的 H 族指标
  - 输出 F12_1..6 (raw/norm), H_delta_norm, F12_5_norm, F12_4_norm
  - 支持 global_sum / frame_mean 聚合方式

- **EventfulnessAnalyzer** (`tethys_system.analyzer.eventfulness_analyzer`)
  - T 族指标：事件密度、新颖性能量
  - 新增 T_novelty_coverage, T_silence_ratio, T_effective_duration_sec
  - 支持 mean/median/p75/mad/fixed 阈值策略

#### 核心计算库 (`tethys_system.core`)

- **fourier_balance.py**: 向量化 Fourier Scalar Force 计算
- **pcset_backend.py**: 统一的 STFT → PC set 转换后端
- **temporal_event.py**: 谱通量新颖性与峰值检测

#### 常量与定义 (`tethys_system.constants`)

- **fourier_balances.py**: Fourier Balance 元数据单一真源
  - 包含 b=1..6 的名称、描述、理论最大值、原型集合
  - PRIMARY_CONSONANCE_B=5, HIGH_DISSONANCE_B=4

#### 可复现性工具 (`tethys_system.utils`)

- **repro.py**: 全局种子设置，确保跨运行一致性
- **run_meta.py**: 运行元数据 (run_id, config_hash, code_version)
- **config_validate.py**: 配置验证与自动迁移 (global → global\_)

#### 敏感性分析框架 (`tethys_system.analysis`)

- **sensitivity_runner.py**: 配置驱动的参数网格扫描
- **sensitivity_report.py**: 发表级报告生成器
  - 变体统计、效应量、敏感性排名

#### CLI 入口 (`tethys_system.__main__`)

- `run` 子命令：主分析流程
- `sensitivity` 子命令：敏感性分析

### 改进

#### 输出可追溯性

- 所有结果行自动包含 run_id, config_hash, code_version

#### 配置系统

- 新增 `global_.seed` 参数
- 新增 harmonic_topology, eventfulness 分析器默认配置
- 新增 analysis.sensitivity 配置节

#### load_audio 兼容性

- 现在支持 `load_audio(path, config)` 和 `load_audio(path, sr=...)` 两种调用

### 测试

#### 新增测试文件

- `tests/test_balance_mapping.py` — Fourier Balance 语义锁定 (9 tests)
- `tests/test_regression_synthetic.py` — 合成音频回归测试 (6 tests)

#### 测试覆盖

- 静音、脉冲序列、白噪声、正弦波
- 可复现性验证
- Fourier Balance 移位不变性

### 依赖

- 新增 `joblib>=1.4.0`
- 新增 `pyarrow>=15.0.0` (parquet 支持)

---

## 目录结构更新

```
tethys_system/
├── __main__.py                    # [NEW] CLI 入口
├── analyzer/
│   ├── harmonic_topology_analyzer.py  # [NEW] H 族分析器
│   └── eventfulness_analyzer.py       # [NEW] T 族分析器
├── analysis/
│   ├── __init__.py                    # [NEW]
│   ├── sensitivity_runner.py          # [NEW] 敏感性分析
│   └── sensitivity_report.py          # [NEW] 报告生成
├── constants/
│   ├── __init__.py                    # [NEW]
│   └── fourier_balances.py            # [NEW] 元数据单一真源
├── core/
│   ├── __init__.py                    # [NEW]
│   ├── fourier_balance.py             # [NEW] 核心计算
│   ├── pcset_backend.py               # [NEW] PC-set 后端
│   └── temporal_event.py              # [NEW] 时间事件
└── utils/
    ├── repro.py                       # [NEW] 可复现性
    ├── run_meta.py                    # [NEW] 运行元数据
    └── config_validate.py             # [NEW] 配置验证
```
