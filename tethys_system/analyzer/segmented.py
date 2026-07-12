"""
Segmented Metrics Analyzer

Computes configurable metrics on time segments of a recording and returns a
single-row DataFrame with a dict payload.

This module is designed as a "front-end computation" stage:
  - It does NOT perform downstream statistical modeling or plotting.
  - Uncertainty handling is delegated to sensitivity analysis (multiverse runs).

Segmentation methods (configurable):
  1) fixed_window: uniform windows over the full duration.
  2) birdnet_background_bird: background vs bird intervals based on BirdNET detections.

References (segmentation + indices):
  - Pijanowski et al. (2011) Soundscape Ecology. BioScience.
  - Krause (1993) The Niche Hypothesis: a virtual symphony of animal sounds.
  - Quinn (2006) General equal-tempered harmony (Fourier balance F(12,b)).
  - Kasten et al. (2012) The spectrographic soundscape index (NDSI).

Equations (ASCII, schematic):
  - Segment list: intervals = [(start_sec, end_sec), ...]
  - For each interval, compute selected metrics m_k(interval).
  - Output payload:
      payload["segments"][i]["metrics"][group][name] = value

Parameter meanings:
  - analyzer.segmented.segmentation.method: "fixed_window" | "birdnet_background_bird"
  - analyzer.segmented.segmentation.fixed_window_sec: window length (seconds)
  - analyzer.segmented.segmentation.fixed_hop_sec: hop size (seconds)
  - analyzer.segmented.segmentation.min_segment_sec: minimum interval length
  - analyzer.segmented.segmentation.max_segments: hard cap for safety
  - analyzer.segmented.segment_analyzers: list or dict of analyzer groups to compute
"""

from __future__ import annotations

from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

import pandas as pd

from tethys_system.analyzer.base import BaseAnalyzer
from tethys_system.postprocess.segment_background_bird import (
    run_segment_analysis,
    compute_segment_features,
    aggregate_segment_features,
)


def _cfg_get(cfg: Any, path: str, default: Any = None) -> Any:
    """Config getter that supports dict-like and object-like configs."""
    cur = cfg
    for part in path.split("."):
        if cur is None:
            return default
        if isinstance(cur, dict):
            cur = cur.get(part, None)
        else:
            cur = getattr(cur, part, None)
    return default if cur is None else cur


def _obj_to_dict(obj: Any) -> Any:
    """Convert config-like objects into plain Python types (dict/list/scalars)."""
    if obj is None:
        return None
    if isinstance(obj, (str, int, float, bool)):
        return obj
    if isinstance(obj, dict):
        return {str(k): _obj_to_dict(v) for k, v in obj.items()}
    if isinstance(obj, (list, tuple)):
        return [_obj_to_dict(v) for v in obj]
    if hasattr(obj, "__dict__"):
        return {str(k): _obj_to_dict(v) for k, v in vars(obj).items() if not str(k).startswith("_")}
    return obj


def _deep_merge(base: Dict[str, Any], override: Dict[str, Any]) -> Dict[str, Any]:
    """Recursively merge override into base (override wins)."""
    out: Dict[str, Any] = dict(base or {})
    for k, v in (override or {}).items():
        if isinstance(v, dict) and isinstance(out.get(k, None), dict):
            out[k] = _deep_merge(out.get(k, {}), v)
        else:
            out[k] = v
    return out


def _as_analyzer_list(segment_analyzers_cfg: Any) -> List[str]:
    """
    Normalize segment analyzer selection into a list of analyzer names.

    Supported formats:
      - ["harmonic_topology", "acoustic"]
      - {"harmonic_topology": true, "acoustic": true, "eventfulness": false}
    """
    if segment_analyzers_cfg is None:
        return ["harmonic_topology", "acoustic"]
    if isinstance(segment_analyzers_cfg, (list, tuple)):
        return [str(x) for x in segment_analyzers_cfg if x is not None]
    if isinstance(segment_analyzers_cfg, dict):
        out = []
        for k, v in segment_analyzers_cfg.items():
            try:
                enabled = bool(v)
            except Exception:
                enabled = False
            if enabled:
                out.append(str(k))
        return out
    return ["harmonic_topology", "acoustic"]


