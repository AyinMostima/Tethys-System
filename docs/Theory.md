# Tethys Soundscape Analysis System 数学理论指导

## 目录

1. [理论基础概述](#理论基础概述)
2. [声学分析的数学理论](#声学分析的数学理论)
3. [和弦分析的数学理论](#和弦分析的数学理论)
4. [节奏分析的数学理论](#节奏分析的数学理论)
5. [Tonnetz 分析的数学理论](#tonnetz分析的数学理论)
6. [不谐和度分析的数学理论](#不谐和度分析的数学理论)
7. [音乐分析的数学理论](#音乐分析的数学理论)
8. [傅里叶平衡分析的数学理论](#傅里叶平衡分析的数学理论)
9. [机器学习模型的理论基础](#机器学习模型的理论基础)
10. [信号处理基础理论](#信号处理基础理论)

---

## 理论基础概述

Tethys 系统基于多个核心数学理论构建，每个分析器都实现了特定的数学模型来从音频信号中提取有意义的特征。本文档详细阐述了系统中使用的所有核心数学过程、公式推导和理论基础。

### 基本数学符号约定

- **x(t)**: 时域连续信号
- **x[n]**: 时域离散信号
- **X(ω)**: 频域信号
- **F{·}**: 傅里叶变换算子
- **fs**: 采样频率
- **N**: FFT 长度
- **H**: 跳跃长度（hop length）
- **‖·‖**: 范数运算

---

## 声学分析的数学理论

### 1. 时域声学指标

#### 1.1 活动指标（Activity Indices）

**声压级计算**：

```
SPL[n] = 20 × log₁₀(|x[n]| × gain / (vadc × 10^(sensitivity/20)))
```

其中：

- gain: 增益系数
- vadc: ADC 参考电压
- sensitivity: 麦克风灵敏度（dB）

**活动计数（ACTcount）**：

```
ACTcount = Σ I(SPL[n] > threshold)
```

其中 I(·)是指示函数，当条件为真时值为 1，否则为 0。

**活动比例（ACTfraction）**：

```
ACTfraction = ACTcount / N_total
```

**活动平均值（ACTmean）**：

```
ACTmean = (1/ACTcount) × Σ SPL[n] × I(SPL[n] > threshold)
```

#### 1.2 事件检测指标

**事件数量（EVNcount）**：基于连续活动段的检测，使用形态学操作：

```
Events = MorphologicalAnalysis(BinarySignal(SPL > threshold))
```

### 2. 频域声学指标

#### 2.1 功率谱密度计算

**短时傅里叶变换（STFT）**：

```
X(k,m) = Σ(n=0 to N-1) x[n + mH] × w[n] × e^(-j2πkn/N)
```

其中：

- w[n]: 窗函数（通常为 Hann 窗）
- k: 频率 bin 索引
- m: 时间帧索引

**功率谱密度**：

```
Sxx(k,m) = |X(k,m)|² / (fs × Σw[n]²)
```

#### 2.2 声学复杂性指数（ACI）

**数学定义**：

```
ACI = Σ(k=1 to K) [ Σ(m=1 to M-1) |I(k,m+1) - I(k,m)| ] / [ Σ(m=1 to M) I(k,m) ]
```

其中：

- I(k,m) = Sxx(k,m): 频率 k 在时间 m 的强度
- K: 频率 bin 总数
- M: 时间帧总数

**物理意义**：
ACI 测量频谱在时间维度上的变化程度，反映声景的复杂性。高 ACI 值表明频谱随时间变化剧烈，通常对应于鸟类歌声等生物声音。

#### 2.3 归一化差异声景指数（NDSI）

**频段能量计算**：

```
E_bio = Σ(k∈[f_low, f_high]) Σ(m=1 to M) Sxx(k,m)
E_anthro = Σ(k∈[f_anthro_low, f_anthro_high]) Σ(m=1 to M) Sxx(k,m)
```

**NDSI 计算**：

```
NDSI = (E_bio - E_anthro) / (E_bio + E_anthro)
```

典型频段设置：

- 生物声（Biophony）: 2-8 kHz（Tethys 默认：1.5-8 kHz）
- 人造声（Anthrophony）: 1-2 kHz（Tethys 默认：0-1.5 kHz）

> **注意**：Tethys 系统默认使用 1.5 kHz 作为 NDSI 的分割频率，这略低于传统的 2 kHz 标准，旨在更好地捕捉低频人造噪声并避免与低频生物声重叠。

**物理意义**：
NDSI 衡量生物声与人造声的相对强度，值域为[-1, 1]。正值表明生物声占主导，负值表明人造声占主导。

#### 2.4 频谱重心和高频指标

**频谱重心（Spectral Centroid）**：

```
SC[m] = Σ(k=1 to K) k × Sxx(k,m) / Σ(k=1 to K) Sxx(k,m)
```

**平均频率（MEANf）**：

```
MEANf = (1/M) × Σ(m=1 to M) SC[m] × (fs/2) / K
```

**高频指标（Hf）**：

```
Hf = Σ(k∈[f_high_start, f_max]) Σ(m=1 to M) Sxx(k,m) / Σ(k=1 to K) Σ(m=1 to M) Sxx(k,m)
```

#### 2.5 声学多样性指数（ADI）

**Shannon 熵计算**：

```
ADI[m] = -Σ(k=1 to K) p(k,m) × log₂(p(k,m))
```

其中：

```
p(k,m) = Sxx(k,m) / Σ(j=1 to K) Sxx(j,m)
```

**时间平均 ADI**：

```
ADI = (1/M) × Σ(m=1 to M) ADI[m]
```

#### 2.6 声学均匀度指数（AEI）

**基于 Gini 系数的计算**：

```
AEI = 1 - Gini(frequency_spectrum)
```

其中 Gini 系数衡量频谱能量分布的不均匀程度。

### 3. 频段分箱分析

#### 3.1 多频段 ACI 计算

对于每个频段[f_low, f_high]：

```
ACI_band = Σ(k∈band) [ Σ(m=1 to M-1) |I(k,m+1) - I(k,m)| ] / [ Σ(m=1 to M) I(k,m) ]
```

标准频段设置：

- 低频段: 0-1.5 kHz
- 中频段: 1.5-8 kHz
- 高频段: 8-20 kHz

#### 3.2 频段能量分布

**相对能量计算**：

```
E_rel_band = E_band / E_total
```

其中：

```
E_band = Σ(k∈band) Σ(m=1 to M) Sxx(k,m)
E_total = Σ(k=1 to K) Σ(m=1 to M) Sxx(k,m)
```

---

## 和弦分析的数学理论

### 1. 色度特征提取

> [!NOTE] > **v1.0.3 统一后端**: 所有 chroma 计算均通过 `tethys_system/core/chroma_backend.py` 统一入口进行，默认使用 `librosa.feature.chroma_stft`。参见配置 `analyzer.chroma.backend`。

#### 1.1 短时傅里叶变换（STFT）

**基本 STFT**：

```
X(k,n) = Σ(m=0 to N-1) x[m] × w[m-nH] × e^(-j2πkm/N)
```

**对数压缩（可选）**：

```
X_log(k,n) = log(1 + γ × |X(k,n)|²)
```

其中 γ 是压缩参数，通常取值 100。

#### 1.2 色度映射

**频率到色度的映射**：

```
C(p,n) = Σ(k=1 to K) |X(k,n)|² × M(k,p)
```

其中 M(k,p)是映射矩阵，将频率 bin k 映射到色度类 p：

```
M(k,p) = cos²(π × (log₂(f_k/f_ref) × 12 - p) / 2)
```

**色度归一化**：

```
C_norm(p,n) = C(p,n) / Σ(q=0 to 11) C(q,n)
```

### 2. 谐波模板生成

#### 2.1 谐波序列理论

**基频的泛音序列**：
对于基频 f₀，其泛音频率为：

```
f_h = h × f₀, h = 1, 2, 3, ...
```

**十二平均律映射**：

```
chroma_h = (12 × log₂(f_h/f_ref)) mod 12
```

#### 2.2 谐波衰减模板

**单音符谐波模板**：

```
T_harm[p] = Σ(h=1 to H) a^(h-1) × δ(p - (h × chroma_base) mod 12)
```

其中：

- a: 谐波衰减系数（0 < a < 1）
- δ: 狄拉克函数
- H: 考虑的泛音数量

**和弦模板生成**：
对于大三和弦（根音、大三度、五度）：

```
T_chord = T_harm(root) + T_harm(root + 4) + T_harm(root + 7)
```

对于小三和弦（根音、小三度、五度）：

```
T_chord = T_harm(root) + T_harm(root + 3) + T_harm(root + 7)
```

#### 2.3 模板归一化

**L2 归一化**：

```
T_norm = T_chord / ‖T_chord‖₂
```

### 3. 隐马尔可夫模型（HMM）平滑

> [!IMPORTANT] > **v1.0.3 关键修复**: HMM 参数语义已修正。`self_transition_prob` 表示**自保持概率**（推荐值 0.95-0.999），不是转移概率。详见 `tethys_system/core/hmm_utils.py`。

#### 3.1 HMM 模型参数

**状态空间**：S = {C, C#, D, ..., B, Cm, C#m, ..., Bm}，共 24 个状态

**转移概率矩阵**（v1.0.3 修正）：

```
A[i,j] = {
    p_self,           if i = j (自保持概率，默认 0.99)
    (1-p_self)/23,    if i ≠ j (转移到其他状态的概率)
}
```

**参数约束**：

- `self_transition_prob` 必须在 (0.8, 1.0) 范围内
- 低于 0.8 的值会触发 ValueError（防止过度状态跳跃）

**观测概率**：
基于色度相似度的 Softmax：

```
B[i,t] = exp(sim[i,t]/τ) / Σ(j=1 to 24) exp(sim[j,t]/τ)
```

其中：

- sim[i,t]: 色度向量与模板 i 在时间 t 的相似度
- τ: 温度参数，控制概率分布的尖锐程度

#### 3.2 相似度计算

**余弦相似度**：

```
sim[i,t] = (C(t) · T_i) / (‖C(t)‖ × ‖T_i‖)
```

**内积相似度**：

```
sim[i,t] = C(t) · T_i
```

#### 3.3 维特比算法

**前向递推**：

```
δ[i,t] = max_j (δ[j,t-1] × A[j,i]) × B[i,t]
ψ[i,t] = argmax_j (δ[j,t-1] × A[j,i])
```

**后向回溯**：

```
q*[T] = argmax_i δ[i,T]
q*[t] = ψ[q*[t+1], t+1], t = T-1, T-2, ..., 1
```

**对数域实现**（数值稳定）：

```
δ_log[i,t] = max_j (δ_log[j,t-1] + log A[j,i]) + log B[i,t]
```

---

## 节奏分析的数学理论

### 1. 新颖性检测理论

#### 1.1 频谱通量（Spectral Flux）

**基本频谱通量**：

```
SF[n] = Σ(k=1 to K) max(0, |X[k,n]| - |X[k,n-1]|)
```

**对数压缩频谱通量**：

```
SF_log[n] = Σ(k=1 to K) max(0, log(1 + γ|X[k,n]|²) - log(1 + γ|X[k,n-1]|²))
```

#### 1.2 复域新颖性检测

**幅度差分**：

```
ΔM[k,n] = ||X[k,n]| - |X[k,n-1]||
```

**相位差分**：

```
Δφ[k,n] = |∠X[k,n] - ∠X[k,n-1]|
```

**复域新颖性**：

```
CN[n] = Σ(k=1 to K) (ΔM[k,n] + γ × Δφ[k,n])
```

#### 1.3 局部平均归一化

**自适应阈值**：

```
threshold[n] = μ[n] + λ × σ[n]
```

其中：

```
μ[n] = (1/M) × Σ(m=n-M+1 to n) novelty[m]
σ[n] = sqrt((1/M) × Σ(m=n-M+1 to n) (novelty[m] - μ[n])²)
```

**归一化新颖性**：

```
novelty_norm[n] = max(0, novelty[n] - threshold[n])
```

### 2. 节拍图分析

#### 2.1 傅里叶节拍图

**节拍图 STFT**：

```
T(τ,n) = Σ(m=0 to N-1) novelty[m + nH] × w[m] × e^(-j2πτm/N)
```

其中 τ 对应节拍频率（Hz），与 BPM 的关系：

```
BPM = 60 × τ
```

**节拍图功率谱**：

```
|T(τ,n)|² = |T(τ,n)|²
```

#### 2.2 自相关节拍图

**局部自相关**：

```
R[lag,n] = Σ(m=0 to W-1) novelty[m + nH] × novelty[m + nH + lag]
```

**滞后到 BPM 的转换**：

```
BPM[lag] = 60 × fs_novelty / lag
```

其中 fs_novelty 是新颖性函数的采样率。

#### 2.3 循环性检测

**循环强度**：

```
C[n] = max_τ |T(τ,n)|²
```

**主导周期**：

```
τ_dom[n] = argmax_τ |T(τ,n)|²
```

### 3. 主导局部脉冲（PLP）分析

#### 3.1 PLP 提取算法

**节拍强度曲线**：

```
BS[n] = Σ(τ∈Θ) w(τ) × |T(τ,n)|²
```

其中 w(τ)是频率加权函数，Θ 是感兴趣的节拍频率范围。

#### 3.2 峰值检测

**局部最大值检测**：

```
peak[n] = {
    1, if BS[n] > BS[n±δ] and BS[n] > threshold
    0, otherwise
}
```

**峰值提炼**：
使用非最大值抑制和时间约束：

```
refined_peaks = NonMaximumSuppression(peaks, min_distance)
```

#### 3.3 节拍追踪

**动态规划节拍追踪**：

```
D[n,τ] = max_τ' (D[n-1,τ'] + score(τ',τ) + obs_score[n,τ])
```

其中：

- score(τ',τ): 转移得分，惩罚剧烈的节拍变化
- obs_score[n,τ]: 观测得分，基于节拍图强度

---

## Tonnetz 分析的数学理论

### 1. Neo-Riemannian 音乐理论基础

#### 1.1 Tonnetz 晶格结构

**坐标系定义**：
Tonnetz 是一个二维晶格，其中：

- x 轴：五度关系（频率比 3:2）
- y 轴：大三度关系（频率比 5:4）

**音符坐标映射**：

```
coord[note] = (x, y)
x = circle_of_fifths_position[note] × cos(0°)
y = major_third_position[note] × cos(30°)
```

标准映射：

- C: (0, 0)
- G: (1, 0)
- E: (0, 1)
- 等等...

#### 1.2 和弦在 Tonnetz 中的表示

**大三和弦**：
形成向上的等边三角形，三个顶点为根音、大三度、五度。

**小三和弦**：
形成向下的等边三角形，三个顶点为根音、小三度、五度。

### 2. PLR 变换理论

#### 2.1 基本变换定义

**Parallel (P) 变换**：

```
P: major → minor, minor → major
P(C major) = C minor
P(A minor) = A major
```

**Leading-tone (L) 变换**：

```
L: 根音与大三度交换
L(C major) = E minor
L(E minor) = C major
```

**Relative (R) 变换**：

```
R: 大三度与五度交换
R(C major) = A minor
R(A minor) = C major
```

#### 2.2 变换的数学表示

**变换矩阵**：
对于十二平均律的色度空间，每个变换可以表示为 12×12 矩阵。

**P 变换矩阵**（简化为色度变换）：

```
P_matrix = [
    保持根音和五度不变
    大三度 ± 1（大调→小调，小调→大调）
]
```

#### 2.3 变换序列分析

**变换距离**：

```
d(chord1, chord2) = min_sequence |sequence|
```

其中 sequence 是从 chord1 到 chord2 的最短 PLR 变换序列。

**变换复杂度**：

```
complexity = Σ(i=1 to N-1) weight(transformation[i])
```

### 3. 和声轨迹分析

#### 3.1 重心计算

**和声重心**：

```
centroid_x = (1/N) × Σ(i=1 to N) x[chord[i]]
centroid_y = (1/N) × Σ(i=1 to N) y[chord[i]]
```

#### 3.2 路径长度计算

**欧几里得距离**：

```
path_length = Σ(i=1 to N-1) √((x[i+1] - x[i])² + (y[i+1] - y[i])²)
```

**调性区域覆盖**：

```
area_covered = ConvexHull({(x[i], y[i]) | i = 1...N}).area
```

#### 3.3 和声稳定性指标

**局部变化率**：

```
stability = 1 / (1 + σ_path_velocity)
```

其中：

```
velocity[i] = ||coord[i+1] - coord[i]||
σ_path_velocity = std(velocity)
```

---

## 不谐和度分析的数学理论

### 1. Helmholtz 不谐和度理论

#### 1.1 拍频现象

**拍频定义**：
当两个频率相近的正弦波同时发声时：

```
f_beat = |f₁ - f₂|
```

**拍频感知强度**：

```
I_beat = A₁ × A₂ × cos(2π × f_beat × t)
```

#### 1.2 Plomp-Levelt 不谐和度模型

**基本不谐和度函数**：

```
D(f₁, f₂) = exp(-(|f₁ - f₂| - f_peak)² / (2σ²))
```

参数说明：

- f_peak ≈ 33 Hz：最大不谐和度对应的拍频
- σ ≈ 15：控制不谐和度曲线的宽度

#### 1.3 复合不谐和度计算

**多音符不谐和度**：

```
D_total = Σ(i=1 to N) Σ(j=i+1 to N) A_i × A_j × D(f_i, f_j)
```

其中：

- A_i, A_j：音符 i 和 j 的幅度
- f_i, f_j：音符 i 和 j 的基频

### 2. 频谱峰值检测

#### 2.1 自适应阈值检测

**动态阈值**：

```
threshold = max_amplitude × threshold_ratio
```

**峰值条件**：

```
peak[k] = {
    1, if S[k] > threshold and S[k] > S[k±δ]
    0, otherwise
}
```

#### 2.2 峰值提炼算法

**非最大值抑制**：

```
refined_peaks = NMS(peaks, min_distance)
```

**幅度加权**：
考虑峰值的相对重要性：

```
weight[k] = S[k] / max(S)
```

### 3. 时间序列不谐和度

#### 3.1 逐帧计算

**帧级不谐和度**：

```
D_frame[m] = Σ(i,j∈peaks[m]) A[i,m] × A[j,m] × D(f[i], f[j])
```

#### 3.2 统计特征提取

**时间平均**：

```
D_mean = (1/M) × Σ(m=1 to M) D_frame[m]
```

**标准差**：

```
D_std = √((1/M) × Σ(m=1 to M) (D_frame[m] - D_mean)²)
```

**百分位数**：

```
D_percentile[p] = Quantile(D_frame, p)
```

---

## 音乐分析的数学理论

### 1. 调性识别理论

#### 1.1 Krumhansl-Schmuckler 算法

**调性模板**：
基于音乐认知实验的调性权重：

```
major_profile = [6.35, 2.23, 3.48, 2.33, 4.38, 4.09, 2.52, 5.19, 2.39, 3.66, 2.29, 2.88]
minor_profile = [6.33, 2.68, 3.52, 5.38, 2.60, 3.53, 2.54, 4.75, 3.98, 2.69, 3.34, 3.17]
```

**调性得分计算**：

```
score[key] = correlation(chroma_vector, shifted_profile[key])
```

其中：

```
correlation(x, y) = Σ(x[i] × y[i]) / (||x|| × ||y||)
```

#### 1.2 调性强度和稳定性

**调性清晰度**：

```
clarity = (max_score - second_max_score) / max_score
```

**调性稳定性**：

```
stability = 1 - std(key_scores_over_time) / mean(key_scores_over_time)
```

### 2. 节拍追踪理论

#### 2.1 动态规划节拍追踪

**状态转移成本**：

```
cost(τ₁, τ₂) = |log(τ₂/τ₁)|
```

**观测似然**：

```
likelihood[n,τ] = peak_strength[n] × gaussian(detected_period[n], τ)
```

**最优路径**：

```
path* = argmin_path Σ(cost + observation_cost)
```

#### 2.2 节拍跟踪一致性

**相位锁定值（PLV）**：

```
PLV = |1/N × Σ(n=1 to N) e^(jφ[n])|
```

其中 φ[n]是第 n 个检测到的节拍的相位。

### 3. 音符起始点检测

#### 3.1 高频频谱通量

**高频能量变化**：

```
HFC[n] = Σ(k=k_high to K) k × (|X[k,n]| - |X[k,n-1]|)
```

#### 3.2 复域起始检测

**相位偏差**：

```
PD[n] = Σ(k=1 to K) |∠X[k,n] - ∠X[k,n-1] - ω[k]|
```

其中 ω[k]是预期的相位增量。

#### 3.3 起始点验证

**能量门控**：

```
valid_onset = onset_strength > threshold AND energy_increase > min_energy
```

---

## 傅里叶平衡分析的数学理论

> [!IMPORTANT]
> **2026-01 修订**: 傅里叶平衡分析已升级为 THP/TMI 双输出框架：
>
> - **归一化**: 默认使用 L2 归一化（`norm="l2"`），解决 `norm="max"` 的漂移问题
> - **聚合方式**: 默认使用 `frame_robust`（中位数聚合），减少异常值影响
> - **质量门控**: 基于 `spectral_flatness` 和 `topK_mass` 判断结果可靠性
> - 详见 `docs/H_T_Metrics_CN.md` 和 `docs/H_T_Metrics_EN.md`

### 1. 频谱平衡理论

#### 1.1 基本说明

- **F1: 五度圈/泛音平衡**:
  - 衡量音高集合在**五度圈**上的聚集程度。
  - 自然音阶（如 C 大调）和五声音阶在这个平衡上得分会很高，因为它们的音符在五度圈上分布不均，有明显的倾向性。它是**调性音乐**（Tonal Music）一个非常重要的指标。
- **F2: 三全音平衡**:
  - 衡量**三全音**（增四/减五度，如 C-F#）的对称性。
  - 减七和弦（如 C-Eb-Gb-A）在这种对称性下是完美平衡的，因此 F2 值会很低。
- **F3: 增三和弦平衡**:
  - 衡量**大三度**链（如 C-E-G#）的对称性。
  - 增三和弦（C-E-G#）在此完美平衡，F3 值接近 0。
- **F4: 八度-半音阶（减音阶）平衡**:
  - 衡量一种特殊的“全-半”或“半-全”交替的音阶（即减音阶）的对称性。
- **F5: 半音簇平衡**:
  - 衡量音符是否倾向于**聚集在半音关系**中。
  - 如果一堆音符都挤在一起（例如 C-C#-D），F5 值会很高。
- **F6: 全音阶平衡**:
  - 衡量**全音阶**（所有音之间都是大二度，如 C-D-E-F#-G#-A#）的对称性。
  - 一个完整的全音阶在此是完美平衡的，F6 值会很低。

#### `FourierBalanceAnalyzer` 类

这是分析器的核心。

- `__init__(self)`: 初始化函数，定义了两个基本常量：`num_pitch_classes = 12`（12 个音级）和`num_balances = 6`（6 种傅里叶平衡）。
- `calculate_single_balance(self, pitch_weights, balance_num)`:
  - **作用**：计算**单个**傅里叶平衡值。
  - **输入**：一个 12 维的音高权重向量`pitch_weights`和平衡编号`balance_num` (1-6)。
  - 过程：
    1. 遍历 12 个音级（`pc` from 0 to 11）。
    2. `angle = (math.pi * pc * balance_num) / 6.0`：计算每个音级在当前平衡空间中的角度。
    3. `sum_x += weight * math.sin(angle)` 和 `sum_y += weight * math.cos(angle)`：计算加权后的坐标分量。
    4. `force = math.sqrt(sum_x ** 2 + sum_y ** 2)`：计算最终的合力大小（即质心到原点的距离）。
  - **输出**：一个浮点数，代表`F_b`的值。
- `calculate_all_balances(self, pitch_weights)`:
  - **作用**：一个方便的封装函数，循环调用`calculate_single_balance`来一次性计算出从 F1 到 F6 所有的 6 个平衡值。
  - **输出**：一个字典，如 `{1: F1_value, 2: F2_value, ...}`。
- `normalize_chroma_frame(self, chroma_frame)` 和 `normalize_chroma_global(self, global_chroma)`:
  - **作用**：归一化函数。它们将输入的色度图向量（chroma）转换为相对权重。方法是将向量中的最大值缩放为 1，其他值按比例缩放。
  - **目的**：消除绝对音量的影响，只关注音高之间的相对强度关系。`_frame`处理单个时间窗，`_global`处理整个样本的累积能量。
- `analyze_sample_fourier_balance(self, chroma_matrix)`:
  - **作用**：这是执行分析的**主函数**。
  - **输入**：一个形状为 `(12, T)` 的色度图矩阵，其中 T 是时间帧的数量。
  - 过程：
    1. **逐帧分析 (`Fn_sample`)**: 遍历每一个时间帧（`t` from 0 to T-1），对每一帧的 12 维向量进行`normalize_chroma_frame`归一化，然后调用`calculate_all_balances`计算该时刻的 F1-F6 值。结果存储在一个列表中。
    2. **全局分析 (`Fn_sample_mean`)**: 将整个`chroma_matrix`在时间轴上求和，得到一个代表整首曲子音高总体分布的 12 维向量。然后对其进行`normalize_chroma_global`归一化，并调用`calculate_all_balances`计算全局的 F1-F6 值。
  - **输出**：一个元组，包含逐帧分析结果列表和全局分析结果字典。
- `get_balance_interpretation(self, balance_num)`:
  - **作用**：一个字典查询函数，将抽象的平衡编号（1-6）翻译成具体的音乐理论含义。这是让结果可读的关键。
- `format_results(...)`:
  - **作用**：将分析的原始数据整理成一个结构清晰、包含统计信息（均值、标准差等）和文字解释的字典，方便用户查看和使用。

#### 1.2 工作流

1. **输入**: 一个 `(12, T)` 的`chroma_matrix`，这是从音频中提取的特征，表示在`T`个时间点上，12 个音级的能量分布。
2. **分析**: `analyze_sample_fourier_balance`函数被调用。
3. 逐帧计算:
   - 代码逐一处理每个时间点（矩阵的每一列）。
   - 对每一列进行归一化，得到相对音高权重。
   - 用这些权重计算出该时刻的 F1 到 F6 的值。
4. 全局计算:
   - 代码将整个矩阵沿时间轴相加，得到一个总的音高能量分布。
   - 对这个总分布进行归一化，计算出整首曲子的 F1 到 F6 平均值。
5. **输出**: `format_results`函数将所有计算结果、统计数据和音乐理论解释打包成一个易于理解的字典。

## 机器学习模型的理论基础

### 1. YamNet 模型理论

#### 1.1 MobileNet 架构

**深度可分离卷积**：

```
y = DepthwiseConv(x) ⊛ PointwiseConv
```

其中 ⊛ 表示卷积操作。

**激活函数**：

```
ReLU6(x) = min(max(0, x), 6)
```

#### 1.2 音频预处理

**梅尔频谱图计算**：

```
Mel[m,n] = Σ(k=1 to K) |STFT[k,n]|² × MelFilterBank[m,k]
```

**对数梅尔频谱**：

```
LogMel[m,n] = log(Mel[m,n] + ε)
```

### 2. BirdNet 模型理论

#### 2.1 ResNet 架构

**残差连接**：

```
y = F(x) + x
```

其中 F(x)是残差函数。

#### 2.2 注意力机制

**自注意力权重**：

```
α[i,j] = softmax(Q[i] · K[j] / √d_k)
```

**注意力输出**：

```
output = Σ(j=1 to N) α[i,j] × V[j]
```

---

## 信号处理基础理论

### 1. 窗函数理论

#### 1.1 Hann 窗

**数学定义**：

```
w[n] = 0.5 × (1 - cos(2πn/(N-1))), n = 0, 1, ..., N-1
```

**频域特性**：
主瓣宽度：4π/N
旁瓣衰减：-31.5 dB

#### 1.2 窗函数的影响

**频率分辨率**：

```
Δf = fs / N
```

**时间分辨率**：

```
Δt = N / fs
```

### 2. 采样定理和混叠

#### 2.1 Nyquist 定理

**采样条件**：

```
fs ≥ 2 × f_max
```

#### 2.2 抗混叠滤波

**理想低通滤波器**：

```
H(ω) = {
    1, |ω| ≤ ωc
    0, |ω| > ωc
}
```

### 3. 数字滤波器理论

#### 3.1 IIR 滤波器

**传递函数**：

```
H(z) = (b₀ + b₁z⁻¹ + ... + bₘz⁻ᵐ) / (1 + a₁z⁻¹ + ... + aₙz⁻ⁿ)
```

#### 3.2 FIR 滤波器

**卷积形式**：

```
y[n] = Σ(k=0 to N-1) h[k] × x[n-k]
```

---

## 误差分析和数值稳定性

### 1. 数值精度问题

#### 1.1 浮点数精度

**机器精度**：

```
ε_machine ≈ 2.22 × 10⁻¹⁶ (double precision)
```

#### 1.2 累积误差

**相对误差传播**：

```
δy/y ≈ Σ(i=1 to n) |∂f/∂xᵢ| × |δxᵢ|/|xᵢ|
```

### 2. 算法稳定性

#### 2.1 条件数

**矩阵条件数**：

```
κ(A) = ||A|| × ||A⁻¹||
```

#### 2.2 数值稳定的实现

**对数域计算**：
避免下溢，使用：

```
log(e^a + e^b) = max(a,b) + log(1 + e^(-|a-b|))
```

---
