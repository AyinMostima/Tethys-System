"""
FastAPI Backend Server for Tethys Harmony Studio.

Provides low-latency (< 15 ms) REST endpoints for:
    - Conda environment discovery, status inspection, and switching
    - Sample audio listing, local path loading, file uploading, and streaming
    - Multi-mode time-window slicing + Fourier Balance + Tonality + Advisor analysis
    - Multi-audio 2D (F5_norm, F4_norm) topological phase-space comparison
    - Cross-audio window filtering & Composition Basket management (with transposition)
    - Full 6-format Composer Export Suite (MIDI, MusicXML, Reaper/Audition CSV,
      4-Sheet Excel/CSV/JSON/MD Cue Sheets, WAV Stems ZIP, and 300/600 DPI Figures)
"""
from __future__ import annotations

import atexit
import io
import json
from pathlib import Path
import shutil
import tempfile
import time
from typing import Any, Dict, List, Optional, Tuple

from fastapi import FastAPI, File, Form, HTTPException, Query, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, HTMLResponse, JSONResponse, Response
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field
import soundfile as sf

from tethys_harmony_studio.engine.conda_bridge import (
    discover_conda_environments,
    get_active_environment_info,
    validate_conda_python,
)
from tethys_harmony_studio.engine.audio_cache import AudioCacheManager, CachedAudioFeatures
from tethys_harmony_studio.engine.window_slicer import slice_time_windows
from tethys_harmony_studio.engine.fourier_tracker import (
    analyze_windows_fourier,
    compute_multi_tuning_comparison,
)
from tethys_harmony_studio.engine.tonality_tracker import analyze_windows_tonality_and_harmony
from tethys_harmony_studio.engine.composition_basket import (
    CompositionBasket,
    compare_multi_audio_phase_space,
    query_windows_by_criteria,
)
from tethys_harmony_studio.engine.melody_generator import (
    generate_fourier_constrained_melody,
    generate_variation_batch,
)
from tethys_harmony_studio.engine.audio_synthesizer import synthesize_composition_audio
from tethys_harmony_studio.engine import chord_markov
from tethys_harmony_studio.engine.section_composer import (
    compose_sections,
    probe_balance,
    summarize_time_range,
)
from tethys_harmony_studio.exporters.midi_exporter import (
    export_composition_to_midi,
    export_windows_to_midi,
)
from tethys_harmony_studio.exporters.musicxml_exporter import (
    export_composition_to_musicxml,
    export_windows_to_musicxml,
)
from tethys_harmony_studio.exporters.daw_marker_exporter import (
    export_audition_markers_csv,
    export_reaper_regions_csv,
    export_timeline_cues_json,
    export_timeline_cues_txt,
)
from tethys_harmony_studio.exporters.cue_sheet_exporter import (
    export_cue_sheet_csv,
    export_cue_sheet_excel,
    export_cue_sheet_json,
    export_cue_sheet_markdown,
)
from tethys_harmony_studio.exporters.stem_slicer import (
    export_basket_stems_to_zip,
    export_window_stems_to_zip,
)
from tethys_harmony_studio.ui.plots_builder import (
    build_six_views_payload,
    export_interactive_html_report,
    export_publication_figure,
)


PROJECT_ROOT = Path(__file__).resolve().parents[2]
STATIC_DIR = Path(__file__).resolve().parent / "static"
EXAMPLES_DATA_DIR = PROJECT_ROOT / "examples" / "data"


class CondaSwitchRequest(BaseModel):
    python_exe: str = Field(..., description="Absolute path to target Conda python.exe")


class AudioLoadRequest(BaseModel):
    file_path: str = Field(..., description="Relative or absolute path to audio .wav file")
    window_mode: str = Field("fixed_sliding", description="Initial window slicing mode")
    window_sec: float = Field(2.0, description="Window length in seconds")
    hop_sec: float = Field(1.0, description="Hop length in seconds")
    include_multi_tuning: bool = Field(False, description="Whether to compute 4-tuning comparison")


class WindowAnalysisRequest(BaseModel):
    audio_id: Optional[str] = Field(None, description="Target audio_id (defaults to active audio)")
    window_mode: str = Field(
        "fixed_sliding",
        description="One of: fixed_sliding, beat_aligned, event_adaptive, harmonic_change_adaptive, custom_intervals",
    )
    window_sec: float = Field(2.0, ge=0.1, le=60.0)
    hop_sec: float = Field(1.0, ge=0.05, le=60.0)
    bars_per_window: int = Field(1, ge=1, le=16)
    beats_per_bar: int = Field(4, ge=1, le=12)
    beat_hop: Optional[int] = Field(None, ge=1, le=32)
    event_sub_mode: str = Field("novelty_peaks", description="novelty_peaks or birdnet_segments")
    smoothing_sigma_frames: float = Field(3.0, ge=0.5, le=20.0)
    peak_prominence: float = Field(0.12, ge=0.01, le=1.0)
    min_window_sec: float = Field(0.5, ge=0.1, le=30.0)
    max_window_sec: float = Field(6.0, ge=0.2, le=60.0)
    custom_intervals: Optional[List[Tuple[float, float]]] = None
    aggregation: str = Field("frame_robust", description="global_sum, frame_mean, or frame_robust")
    norm: str = Field("l2", description="l2, l1, or max")
    semitone_shift: int = Field(0, ge=-12, le=12)
    hmm_self_transition_prob: float = Field(0.85, ge=0.05, le=0.99)
    include_multi_tuning: bool = Field(False)
    selected_window_id: int = Field(0, ge=0)


class MultiCompareRequest(BaseModel):
    audio_ids: Optional[List[str]] = Field(None, description="Audio IDs to compare (defaults to all loaded)")


class WindowFilterRequest(BaseModel):
    audio_id: Optional[str] = None
    min_f5_norm: Optional[float] = None
    max_f5_norm: Optional[float] = None
    min_f4_norm: Optional[float] = None
    max_f4_norm: Optional[float] = None
    min_f6_norm: Optional[float] = None
    min_h_delta: Optional[float] = None
    max_h_delta: Optional[float] = None
    target_tonic: Optional[str] = None
    dominant_balance_b: Optional[int] = None
    reliable_only: bool = False