def _fixed_windows(
    duration_sec: float,
    window_sec: float,
    hop_sec: float,
    min_segment_sec: float,
    max_segments: int,
) -> List[Tuple[float, float]]:
    """Create fixed windows covering [0, duration_sec]."""
    if duration_sec <= 0:
        return []
    window_sec = float(window_sec)
    hop_sec = float(hop_sec)
    min_segment_sec = float(min_segment_sec)
    if window_sec <= 0:
        return []
    if hop_sec <= 0:
        hop_sec = window_sec
    intervals: List[Tuple[float, float]] = []
    t = 0.0
    while t < duration_sec and len(intervals) < int(max_segments):
        end = min(duration_sec, t + window_sec)
        if (end - t) >= min_segment_sec:
            intervals.append((t, end))
        t += hop_sec
    return intervals


class SegmentedAnalyzer(BaseAnalyzer):
    """Compute per-segment metrics and return a dict payload in one DataFrame row."""

    def run(self) -> pd.DataFrame:
        print("Running Segmented Analyzer...")

        method = str(_cfg_get(self.config, "analyzer.segmented.segmentation.method", "fixed_window")).strip().lower()
        min_segment_sec = float(_cfg_get(self.config, "analyzer.segmented.segmentation.min_segment_sec", 1.0))
        max_segments = int(_cfg_get(self.config, "analyzer.segmented.segmentation.max_segments", 200))
        include_summary = bool(_cfg_get(self.config, "analyzer.segmented.output.include_summary", True))
        summary_method = str(_cfg_get(self.config, "analyzer.segmented.output.summary_method", "weighted"))

        # Separation of segmentation vs metric computation
        compute_full_record = bool(_cfg_get(self.config, "analyzer.segmented.compute.full_record", True))
        compute_per_segment = bool(_cfg_get(self.config, "analyzer.segmented.compute.per_segment", True))
        segment_analyzers_cfg = _obj_to_dict(_cfg_get(self.config, "analyzer.segmented.segment_analyzers", None))
        segment_analyzers = _as_analyzer_list(segment_analyzers_cfg)

        supported = {"harmonic_topology", "acoustic", "eventfulness", "chord"}
        requested = [str(x).strip() for x in segment_analyzers if x is not None]
        segment_analyzers = [x for x in requested if x in supported]
        unsupported = [x for x in requested if x and x not in supported]

        # Build an effective config view for metrics that is external to the main analyzers.
        # If overrides are not provided, we inherit from the main analyzer configs.
        metric_overrides = _cfg_get(self.config, "analyzer.segmented.metric_overrides", None)
        metric_overrides = _obj_to_dict(metric_overrides) if metric_overrides is not None else {}

        base_global = _obj_to_dict(_cfg_get(self.config, "global_", {})) or {}
        base_analyzer = _obj_to_dict(_cfg_get(self.config, "analyzer", {})) or {}

        effective_analyzer_cfg: Dict[str, Any] = dict(base_analyzer)
        for key in ("harmonic_topology", "acoustic", "eventfulness", "chord"):
            if key in metric_overrides:
                base_sub = base_analyzer.get(key, {}) if isinstance(base_analyzer, dict) else {}
                override_sub = metric_overrides.get(key, {}) if isinstance(metric_overrides, dict) else {}
                if not isinstance(base_sub, dict):
                    base_sub = {}
                if not isinstance(override_sub, dict):
                    override_sub = {}
                effective_analyzer_cfg[key] = _deep_merge(base_sub, override_sub)

        effective_config: Dict[str, Any] = {
            "global_": base_global,
            "analyzer": effective_analyzer_cfg,
        }

        payload: Dict[str, Any] = {
            "method": method,
            "segment_analyzers": segment_analyzers,
            "segments": [],
            "summary": {},
            "meta": {},
            "full_record": {},
        }
        if unsupported:
            payload["meta"]["unsupported_analyzers"] = unsupported

        audio_path = Path(self.audio_path)

        if method == "birdnet_background_bird":
            confidence_threshold = float(
                _cfg_get(self.config, "analyzer.segmented.segmentation.birdnet.confidence_threshold", 0.1)
            )
            padding_sec = float(_cfg_get(self.config, "analyzer.segmented.segmentation.padding_sec", 0.2))
            min_gap_sec = float(_cfg_get(self.config, "analyzer.segmented.segmentation.min_gap_sec", 0.5))

            # BirdNET detections are required for this method. We run BirdNET internally here
            # because the pipeline does not currently share intermediate analyzer outputs.
            try:
                from tethys_system.analyzer.birdnet import BirdNetAnalyzer

                birdnet_df = BirdNetAnalyzer(str(audio_path), self.config).run()
            except Exception:
                birdnet_df = pd.DataFrame([{"all_detections": []}])

            res = run_segment_analysis(
                audio_path=audio_path,
                birdnet_result=birdnet_df,
                config=effective_config,
                min_gap_sec=min_gap_sec,
                padding_sec=padding_sec,
                min_segment_sec=min_segment_sec,
                confidence_threshold=confidence_threshold,
                analyzers=segment_analyzers if compute_per_segment else [],
            )

            combined_df: pd.DataFrame = res.get("combined", pd.DataFrame())
            segmentation_meta = res.get("segmentation", {})
            payload["meta"]["segmentation"] = segmentation_meta
            payload["meta"]["audio_path"] = str(audio_path)

            # Full-record metrics (unsegmented) computed from the same metric config.
            if compute_full_record:
                try:
                    import librosa

                    duration_sec = float(librosa.get_duration(path=str(audio_path)))
                    full_df = compute_segment_features(
                        audio_path=audio_path,
                        intervals=[(0.0, duration_sec)],
                        config=effective_config,
                        analyzers=segment_analyzers,
                    )
                    payload["full_record"] = {
                        "start_sec": 0.0,
                        "end_sec": duration_sec,
                        "duration_sec": duration_sec,
                        "metrics": {
                            "harmonic_topology": {k[3:]: full_df.iloc[0][k] for k in full_df.columns if k.startswith("ht_")} if not full_df.empty else {},
                            "acoustic": {k[3:]: full_df.iloc[0][k] for k in full_df.columns if k.startswith("ac_")} if not full_df.empty else {},
                            "eventfulness": {k[3:]: full_df.iloc[0][k] for k in full_df.columns if k.startswith("ev_")} if not full_df.empty else {},
                            "chord": {k[3:]: full_df.iloc[0][k] for k in full_df.columns if k.startswith("ch_")} if not full_df.empty else {},
                        },
                    }
                except Exception as e:
                    payload["meta"]["full_record_error"] = str(e)

            # Hard cap if BirdNET produces too many segments.
            if len(combined_df) > max_segments:
                combined_df = combined_df.iloc[:max_segments].copy()
                payload["meta"]["truncated"] = True

            # Always output the segmentation intervals; attach metrics only if computed.
            if not combined_df.empty:
                for i, row in combined_df.iterrows():
                    seg_type = row.get("segment_type", None)
                    seg_dict: Dict[str, Any] = {
                        "id": int(i),
                        "type": seg_type,
                        "start_sec": float(row.get("start_sec", 0.0)),
                        "end_sec": float(row.get("end_sec", 0.0)),
                        "duration_sec": float(row.get("duration_sec", 0.0)),
                        "metrics": {},
                    }

                    if compute_per_segment:
                        ht_metrics = {k[3:]: row[k] for k in combined_df.columns if k.startswith("ht_")}
                        ac_metrics = {k[3:]: row[k] for k in combined_df.columns if k.startswith("ac_")}
                        ev_metrics = {k[3:]: row[k] for k in combined_df.columns if k.startswith("ev_")}
                        ch_metrics = {k[3:]: row[k] for k in combined_df.columns if k.startswith("ch_")}
                        if ht_metrics:
                            seg_dict["metrics"]["harmonic_topology"] = ht_metrics
                        if ac_metrics:
                            seg_dict["metrics"]["acoustic"] = ac_metrics
                        if ev_metrics:
                            seg_dict["metrics"]["eventfulness"] = ev_metrics
                        if ch_metrics:
                            seg_dict["metrics"]["chord"] = ch_metrics

                    payload["segments"].append(seg_dict)

            if include_summary:
                bg_df = res.get("background", pd.DataFrame())
                bird_df = res.get("bird", pd.DataFrame())
                try:
                    payload["summary"]["background"] = aggregate_segment_features(bg_df, agg_method=summary_method).to_dict()
                except Exception:
                    payload["summary"]["background"] = {}
                try:
                    payload["summary"]["bird"] = aggregate_segment_features(bird_df, agg_method=summary_method).to_dict()
                except Exception:
                    payload["summary"]["bird"] = {}

            row_out: Dict[str, Any] = {
                "segmented_method": method,
                "segmented_n_segments": int(len(payload["segments"])),
                "segmented_metrics": payload,
            }

            # Add quick scalars when available.
            try:
                row_out["segmented_background_ratio"] = float(segmentation_meta.get("background_ratio", 0.0))
                row_out["segmented_bird_ratio"] = float(segmentation_meta.get("bird_ratio", 0.0))
                row_out["segmented_n_bird_events"] = int(segmentation_meta.get("n_bird_events", 0))
            except Exception:
                pass

            return pd.DataFrame([row_out])

        # Default: fixed windows
        window_sec = float(_cfg_get(self.config, "analyzer.segmented.segmentation.fixed_window_sec", 10.0))
        hop_sec = float(_cfg_get(self.config, "analyzer.segmented.segmentation.fixed_hop_sec", window_sec))

        import librosa

        duration_sec = float(librosa.get_duration(path=str(audio_path)))
        intervals = _fixed_windows(
            duration_sec=duration_sec,
            window_sec=window_sec,
            hop_sec=hop_sec,
            min_segment_sec=min_segment_sec,
            max_segments=max_segments,
        )

        seg_df = pd.DataFrame()
        if compute_per_segment and intervals:
            seg_df = compute_segment_features(
                audio_path=audio_path,
                intervals=intervals,
                config=effective_config,
                analyzers=segment_analyzers,
            )
        if not seg_df.empty:
            seg_df = seg_df.copy()
            seg_df["segment_type"] = "window"

        payload["meta"]["audio_path"] = str(audio_path)
        payload["meta"]["duration_sec"] = duration_sec
        payload["meta"]["window_sec"] = window_sec
        payload["meta"]["hop_sec"] = hop_sec

        # Full-record metrics (unsegmented) computed from the same metric config.
        if compute_full_record:
            try:
                full_df = compute_segment_features(
                    audio_path=audio_path,
                    intervals=[(0.0, duration_sec)],
                    config=effective_config,
                    analyzers=segment_analyzers,
                )
                payload["full_record"] = {
                    "start_sec": 0.0,
                    "end_sec": duration_sec,
                    "duration_sec": duration_sec,
                    "metrics": {
                        "harmonic_topology": {k[3:]: full_df.iloc[0][k] for k in full_df.columns if k.startswith("ht_")} if not full_df.empty else {},
                        "acoustic": {k[3:]: full_df.iloc[0][k] for k in full_df.columns if k.startswith("ac_")} if not full_df.empty else {},
                        "eventfulness": {k[3:]: full_df.iloc[0][k] for k in full_df.columns if k.startswith("ev_")} if not full_df.empty else {},
                        "chord": {k[3:]: full_df.iloc[0][k] for k in full_df.columns if k.startswith("ch_")} if not full_df.empty else {},
                    },
                }
            except Exception as e:
                payload["meta"]["full_record_error"] = str(e)

        # Always output intervals; attach metrics if computed.
        if compute_per_segment and not seg_df.empty:
            for idx, row in seg_df.iterrows():
                seg_dict = {
                    "id": int(idx),
                    "type": "window",
                    "start_sec": float(row.get("start_sec", 0.0)),
                    "end_sec": float(row.get("end_sec", 0.0)),
                    "duration_sec": float(row.get("duration_sec", 0.0)),
                    "metrics": {},
                }
                ht_metrics = {k[3:]: row[k] for k in seg_df.columns if k.startswith("ht_")}
                ac_metrics = {k[3:]: row[k] for k in seg_df.columns if k.startswith("ac_")}
                ev_metrics = {k[3:]: row[k] for k in seg_df.columns if k.startswith("ev_")}
                ch_metrics = {k[3:]: row[k] for k in seg_df.columns if k.startswith("ch_")}
                if ht_metrics:
                    seg_dict["metrics"]["harmonic_topology"] = ht_metrics
                if ac_metrics:
                    seg_dict["metrics"]["acoustic"] = ac_metrics
                if ev_metrics:
                    seg_dict["metrics"]["eventfulness"] = ev_metrics
                if ch_metrics:
                    seg_dict["metrics"]["chord"] = ch_metrics
                payload["segments"].append(seg_dict)
        else:
            for idx, (s, e) in enumerate(intervals):
                payload["segments"].append(
                    {
                        "id": int(idx),
                        "type": "window",
                        "start_sec": float(s),
                        "end_sec": float(e),
                        "duration_sec": float(e - s),
                        "metrics": {},
                    }
                )

        if include_summary:
            try:
                payload["summary"]["window"] = aggregate_segment_features(seg_df, agg_method=summary_method).to_dict()
            except Exception:
                payload["summary"]["window"] = {}

        return pd.DataFrame(
            [
                {
                    "segmented_method": method,
                    "segmented_n_segments": int(len(payload["segments"])),
                    "segmented_metrics": payload,
                }
            ]
        )
