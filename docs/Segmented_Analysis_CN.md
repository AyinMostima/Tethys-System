# 分段分析指南

## 1. 范围与目的

`SegmentedAnalyzer` 为时间间隔分析提供前处理层：

- 将单个录音分割为间隔 (`fixed_window` 或 `birdnet_background_bird`)
- 对每个间隔运行选定的分析器
- 在同一负载中保留整段录音 (未分段) 指标和逐段指标
- 不执行下游统计推断 (该功能属于 `analysis/`)

代码入口点：

- `tethys_system\analyzer\segmented.py`
- `tethys_system\postprocess\segment_background_bird.py`
- `tethys_system\pipeline\orchestrator.py` (分析器注册)

## 2. 无冗余设计

分段路径复用现有分析器，避免实现重复数学逻辑：

- 谐波拓扑指标复用现有 H 指标逻辑
- 声学指标复用现有 MAAD 声学逻辑
- 事件密度 (T 指标) 复用现有新颖性 + 峰值检测逻辑
- 和弦分段指纹通过现有 `ChordAnalyzer` 流程使用波形输入计算

分段分析是一个**组合层**，而非并行指标实现。

## 3. 配置路径

主开关：

- `analyzer.segmented.enabled`

计算范围：

- `analyzer.segmented.compute.full_record` (`true|false`)
- `analyzer.segmented.compute.per_segment` (`true|false`)

分段参数：

- `analyzer.segmented.segmentation.method` = `fixed_window` 或 `birdnet_background_bird`
- `analyzer.segmented.segmentation.fixed_window_sec`
- `analyzer.segmented.segmentation.fixed_hop_sec`
- `analyzer.segmented.segmentation.min_segment_sec`
- `analyzer.segmented.segmentation.max_segments`
- `analyzer.segmented.segmentation.birdnet.confidence_threshold` (BirdNET 方法)
- `analyzer.segmented.segmentation.padding_sec` (BirdNET 方法)
- `analyzer.segmented.segmentation.min_gap_sec` (BirdNET 方法)

分析器选择：

- `analyzer.segmented.segment_analyzers`
  - 列表形式: `["harmonic_topology", "acoustic", "eventfulness", "chord"]`
  - 字典形式: `{ "harmonic_topology": true, "chord": true }`

逐段汇总：

- `analyzer.segmented.output.include_summary`
- `analyzer.segmented.output.summary_method` = `mean|median|weighted`

逐段覆盖层：

- `analyzer.segmented.metric_overrides.harmonic_topology.*`
- `analyzer.segmented.metric_overrides.acoustic.*`
- `analyzer.segmented.metric_overrides.eventfulness.*`
- `analyzer.segmented.metric_overrides.chord.*`

## 4. 继承与覆盖优先级

有效分段指标配置的构建方式：

```
effective[group] = deep_merge(analyzer[group], analyzer.segmented.metric_overrides[group])
```

行为说明：

- 如果某组没有覆盖，分段指标继承基础分析器配置
- 如果存在覆盖，仅覆盖的字段发生变化；其他字段保持继承
- 避免了为分段使用而重复完整分析器配置块

## 5. 支持的分段分析器

当前支持的名称：

- `harmonic_topology`
- `acoustic`
- `eventfulness`
- `chord`

不支持的名称不会导致错误：

- 它们被记录到 `segmented_metrics.meta.unsupported_analyzers`

已知限制：

- `dissonance` 尚未作为分段分析器支持

## 6. 输出契约

每个文件产出一列：

- `segmented_metrics` (dict 负载)

顶层契约：

```json
{
  "method": "fixed_window",
  "segment_analyzers": [
    "harmonic_topology",
    "acoustic",
    "eventfulness",
    "chord"
  ],
  "full_record": {
    "start_sec": 0.0,
    "end_sec": 60.0,
    "duration_sec": 60.0,
    "metrics": {
      "harmonic_topology": { "F12_5_raw": 0.12, "F12_4_raw": 0.06 },
      "acoustic": { "NDSI": 0.35, "ACI": 0.22 },
      "eventfulness": { "T_event_density": 0.91 },
      "chord": { "chord_hist_24_json": "[...]", "root_hist_12_json": "[...]" }
    }
  },
  "segments": [
    {
      "id": 0,
      "type": "window",
      "start_sec": 0.0,
      "end_sec": 10.0,
      "duration_sec": 10.0,
      "metrics": { "...": "..." }
    }
  ],
  "summary": { "window": { "...": "..." } },
  "meta": { "duration_sec": 60.0 }
}
```

重要说明：

- 如果 `per_segment=false`，间隔仍在 `segments[]` 中输出，但 `metrics` 为空
- 如果 `full_record=false`，仅输出逐段指标

## 7. 和弦分段输出

当 `segment_analyzers.chord=true` 时，分段/整段录音和弦指标包括：

- `chord_hist_24_json`
- `root_hist_12_json`
- `chord_n_unique`
- `chord_turnover_hz`
- `chord_entropy`
- `chord_major_ratio`
- `chord_minor_ratio`
- `chord_major_minor_ratio`
- `chord_dominant_label`
- `chord_dominant_ratio`
- `chord_overall_quality`

## 8. 科学定义 (参考)

分段级 H/T/声学值由现有分析器计算。核心方程：

- Fourier Balance 幅度:
  - `F(12,b) = sqrt(X_b^2 + Y_b^2)`
- 事件密度:
  - `T_event_density = N_peaks / duration_sec`
- NDSI (通用形式):
  - `(Bio - Anthro) / (Bio + Anthro)`

本代码族使用的参考文献：

- Quinn (2006), Lewin (2001): Fourier Balance 理论框架
- Muller (2015), Bello et al. (2005): 新颖性和基于起始/峰值的事件结构
- Kasten et al. (2012): NDSI/ACI/ADI/BI 使用注意事项

## 9. 输出格式说明 (`pkl` vs `xlsx`)

- `pkl` 直接保留完整保真度的 dict 负载
- `xlsx` 写入紧凑的单元格摘要，复杂负载元数据/完整内容存储在附属文件中 (`*.meta.json`, `*_artifacts\records.jsonl`, 可选 `.npz`)

用于可重复科学后处理的建议：

- 分析期间使用 `global.batch_output_format = "pkl"`
- 仅在报告时导出 `xlsx`

## 10. 验证命令 (Windows)

```powershell
conda run -n tethys-env python -m pytest -q tests\analyzer\test_segmented.py
conda run -n tethys-env python -m pytest -q tests\postprocess\test_segment_background_bird.py
```

模板配置：

- `defaultconfig\segmented_chord_template.json`