class BasketAddRequest(BaseModel):
    audio_id: Optional[str] = None
    window_id: int = Field(0, ge=0)
    semitone_shift: int = Field(0, ge=-12, le=12)
    user_note: str = Field("")


class BasketTransposeRequest(BaseModel):
    basket_item_id: int
    semitone_shift: int = Field(0, ge=-12, le=12)


class BasketRemoveRequest(BaseModel):
    basket_item_id: Optional[int] = None
    clear_all: bool = False


class ExportRequest(BaseModel):
    source: str = Field("active_audio", description="'active_audio' or 'basket'")
    audio_id: Optional[str] = None
    voicing_mode: str = Field("drop_2_voice_leading")
    scale_guide_mode: str = Field("arpeggio")
    bpm: float = Field(120.0, ge=30.0, le=280.0)
    color_mode: str = Field("circle_of_fifths")
    theme_name: str = Field("abyssal_dark")
    dpi: int = Field(300, ge=72, le=600)
    selected_window_id: int = Field(0, ge=0)


class ComposeMelodyRequest(BaseModel):
    source: str = Field("active_audio", description="'active_audio' or 'basket'")
    audio_id: Optional[str] = None
    variation_mode: str = Field(
        "iso_balance_exact",
        description="iso_balance_exact, transposed_inverted, homometric_z_variation, or balance_morph",
    )
    seed: int = Field(1, ge=0, le=999999)
    contour: str = Field("arch", description="arch, wave, ascending, descending, or call_response")
    rhythm_style: str = Field("lyrical", description="lyrical, syncopated, arpeggiated, or ostinato")
    bpm: float = Field(120.0, ge=40.0, le=220.0)
    transpose_semitones: int = Field(0, ge=-12, le=12)
    invert_harmony: bool = Field(False)
    register_low_midi: int = Field(60, ge=48, le=72)
    register_high_midi: int = Field(81, ge=60, le=92)
    density_scale: float = Field(1.0, ge=0.5, le=2.0)
    voicing_mode: str = Field("drop_2_voice_leading")
    lead_timbre: str = Field("concert_piano")
    delta_f5: float = Field(0.0, ge=-0.5, le=0.5)
    delta_f4: float = Field(0.0, ge=-0.5, le=0.5)
    delta_f6: float = Field(0.0, ge=-0.5, le=0.5)
    delta_f3: float = Field(0.0, ge=-0.5, le=0.5)
    max_windows: Optional[int] = Field(None, ge=1, le=200)


class ComposeVariationsRequest(BaseModel):
    source: str = Field("active_audio")
    audio_id: Optional[str] = None
    n_variations: int = Field(3, ge=1, le=6)
    base_seed: int = Field(1, ge=0, le=999999)
    variation_mode: str = Field("iso_balance_exact")
    bpm: float = Field(120.0, ge=40.0, le=220.0)
    delta_f5: float = Field(0.0, ge=-0.5, le=0.5)
    delta_f4: float = Field(0.0, ge=-0.5, le=0.5)
    delta_f6: float = Field(0.0, ge=-0.5, le=0.5)
    delta_f3: float = Field(0.0, ge=-0.5, le=0.5)


class ComposerProbeRequest(BaseModel):
    pc_weights: Optional[List[float]] = Field(None, description="12 pitch-class weights, C..B")
    target_forces_norm: Optional[List[float]] = Field(None, description="6 target balances F1..F6")
    rotate_semitones: int = Field(0, ge=0, le=11)
    seed: int = Field(1, ge=0, le=999999)


class ComposerRangeRequest(BaseModel):
    audio_id: Optional[str] = None
    start_sec: float = Field(0.0, ge=0.0)
    end_sec: float = Field(0.0, ge=0.0)


class ComposerSection(BaseModel):
    name: str = Field("")
    kind: str = Field("manual", description="follow, average, or manual")
    audio_id: Optional[str] = None
    start_sec: float = Field(0.0, ge=0.0)
    end_sec: float = Field(0.0, ge=0.0)
    pc_weights: Optional[List[float]] = None
    rotate_semitones: int = Field(0, ge=0, le=11)
    duration_sec: float = Field(16.0, ge=1.0, le=600.0)
    phrase_sec: float = Field(4.0, ge=0.5, le=30.0)
    transition: str = Field("hold", description="hold or glide")
    variation_mode: str = Field("iso_balance_exact")
    contour: str = Field("arch")
    rhythm_style: str = Field("lyrical")
    transpose_semitones: int = Field(0, ge=-12, le=12)
    invert_harmony: bool = Field(False)
    register_low_midi: int = Field(60, ge=48, le=72)
    register_high_midi: int = Field(81, ge=60, le=92)
    density_scale: float = Field(1.0, ge=0.5, le=2.0)
    delta_f3: float = Field(0.0, ge=-0.5, le=0.5)
    delta_f4: float = Field(0.0, ge=-0.5, le=0.5)
    delta_f5: float = Field(0.0, ge=-0.5, le=0.5)
    delta_f6: float = Field(0.0, ge=-0.5, le=0.5)


class ChordModelSettings(BaseModel):
    model: str = Field("off", description="off, functional, or the id of a learned model")
    weight: float = Field(1.0, ge=0.0, le=4.0, description="Exponent of the transition table")
    decode: str = Field("sample", description="best (Viterbi path) or sample (seeded draw)")
    hold_prob: float = Field(chord_markov.DEFAULT_HOLD_PROB, ge=0.0, le=0.95)
    dominant_share: float = Field(chord_markov.DEFAULT_DOMINANT_SHARE, ge=0.0, le=1.0)
    substitute_share: float = Field(chord_markov.DEFAULT_SUBSTITUTE_SHARE, ge=0.0, le=1.0)


class ComposerGenerateRequest(BaseModel):
    sections: List[ComposerSection]
    chord: Optional[ChordModelSettings] = None
    bpm: float = Field(100.0, ge=40.0, le=220.0)
    seed: int = Field(1, ge=0, le=999999)
    voicing_mode: str = Field("drop_2_voice_leading")
    lead_timbre: str = Field("concert_piano")


