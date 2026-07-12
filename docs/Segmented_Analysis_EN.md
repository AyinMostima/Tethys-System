# Segmented Analysis Guide

## 1. Scope and Purpose

`SegmentedAnalyzer` provides a front-end stage for time-interval analysis:

- It splits one recording into intervals (`fixed_window` or `birdnet_background_bird`).
- It computes selected analyzers on each interval.
- It keeps full-record (unsegmented) metrics and per-segment metrics in one payload.
- It does not run downstream statistical inference (that belongs to `analysis/`).

Code entry points:

- `tethys_system\analyzer\segmented.py`
- `tethys_system\postprocess\segment_background_bird.py`
- `tethys_system\pipeline\orchestrator.py` (analyzer registration)

## 2. Non-Redundancy Design

The segmented pathway reuses existing analyzers instead of implementing duplicate math:

- Harmonic topology metrics are reused from existing H-metric logic.
- Acoustic indices are reused from existing MAAD-based acoustic logic.
- Eventfulness (T metrics) is reused from existing novelty + peak logic.
- Chord segment fingerprints are computed through the existing `ChordAnalyzer` flow via waveform input.

This means segmented analysis is a composition layer, not a parallel metric implementation.

## 3. Configuration Paths

Main switch:

- `analyzer.segmented.enabled`

Computation scope:

- `analyzer.segmented.compute.full_record` (`true|false`)
- `analyzer.segmented.compute.per_segment` (`true|false`)

Segmentation:

- `analyzer.segmented.segmentation.method` = `fixed_window` or `birdnet_background_bird`
- `analyzer.segmented.segmentation.fixed_window_sec`
- `analyzer.segmented.segmentation.fixed_hop_sec`
- `analyzer.segmented.segmentation.min_segment_sec`
- `analyzer.segmented.segmentation.max_segments`
- `analyzer.segmented.segmentation.birdnet.confidence_threshold` (BirdNET method)
- `analyzer.segmented.segmentation.padding_sec` (BirdNET method)
- `analyzer.segmented.segmentation.min_gap_sec` (BirdNET method)

Analyzer selection:

- `analyzer.segmented.segment_analyzers`
  - list style: `["harmonic_topology", "acoustic", "eventfulness", "chord"]`
  - dict style: `{ "harmonic_topology": true, "chord": true }`

Per-segment summary:

- `analyzer.segmented.output.include_summary`
- `analyzer.segmented.output.summary_method` = `mean|median|weighted`

Per-segment override layer:

- `analyzer.segmented.metric_overrides.harmonic_topology.*`
- `analyzer.segmented.metric_overrides.acoustic.*`
- `analyzer.segmented.metric_overrides.eventfulness.*`
- `analyzer.segmented.metric_overrides.chord.*`

## 4. Inheritance and Override Precedence

Effective segmented metric config is built as:

```
effective[group] = deep_merge(analyzer[group], analyzer.segmented.metric_overrides[group])
```

Behavior:

- If no override exists for a group, segmented metrics inherit the base analyzer config.
- If override exists, only overridden fields change; other fields stay inherited.
- This avoids duplicating full analyzer configuration blocks for segmented use.

## 5. Supported Segment Analyzers

Current supported names:

- `harmonic_topology`
- `acoustic`
- `eventfulness`
- `chord`

Unsupported names are not fatal:

- They are recorded to `segmented_metrics.meta.unsupported_analyzers`.

Known boundary:

- `dissonance` is not yet a segment analyzer.

## 6. Output Contract

Each file gets one column:

- `segmented_metrics` (dict payload)

Top-level contract:

```json
{
  "method": "fixed_window",
  "segment_analyzers": ["harmonic_topology", "acoustic", "eventfulness", "chord"],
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

Important:

- If `per_segment=false`, intervals are still emitted in `segments[]`, but `metrics` are empty.
- If `full_record=false`, only per-segment metrics are emitted.

## 7. Chord Segment Outputs

When `segment_analyzers.chord=true`, segment/full-record chord metrics include:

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

## 8. Scientific Definitions (Reference)

Segment-level H/T/acoustic values are computed by the existing analyzers. Core equations:

- Fourier balance magnitude:
  - `F(12,b) = sqrt(X_b^2 + Y_b^2)`
- Event density:
  - `T_event_density = N_peaks / duration_sec`
- NDSI (general form):
  - `(Bio - Anthro) / (Bio + Anthro)`

References used in this code family:

- Quinn (2006), Lewin (2001) for Fourier-balance framing.
- Muller (2015), Bello et al. (2005) for novelty and onset/peak-based event structure.
- Kasten et al. (2012) and ecoacoustics index surveys for NDSI/ACI/ADI/BI usage caveats.

## 9. Output Format Notes (`pkl` vs `xlsx`)

- `pkl` preserves full-fidelity dict payload directly.
- `xlsx` writes compact cell summaries and stores complex payload metadata/full content in sidecar artifacts (`*.meta.json`, `*_artifacts\records.jsonl`, optional `.npz`).

Recommended for reproducible scientific post-processing:

- Use `global.batch_output_format = "pkl"` during analysis.
- Export `xlsx` only for reporting.

## 10. Verification Commands (Windows)

```powershell
conda run -n tethys-env python -m pytest -q tests\analyzer\test_segmented.py
conda run -n tethys-env python -m pytest -q tests\postprocess\test_segment_background_bird.py
```

Template config:

- `defaultconfig\segmented_chord_template.json`