class StudioSessionState:
    """In-memory multi-audio session state for Tethys Harmony Studio."""

    def __init__(self) -> None:
        self.cache_manager = AudioCacheManager()
        self.basket = CompositionBasket()
        self.selected_conda_exe: str = get_active_environment_info()["python_exe"]
        self.sessions: Dict[str, Dict[str, Any]] = {}
        self.active_audio_id: Optional[str] = None
        self.compositions: Dict[str, Dict[str, Any]] = {}
        self.composition_audio_cache: Dict[Tuple[str, str, str, int], bytes] = {}
        self.active_composition_id: Optional[str] = None
        self._comp_seq: int = 0
        self._upload_dir = Path(tempfile.mkdtemp(prefix="tethys_harmony_uploads_"))
        atexit.register(shutil.rmtree, str(self._upload_dir), True)
        # Chord transition models learned from MIDI on the Composer page (in memory).
        self.chord_models: Dict[str, Dict[str, Any]] = {}
        self._chord_model_seq: int = 0

    def add_chord_model(self, model: Dict[str, Any]) -> Dict[str, Any]:
        self._chord_model_seq += 1
        model["id"] = f"midi_{self._chord_model_seq}"
        self.chord_models[model["id"]] = model
        return model

    def resolve_chord_model(self, cfg: "ChordModelSettings") -> Optional[Dict[str, Any]]:
        """Build the transition table of a request; None when the chord model is off."""
        if cfg.model == "off":
            return None
        if cfg.decode not in chord_markov.DECODE_MODES:
            raise ValueError(f"Unknown chord decoding mode: {cfg.decode}")
        info: Dict[str, Any] = {"id": cfg.model, "hold_prob": cfg.hold_prob}
        if cfg.model == "functional":
            table = chord_markov.functional_table(cfg.dominant_share, cfg.substitute_share, cfg.hold_prob)
            info.update(kind="functional", name="Functional root motion",
                        dominant_share=cfg.dominant_share, substitute_share=cfg.substitute_share)
        elif cfg.model in self.chord_models:
            m = self.chord_models[cfg.model]
            # The share of held chords in a corpus depends on its segment length, so the
            # harmonic rhythm of the piece is set by the request, not by the corpus.
            table = chord_markov.set_hold_probability(m["table"], cfg.hold_prob)
            info.update(kind="learned", name=m["name"], n_files=m["n_files"],
                        n_transitions=m["n_transitions"], segment_beats=m["segment_beats"])
        else:
            raise ValueError("This chord model is not loaded. Learn or import it again.")
        return {"table": table.tolist(), "weight": cfg.weight, "decode": cfg.decode, "info": info}

    def register_composition(self, comp: Dict[str, Any], source_audio_id: Optional[str]) -> Dict[str, Any]:
        """Assign a unique runtime composition_id, cache it, and attach streaming audio URLs."""
        self._comp_seq += 1
        cid = f"{comp.get('composition_id', 'comp')}_{self._comp_seq}"
        comp["composition_id"] = cid
        comp["source_audio_id"] = source_audio_id
        comp["audio_urls"] = {
            "full_arrangement": f"/api/compose/audio/{cid}?mix_mode=full_arrangement",
            "melody_solo": f"/api/compose/audio/{cid}?mix_mode=melody_solo",
            "backing_only": f"/api/compose/audio/{cid}?mix_mode=backing_only",
            "duet_with_source": f"/api/compose/audio/{cid}?mix_mode=duet_with_source",
        }
        self.compositions[cid] = comp
        self.active_composition_id = cid
        # Bound cache to most recent 24 compositions to keep RAM tidy
        if len(self.compositions) > 24:
            oldest_key = next(iter(self.compositions.keys()))
            self.compositions.pop(oldest_key, None)
            self.composition_audio_cache = {
                k: v for k, v in self.composition_audio_cache.items() if k[0] != oldest_key
            }
        return comp

    def analyze_entry(
        self,
        entry: CachedAudioFeatures,
        req: WindowAnalysisRequest,
    ) -> Dict[str, Any]:
        """Run window slicing + Fourier balance + Tonality + Advisor and store in session."""
        t0 = time.perf_counter()
        windows = slice_time_windows(
            entry,
            mode=req.window_mode,  # type: ignore[arg-type]
            window_sec=req.window_sec,
            hop_sec=req.hop_sec,
            beats_per_window=int(req.bars_per_window) * int(req.beats_per_bar),
            beat_hop=req.beat_hop,
            event_sub_mode=req.event_sub_mode,  # type: ignore[arg-type]
            smoothing_sigma_frames=req.smoothing_sigma_frames,
            peak_prominence=req.peak_prominence,
            min_window_sec=req.min_window_sec,
            max_window_sec=req.max_window_sec,
            custom_intervals=req.custom_intervals,
        )
        f_res = analyze_windows_fourier(
            entry,
            windows,
            aggregation=req.aggregation,  # type: ignore[arg-type]
            norm=req.norm,  # type: ignore[arg-type]
            semitone_shift=req.semitone_shift,
            include_multi_tuning=req.include_multi_tuning,
        )
        full_res = analyze_windows_tonality_and_harmony(
            entry,
            windows,
            f_res,
            hmm_self_transition_prob=req.hmm_self_transition_prob,
            semitone_shift=req.semitone_shift,
        )
        elapsed_ms = (time.perf_counter() - t0) * 1000.0
        full_res["compute_latency_ms"] = round(elapsed_ms, 3)

        self.sessions[entry.audio_id] = {
            "entry": entry,
            "analysis": full_res,
            "last_request": req.dict(),
        }
        self.active_audio_id = entry.audio_id

        multi_entries = [
            (aid, s["entry"].file_name, s["analysis"])
            for aid, s in self.sessions.items()
        ]
        views_payload = build_six_views_payload(
            cache_entry=entry,
            analysis_result=full_res,
            selected_window_id=req.selected_window_id,
            multi_audio_entries=multi_entries,
        )
        return {
            "audio_id": entry.audio_id,
            "file_name": entry.file_name,
            "file_path": entry.file_path,
            "sr": entry.sr,
            "duration_sec": round(entry.duration_sec, 4),
            "compute_latency_ms": round(elapsed_ms, 3),
            "n_windows": len(full_res["windows"]),
            "analysis": full_res,
            "views": views_payload,
        }


def create_app() -> FastAPI:
    """Create and configure the FastAPI application instance."""
    app = FastAPI(
        title="Tethys Harmony Studio API",
        version="1.0.0",
        description="Interactive Fourier balance analysis, tonality tracking, and melody generation",
    )
    app.add_middleware(
        CORSMiddleware,
        allow_origins=["*"],
        allow_credentials=False,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    state = StudioSessionState()
    app.state.studio = state

    STATIC_DIR.mkdir(parents=True, exist_ok=True)
    app.mount("/static", StaticFiles(directory=str(STATIC_DIR)), name="static")

    @app.get("/", response_class=HTMLResponse)
    def serve_index() -> HTMLResponse:
        index_file = STATIC_DIR / "index.html"
        if index_file.exists():
            return HTMLResponse(index_file.read_text(encoding="utf-8"))
        return HTMLResponse("<h1>Tethys Harmony Studio Backend Running</h1>")

    @app.get("/api/health")
    def get_health() -> Dict[str, Any]:
        env_info = get_active_environment_info()
        return {
            "status": "ok",
            "active_conda": env_info,
            "selected_conda_exe": state.selected_conda_exe,
            "loaded_audio_count": len(state.sessions),
            "active_audio_id": state.active_audio_id,
            "basket_item_count": len(state.basket.get_summary()["items"]),
        }

    @app.get("/api/conda/envs")
    def list_conda_envs() -> Dict[str, Any]:
        envs = discover_conda_environments()
        active = get_active_environment_info()
        env_dicts = []
        for e in envs:
            d = e.to_dict() if hasattr(e, "to_dict") else dict(e)
            d.setdefault("python_exe", d.get("python_executable", ""))
            d.setdefault("name", d.get("env_name", ""))
            env_dicts.append(d)
        return {
            "active_runtime": active,
            "selected_conda_exe": state.selected_conda_exe,
            "environments": env_dicts,
        }

    @app.post("/api/conda/switch")
    def switch_conda_env(req: CondaSwitchRequest) -> Dict[str, Any]:
        try:
            info = validate_conda_python(req.python_exe)
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc
        info_dict = info.to_dict() if hasattr(info, "to_dict") else dict(info)
        if not info_dict.get("exists", True):
            raise HTTPException(status_code=400, detail=f"Python executable not found: {req.python_exe}")
        state.selected_conda_exe = str(info_dict.get("python_exe", info_dict.get("python_executable", req.python_exe)))
        return {
            "status": "switched",
            "selected_environment": info_dict,
        }

    @app.get("/api/audio/examples")
    def list_example_audio() -> Dict[str, Any]:
        examples = []
        if EXAMPLES_DATA_DIR.exists():
            for wav_p in sorted(EXAMPLES_DATA_DIR.glob("*.wav")):
                examples.append({
                    "file_name": wav_p.name,
                    "file_path": str(wav_p),
                    "relative_path": f"examples/data/{wav_p.name}",
                    "size_kb": round(wav_p.stat().st_size / 1024.0, 1),
                })
        loaded = [
            {
                "audio_id": aid,
                "file_name": s["entry"].file_name,
                "duration_sec": round(s["entry"].duration_sec, 3),
                "sr": s["entry"].sr,
                "n_windows": len(s["analysis"]["windows"]),
            }
            for aid, s in state.sessions.items()
        ]
        return {
            "examples": examples,
            "loaded_sessions": loaded,
            "active_audio_id": state.active_audio_id,
        }

    @app.post("/api/audio/load")
    def load_audio_endpoint(req: AudioLoadRequest) -> Dict[str, Any]:
        raw_p = Path(req.file_path)
        if not raw_p.is_absolute():
            candidate = PROJECT_ROOT / raw_p
            if candidate.exists():
                raw_p = candidate
            elif (EXAMPLES_DATA_DIR / raw_p.name).exists():
                raw_p = EXAMPLES_DATA_DIR / raw_p.name
        if not raw_p.is_file():
            raise HTTPException(status_code=404, detail=f"Audio file not found: {req.file_path}")

        entry = state.cache_manager.load_and_cache(raw_p)
        win_req = WindowAnalysisRequest(
            audio_id=entry.audio_id,
            window_mode=req.window_mode,
            window_sec=req.window_sec,
            hop_sec=req.hop_sec,
            include_multi_tuning=req.include_multi_tuning,
        )
        return state.analyze_entry(entry, win_req)

    @app.post("/api/audio/upload")
    async def upload_audio_endpoint(file: UploadFile = File(...)) -> Dict[str, Any]:
        safe_name = Path(file.filename or "uploaded.wav").name
        if not safe_name or safe_name in (".", ".."):
            safe_name = "uploaded.wav"
        dest_path = state._upload_dir / safe_name
        content = await file.read()
        dest_path.write_bytes(content)

        entry = state.cache_manager.load_and_cache(dest_path)
        win_req = WindowAnalysisRequest(audio_id=entry.audio_id)
        return state.analyze_entry(entry, win_req)

    @app.get("/api/audio/stream/{audio_id}")
    def stream_audio(audio_id: str) -> Response:
        if audio_id not in state.sessions:
            raise HTTPException(status_code=404, detail=f"Audio ID {audio_id} not found")
        entry: CachedAudioFeatures = state.sessions[audio_id]["entry"]
        p = Path(entry.file_path)
        if p.exists():
            ext_mime = {
                ".wav": "audio/wav",
                ".mp3": "audio/mpeg",
                ".flac": "audio/flac",
                ".ogg": "audio/ogg",
                ".m4a": "audio/mp4",
            }.get(p.suffix.lower())
            if ext_mime:
                return FileResponse(str(p), media_type=ext_mime, filename=entry.file_name)
        buf = io.BytesIO()
        sf.write(buf, entry.waveform, entry.sr, format="WAV", subtype="PCM_16")
        return Response(content=buf.getvalue(), media_type="audio/wav")

    @app.get("/api/audio/waveform/{audio_id}")
    def get_waveform_slice(
        audio_id: str,
        t_start: float = Query(0.0, ge=0.0),
        t_end: Optional[float] = Query(None),
        target_points: int = Query(1200, ge=100, le=5000),
    ) -> Dict[str, Any]:
        if audio_id not in state.sessions:
            raise HTTPException(status_code=404, detail=f"Audio ID {audio_id} not found")
        entry: CachedAudioFeatures = state.sessions[audio_id]["entry"]
        return entry.get_waveform_slice(t_start=t_start, t_end=t_end, target_points=target_points)

    @app.post("/api/analyze/windows")
    def analyze_windows_endpoint(req: WindowAnalysisRequest) -> Dict[str, Any]:
        target_id = req.audio_id or state.active_audio_id
        if not target_id or target_id not in state.sessions:
            raise HTTPException(status_code=404, detail="No active audio loaded.")
        entry: CachedAudioFeatures = state.sessions[target_id]["entry"]
        return state.analyze_entry(entry, req)

    @app.get("/api/analyze/multi_tuning/{audio_id}/{window_id}")
    def get_window_multi_tuning(audio_id: str, window_id: int) -> Dict[str, Any]:
        if audio_id not in state.sessions:
            raise HTTPException(status_code=404, detail=f"Audio ID {audio_id} not found")
        sess = state.sessions[audio_id]
        entry: CachedAudioFeatures = sess["entry"]
        windows = sess["analysis"]["windows"]
        if not (0 <= window_id < len(windows)):
            raise HTTPException(status_code=404, detail=f"Window ID {window_id} out of range")
        w = windows[window_id]
        mt = compute_multi_tuning_comparison(
            entry,
            f_start=int(w.get("frame_start", w.get("f_start", 0))),
            f_end=int(w.get("frame_end", w.get("f_end", entry.n_frames))),
        )
        w["multi_tuning"] = mt
        return {"audio_id": audio_id, "window_id": window_id, "multi_tuning": mt}

    @app.post("/api/compare/multi")
    def compare_multi_audio_endpoint(req: MultiCompareRequest) -> Dict[str, Any]:
        ids = req.audio_ids or list(state.sessions.keys())
        sess_list = []
        for aid in ids:
            if aid in state.sessions:
                s = state.sessions[aid]
                sess_list.append({
                    "audio_id": aid,
                    "file_name": s["entry"].file_name,
                    "windows": s["analysis"]["windows"],
                })
        return compare_multi_audio_phase_space(sess_list)

    @app.post("/api/windows/filter")
    def filter_windows_endpoint(req: WindowFilterRequest) -> Dict[str, Any]:
        target_id = req.audio_id or state.active_audio_id
        if not target_id or target_id not in state.sessions:
            raise HTTPException(status_code=404, detail="No active audio loaded.")
        windows = state.sessions[target_id]["analysis"]["windows"]
        matched = query_windows_by_criteria(
            windows,
            min_f5_norm=req.min_f5_norm,
            max_f5_norm=req.max_f5_norm,
            min_f4_norm=req.min_f4_norm,
            max_f4_norm=req.max_f4_norm,
            min_f6_norm=req.min_f6_norm,
            min_h_delta=req.min_h_delta,
            max_h_delta=req.max_h_delta,
            target_tonic=req.target_tonic,
            dominant_balance_b=req.dominant_balance_b,
            reliable_only=req.reliable_only,
        )
        return {
            "audio_id": target_id,
            "total_windows": len(windows),
            "matched_count": len(matched),
            "matched_window_ids": [int(w["window_id"]) for w in matched],
            "matched_windows": matched,
        }

    @app.get("/api/basket")
    def get_basket_endpoint() -> Dict[str, Any]:
        return state.basket.get_summary()

    @app.post("/api/basket/add")
    def add_to_basket_endpoint(req: BasketAddRequest) -> Dict[str, Any]:
        target_id = req.audio_id or state.active_audio_id
        if not target_id or target_id not in state.sessions:
            raise HTTPException(status_code=404, detail="Target audio not loaded.")
        sess = state.sessions[target_id]
        windows = sess["analysis"]["windows"]
        if not (0 <= req.window_id < len(windows)):
            raise HTTPException(status_code=404, detail=f"Window {req.window_id} out of range")
        added = state.basket.add_window(
            audio_id=target_id,
            file_name=sess["entry"].file_name,
            window_dict=windows[req.window_id],
            semitone_shift=req.semitone_shift,
            user_note=req.user_note,
        )
        return {
            "added_item": added,
            "basket": state.basket.get_summary(),
        }

    @app.post("/api/basket/transpose")
    def transpose_basket_item_endpoint(req: BasketTransposeRequest) -> Dict[str, Any]:
        try:
            updated = state.basket.transpose_item(req.basket_item_id, req.semitone_shift)
        except KeyError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc
        return {
            "updated_item": updated,
            "basket": state.basket.get_summary(),
        }

    @app.post("/api/basket/remove")
    def remove_from_basket_endpoint(req: BasketRemoveRequest) -> Dict[str, Any]:
        if req.clear_all:
            state.basket.clear()
        elif req.basket_item_id is not None:
            state.basket.remove_item(req.basket_item_id)
        return state.basket.get_summary()

    @app.post("/api/export/{export_type}")
    def export_artifact_endpoint(export_type: str, req: ExportRequest) -> Response:
        exp_key = export_type.lower().strip()
        target_id = req.audio_id or state.active_audio_id

        if req.source == "basket":
            basket_summary = state.basket.get_summary()
            windows = basket_summary["items"]
            if not windows:
                raise HTTPException(status_code=400, detail="Composition basket is empty.")
            base_name = "composition_basket"
            entry: Optional[CachedAudioFeatures] = (
                state.sessions[target_id]["entry"] if (target_id and target_id in state.sessions) else None
            )
            global_summary: Dict[str, Any] = {}
            analysis_res: Dict[str, Any] = {"windows": windows, "global_summary": {}}
        else:
            if not target_id or target_id not in state.sessions:
                raise HTTPException(status_code=404, detail="No active audio session to export.")
            sess = state.sessions[target_id]
            entry = sess["entry"]
            analysis_res = sess["analysis"]
            windows = analysis_res["windows"]
            global_summary = analysis_res.get("global_summary", {})
            base_name = Path(entry.file_name).stem

        if exp_key == "midi":
            midi_bytes = export_windows_to_midi(
                windows,
                bpm=req.bpm,
                voicing_mode=req.voicing_mode,
                scale_guide_mode=req.scale_guide_mode,
            )
            return Response(
                content=midi_bytes,
                media_type="audio/midi",
                headers={"Content-Disposition": f'attachment; filename="{base_name}_harmony.mid"'},
            )

        if exp_key == "musicxml":
            xml_str = export_windows_to_musicxml(windows, title=f"{base_name} Harmonic Lead Sheet")
            return Response(
                content=xml_str.encode("utf-8"),
                media_type="application/vnd.recordare.musicxml+xml",
                headers={"Content-Disposition": f'attachment; filename="{base_name}_leadsheet.musicxml"'},
            )

        if exp_key == "reaper_csv":
            csv_str = export_reaper_regions_csv(windows, color_mode=req.color_mode)
            return Response(
                content=csv_str.encode("utf-8"),
                media_type="text/csv",
                headers={"Content-Disposition": f'attachment; filename="{base_name}_reaper_regions.csv"'},
            )

        if exp_key == "audition_csv":
            csv_str = export_audition_markers_csv(windows)
            return Response(
                content=csv_str.encode("utf-8"),
                media_type="text/csv",
                headers={"Content-Disposition": f'attachment; filename="{base_name}_audition_markers.csv"'},
            )

        if exp_key == "cues_txt":
            txt_str = export_timeline_cues_txt(windows)
            return Response(
                content=txt_str.encode("utf-8"),
                media_type="text/plain",
                headers={"Content-Disposition": f'attachment; filename="{base_name}_timeline_cues.txt"'},
            )

        if exp_key == "cues_json":
            cj_str = export_timeline_cues_json(windows, color_mode=req.color_mode)
            return Response(
                content=cj_str.encode("utf-8"),
                media_type="application/json",
                headers={"Content-Disposition": f'attachment; filename="{base_name}_timeline_cues.json"'},
            )

        if exp_key == "excel":
            xlsx_bytes = export_cue_sheet_excel(windows, global_summary=global_summary)
            return Response(
                content=xlsx_bytes,
                media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                headers={"Content-Disposition": f'attachment; filename="{base_name}_cue_sheet.xlsx"'},
            )

        if exp_key == "csv":
            csv_str = export_cue_sheet_csv(windows)
            return Response(
                content=csv_str.encode("utf-8"),
                media_type="text/csv",
                headers={"Content-Disposition": f'attachment; filename="{base_name}_cue_sheet.csv"'},
            )

        if exp_key == "json":
            json_str = export_cue_sheet_json(windows, global_summary=global_summary)
            return Response(
                content=json_str.encode("utf-8"),
                media_type="application/json",
                headers={"Content-Disposition": f'attachment; filename="{base_name}_cue_sheet.json"'},
            )

        if exp_key == "markdown":
            md_str = export_cue_sheet_markdown(windows)
            return Response(
                content=md_str.encode("utf-8"),
                media_type="text/markdown",
                headers={"Content-Disposition": f'attachment; filename="{base_name}_cue_sheet.md"'},
            )

        if exp_key == "stems_zip":
            if req.source == "basket":
                audio_lookup = {aid: s["entry"] for aid, s in state.sessions.items()}
                if not audio_lookup:
                    raise HTTPException(status_code=400, detail="Audio waveform required for basket stem slicing.")
                zip_bytes = export_basket_stems_to_zip(audio_lookup, windows)
            else:
                if entry is None:
                    raise HTTPException(status_code=400, detail="Audio waveform required for stem slicing.")
                zip_bytes = export_window_stems_to_zip(
                    entry.waveform,
                    entry.sr,
                    windows,
                    audio_name=entry.file_name,
                )
            return Response(
                content=zip_bytes,
                media_type="application/zip",
                headers={"Content-Disposition": f'attachment; filename="{base_name}_stems.zip"'},
            )

        if exp_key in ("figure_png", "figure_svg", "figure_pdf"):
            if entry is None:
                raise HTTPException(status_code=400, detail="Audio session required for figure export.")
            fmt_str = exp_key.replace("figure_", "")
            multi_entries = [
                (aid, s["entry"].file_name, s["analysis"])
                for aid, s in state.sessions.items()
            ]
            fig_bytes = export_publication_figure(
                cache_entry=entry,
                analysis_result=analysis_res,
                fmt=fmt_str,
                dpi=req.dpi,
                theme_name=req.theme_name,
                selected_window_id=req.selected_window_id,
                multi_audio_entries=multi_entries,
            )
            mime_map = {
                "png": "image/png",
                "svg": "image/svg+xml",
                "pdf": "application/pdf",
            }
            return Response(
                content=fig_bytes,
                media_type=mime_map[fmt_str],
                headers={"Content-Disposition": f'attachment; filename="{base_name}_figure.{fmt_str}"'},
            )

        if exp_key == "report_html":
            if entry is None:
                raise HTTPException(status_code=400, detail="Audio session required for HTML report.")
            html_str = export_interactive_html_report(
                cache_entry=entry,
                analysis_result=analysis_res,
                theme_name=req.theme_name,
            )
            return Response(
                content=html_str.encode("utf-8"),
                media_type="text/html",
                headers={"Content-Disposition": f'attachment; filename="{base_name}_report.html"'},
            )

        raise HTTPException(status_code=400, detail=f"Unsupported export_type: {export_type}")

    @app.post("/api/compose/generate")
    def compose_melody_endpoint(req: ComposeMelodyRequest) -> Dict[str, Any]:
        target_id = req.audio_id or state.active_audio_id
        if req.source == "basket":
            windows = state.basket.get_summary()["items"]
            if not windows:
                raise HTTPException(status_code=400, detail="Composition basket is empty.")
        else:
            if not target_id or target_id not in state.sessions:
                raise HTTPException(status_code=404, detail="No active audio loaded.")
            windows = state.sessions[target_id]["analysis"]["windows"]

        morph_deltas = {
            3: req.delta_f3,
            4: req.delta_f4,
            5: req.delta_f5,
            6: req.delta_f6,
        }
        t0 = time.perf_counter()
        comp = generate_fourier_constrained_melody(
            windows,
            variation_mode=req.variation_mode,  # type: ignore[arg-type]
            seed=req.seed,
            contour=req.contour,  # type: ignore[arg-type]
            rhythm_style=req.rhythm_style,  # type: ignore[arg-type]
            bpm=req.bpm,
            transpose_semitones=req.transpose_semitones,
            invert_harmony=req.invert_harmony,
            register_low_midi=req.register_low_midi,
            register_high_midi=req.register_high_midi,
            density_scale=req.density_scale,
            voicing_mode=req.voicing_mode,
            morph_deltas=morph_deltas,
            max_windows=req.max_windows,
        )
        comp["generation_latency_ms"] = round((time.perf_counter() - t0) * 1000.0, 2)
        comp["default_lead_timbre"] = req.lead_timbre
        return state.register_composition(comp, source_audio_id=target_id)

    @app.post("/api/compose/variations")
    def compose_variations_endpoint(req: ComposeVariationsRequest) -> Dict[str, Any]:
        target_id = req.audio_id or state.active_audio_id
        if req.source == "basket":
            windows = state.basket.get_summary()["items"]
            if not windows:
                raise HTTPException(status_code=400, detail="Composition basket is empty.")
        else:
            if not target_id or target_id not in state.sessions:
                raise HTTPException(status_code=404, detail="No active audio loaded.")
            windows = state.sessions[target_id]["analysis"]["windows"]

        morph_deltas = {
            3: req.delta_f3,
            4: req.delta_f4,
            5: req.delta_f5,
            6: req.delta_f6,
        }
        batch = generate_variation_batch(
            windows,
            n_variations=req.n_variations,
            base_seed=req.base_seed,
            variation_mode=req.variation_mode,  # type: ignore[arg-type]
            bpm=req.bpm,
            morph_deltas=morph_deltas,
        )
        registered = [state.register_composition(c, source_audio_id=target_id) for c in batch]
        if registered:
            state.active_composition_id = registered[0]["composition_id"]
        return {
            "n_variations": len(registered),
            "active_composition_id": state.active_composition_id,
            "variations": registered,
        }

    @app.get("/api/compose/audio/{composition_id}")
    def stream_synthesized_composition(
        composition_id: str,
        lead_timbre: str = Query("concert_piano"),
        mix_mode: str = Query("full_arrangement"),
        sr: int = Query(22050, ge=16000, le=48000),
        download: bool = Query(False),
    ) -> Response:
        if composition_id not in state.compositions:
            raise HTTPException(status_code=404, detail=f"Composition {composition_id} not found.")
        comp = state.compositions[composition_id]
        cache_key = (composition_id, lead_timbre, mix_mode, int(sr))
        wav_bytes = state.composition_audio_cache.get(cache_key)

        if wav_bytes is None:
            src_y = None
            src_sr = None
            src_aid = comp.get("source_audio_id")
            if mix_mode == "duet_with_source" and src_aid and src_aid in state.sessions:
                src_entry: CachedAudioFeatures = state.sessions[src_aid]["entry"]
                src_y = src_entry.waveform
                src_sr = src_entry.sr

            wav_bytes, _, _ = synthesize_composition_audio(
                comp,
                sr=int(sr),
                lead_timbre=lead_timbre,  # type: ignore[arg-type]
                mix_mode=mix_mode,  # type: ignore[arg-type]
                source_waveform=src_y,
                source_sr=src_sr,
            )
            state.composition_audio_cache[cache_key] = wav_bytes

        headers: Dict[str, str] = {}
        if download:
            headers["Content-Disposition"] = (
                f'attachment; filename="{composition_id}_{lead_timbre}_{mix_mode}.wav"'
            )
        return Response(content=wav_bytes, media_type="audio/wav", headers=headers)

    @app.get("/api/compose/export/{composition_id}/{fmt}")
    def export_composition_artifact(
        composition_id: str,
        fmt: str,
        lead_timbre: str = Query("concert_piano"),
    ) -> Response:
        if composition_id not in state.compositions:
            raise HTTPException(status_code=404, detail=f"Composition {composition_id} not found.")
        comp = state.compositions[composition_id]
        key = fmt.lower().strip()

        if key == "midi":
            mid_b = export_composition_to_midi(comp)
            return Response(
                content=mid_b,
                media_type="audio/midi",
                headers={"Content-Disposition": f'attachment; filename="{composition_id}_melody.mid"'},
            )
        if key == "musicxml":
            xml_s = export_composition_to_musicxml(comp)
            return Response(
                content=xml_s.encode("utf-8"),
                media_type="application/vnd.recordare.musicxml+xml",
                headers={"Content-Disposition": f'attachment; filename="{composition_id}_melody.musicxml"'},
            )
        if key in ("wav_full", "wav_melody", "wav_backing", "wav_duet"):
            mode_map = {
                "wav_full": "full_arrangement",
                "wav_melody": "melody_solo",
                "wav_backing": "backing_only",
                "wav_duet": "duet_with_source",
            }
            return stream_synthesized_composition(
                composition_id=composition_id,
                lead_timbre=lead_timbre,
                mix_mode=mode_map[key],
                sr=44100,
                download=True,
            )
        if key == "json":
            import json
            return Response(
                content=json.dumps(comp, indent=2, ensure_ascii=True).encode("utf-8"),
                media_type="application/json",
                headers={"Content-Disposition": f'attachment; filename="{composition_id}_blueprint.json"'},
            )
        raise HTTPException(status_code=400, detail=f"Unsupported composition export format: {fmt}")

    @app.post("/api/composer/probe")
    def composer_probe_endpoint(req: ComposerProbeRequest) -> Dict[str, Any]:
        try:
            return probe_balance(
                req.pc_weights,
                req.target_forces_norm,
                rotate_semitones=req.rotate_semitones,
                seed=req.seed,
            )
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc))

    @app.post("/api/composer/range")
    def composer_range_endpoint(req: ComposerRangeRequest) -> Dict[str, Any]:
        target_id = req.audio_id or state.active_audio_id
        if not target_id or target_id not in state.sessions:
            raise HTTPException(status_code=404, detail="No active audio loaded.")
        sess = state.sessions[target_id]
        try:
            out = summarize_time_range(sess["analysis"]["windows"], req.start_sec, req.end_sec)
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc))
        out["audio_id"] = target_id
        out["file_name"] = sess["entry"].file_name
        return out

    def _chord_model_public(m: Dict[str, Any]) -> Dict[str, Any]:
        keys = ("id", "kind", "name", "n_files", "n_segments", "n_transitions", "n_chord_changes",
                "segment_beats", "pseudo_count", "failed_files")
        return {k: m.get(k) for k in keys}

    @app.get("/api/composer/chord_models")
    def composer_chord_models_endpoint() -> Dict[str, Any]:
        return {
            "defaults": {
                "hold_prob": chord_markov.DEFAULT_HOLD_PROB,
                "dominant_share": chord_markov.DEFAULT_DOMINANT_SHARE,
                "substitute_share": chord_markov.DEFAULT_SUBSTITUTE_SHARE,
            },
            "learned": [_chord_model_public(m) for m in state.chord_models.values()],
        }

    @app.post("/api/composer/chord_model/table")
    def composer_chord_table_endpoint(cfg: ChordModelSettings) -> Dict[str, Any]:
        try:
            resolved = state.resolve_chord_model(cfg)
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc))
        if resolved is None:
            raise HTTPException(status_code=400, detail="The chord model is off.")
        return {"info": resolved["info"], "table": resolved["table"], "rows": chord_markov.table_rows(resolved["table"])}

    @app.post("/api/composer/chord_model/learn")
    async def composer_chord_learn_endpoint(
        files: List[UploadFile] = File(...),
        name: str = Form(""),
        segment_beats: float = Form(2.0),
    ) -> Dict[str, Any]:
        # Interactive learning is for a handful of pieces; a large corpus is trained with
        # `python -m tethys_harmony_studio.engine.chord_markov` and imported as JSON.
        max_files, max_bytes = 200, 8 * 1024 * 1024
        if len(files) > max_files:
            raise HTTPException(status_code=400, detail=f"At most {max_files} files per upload.")
        if not (0.25 <= float(segment_beats) <= 16.0):
            raise HTTPException(status_code=400, detail="segment_beats must lie between 0.25 and 16.")
        midi: List[Tuple[str, bytes]] = []
        imported: List[Dict[str, Any]] = []
        for f in files:
            fname = Path(f.filename or "file").name
            data = await f.read()
            if len(data) > max_bytes:
                raise HTTPException(status_code=400, detail=f"{fname} is larger than 8 MB.")
            if fname.lower().endswith(".json"):
                try:
                    payload = json.loads(data.decode("utf-8"))
                    if not payload.get("name"):
                        payload["name"] = Path(fname).stem
                    imported.append(state.add_chord_model(chord_markov.model_from_json(payload)))
                except (ValueError, UnicodeDecodeError, AttributeError) as exc:
                    raise HTTPException(status_code=400, detail=f"{fname}: {exc}")
            else:
                midi.append((fname, data))
        if midi:
            try:
                model = chord_markov.learn_model(midi, name=name, segment_beats=float(segment_beats))
            except ValueError as exc:
                raise HTTPException(status_code=400, detail=str(exc))
            imported.append(state.add_chord_model(model))
        if not imported:
            raise HTTPException(status_code=400, detail="No MIDI or chord model file was sent.")
        return {"added": [_chord_model_public(m) for m in imported],
                "learned": [_chord_model_public(m) for m in state.chord_models.values()]}

    @app.get("/api/composer/chord_model/{model_id}/export")
    def composer_chord_export_endpoint(model_id: str) -> Response:
        if model_id not in state.chord_models:
            raise HTTPException(status_code=404, detail="Chord model not found.")
        body = json.dumps({k: v for k, v in state.chord_models[model_id].items() if k != "id"})
        headers = {"Content-Disposition": f'attachment; filename="chord_model_{model_id}.json"'}
        return Response(content=body, media_type="application/json", headers=headers)

    @app.delete("/api/composer/chord_model/{model_id}")
    def composer_chord_delete_endpoint(model_id: str) -> Dict[str, Any]:
        state.chord_models.pop(model_id, None)
        return {"learned": [_chord_model_public(m) for m in state.chord_models.values()]}

    @app.post("/api/composer/generate")
    def composer_generate_endpoint(req: ComposerGenerateRequest) -> Dict[str, Any]:
        plan = [sec.dict() for sec in req.sections]
        for sec in plan:
            if sec["kind"] != "manual" and not sec.get("audio_id"):
                sec["audio_id"] = state.active_audio_id
        lookup = {aid: s["analysis"]["windows"] for aid, s in state.sessions.items()}
        t0 = time.perf_counter()
        try:
            comp = compose_sections(
                plan,
                lookup,
                bpm=req.bpm,
                seed=req.seed,
                voicing_mode=req.voicing_mode,
                chord_model=state.resolve_chord_model(req.chord) if req.chord else None,
            )
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc))
        for meta in comp["sections"]:
            aid = meta.get("audio_id")
            meta["file_name"] = state.sessions[aid]["entry"].file_name if aid in state.sessions else None
        comp["generation_latency_ms"] = round((time.perf_counter() - t0) * 1000.0, 2)
        comp["default_lead_timbre"] = req.lead_timbre
        active_before = state.active_composition_id
        # The piece has its own clock, so it is never mixed with a source recording.
        out = state.register_composition(comp, source_audio_id=None)
        # Keep the listening page's active composition untouched.
        state.active_composition_id = active_before
        return out

    return app


app = create_app()
