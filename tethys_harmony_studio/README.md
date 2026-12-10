# Tethys Harmony Studio

`tethys_harmony_studio` is an interactive web workstation built directly on the `tethys_system` ecoacoustics and music information retrieval (MIR) engine. It supports windowed Fourier balance time-series inspection, multi-level tonality tracking, real-time harmonic audition, and Fourier-constrained composition.

## Quick Start

From the repository root:

```powershell
# Windows launcher (auto-detects the tethys-env Conda environment)
.\tethys_harmony_studio\run_studio.bat

# Cross-platform launch inside tethys-env
conda run --no-capture-output -n tethys-env python tethys_harmony_studio/app.py
```

Override the interpreter path with `TETHYS_PYTHON` or `--conda-env <name_or_path>`, bind a custom port with `--port`, or pass `--no-browser` for headless startup. The server defaults to `http://127.0.0.1:8865` and increments the port automatically if busy.

## 1. Architecture and Runtime Design

### Conda Environment Bridge and Persistent Worker

Scientific computation defaults to the `tethys-env` Conda environment, resolved automatically from `TETHYS_PYTHON`, `CONDA_PREFIX`, `~/.conda/environments.txt`, or `conda info --envs --json`. The bridge in `engine/conda_bridge.py` enumerates available environments and allows runtime interpreter switching from the top bar. When the server already runs inside the selected interpreter, calls execute in-process with zero serialization overhead; cross-environment calls dispatch over a warm JSON-RPC worker daemon (`engine/worker_daemon.py`) so heavy audio libraries stay loaded in memory.

### Reuse of the `tethys_system` Scientific Core

All analysis routines call existing `tethys_system` modules directly instead of duplicating signal-processing code:

- `tethys_system.core.fourier_balance` computes Lewin-Quinn $F(N, b)$ magnitudes, theoretical-maximum normalization, and $H$ metrics (Quinn 2006; Amiot 2016).
- `tethys_system.core.pcset_backend` and `chroma_backend` compute short-time Fourier transform (STFT) power spectra, multi-tuning pitch-class mappings, and chroma matrices.
- `tethys_system.core.tuning_systems` defines `12tet`, `24tet`, `just`, and `pythagorean` tuning systems.
- `tethys_system.analyzer.chord` provides Oudre (2009) harmonic-decay chord templates alongside hidden Markov model (HMM) Viterbi and median-filtered dual-track chord recognition.
- `tethys_system.analyzer.tonnetz` provides Neo-Riemannian P, L, and R transformations and 2D/6D Tonnetz centroid geometry.
- `tethys_system.analyzer.musical` and `core.temporal_event` supply `madmom` beat tracking, global key estimation, and spectral-flux novelty event detection.

### Frontend Views, Prefix-Sum Windowing, and Melody Synthesis

The static frontend under `ui/static/` provides a dark/light dual-theme workspace, a persistent bottom transport bar, English and Simplified Chinese interface switching (`i18n.js`, `composer_i18n.js`), and a listening showcase panel (`showcase.json`) for paper auditory verification.

Upon loading an audio recording, `engine/audio_cache.py` computes the frame-level chroma matrix `(N_pc, T)` and cumulative prefix sums along the time axis once. Adjusting window length $W$ or hop size $H$ re-aggregates all windows in under 10 ms without recomputing STFTs.

The melody generator (`engine/melody_generator.py`) and audio synthesizer (`engine/audio_synthesizer.py`) accept `.wav`, `.mp3`, `.flac`, `.ogg`, and `.m4a` inputs. From per-window $F(12, 1 \dots 6)$ targets, they construct four variation modes: exact iso-balance reconstruction, transposed/inverted realizations preserving magnitude invariance (Quinn 2006; Amiot 2016), homometric Z-set re-harmonizations, and balance morphs. Outputs report per-window balance fidelity, cosine similarity, and root-mean-square error (RMSE) for both melody and full arrangement, with immediate playback and export to 44.1 kHz stereo WAV stems, 5-track MIDI, grand-staff MusicXML 3.1, and JSON blueprints.

### Composer Studio and Chord Transition Model

The top-bar view switcher toggles between Listening and Composer (`?view=compose`). Composer Studio follows four stages: source range selection, a bidirectional Balance Lab (forward pitch-class weights or inverse $F_1$ to $F_6$ solver), sectional arrangement planning, and result playback with structured AI composer prompts (`engine/section_composer.py` and `/api/composer/*`).

An optional first-order Markov chord planner (`engine/chord_markov.py`) selects one major or minor triad per phrase by combining template cosine fit (`generate_chord_templates`) with a 24-triad transition table from either of two sources:

- **Functional root-motion rules** follow Meeus (2000) dominant and subdominant root-motion classes parameterized by dominant share, third/second substitute share, and hold probability.
- **MIDI corpus learning** parses MIDI files via `mido`, segments by fixed beat length, labels chords with the same triad templates, pools counts across all twelve transpositions, and applies Lidstone smoothing. Small batches upload directly in the browser; large corpora train offline via CLI and load as `.json`:

```powershell
python -m tethys_harmony_studio.engine.chord_markov <midi_dir> --out chord_model.json
```

Decoding uses `tethys_system.core.hmm_utils.viterbi_decode` for the maximum-likelihood path or seeded sampling for stochastic realizations. When enabled, the composer computes phrase balance targets on a first pass and synthesizes constrained progressions on a second pass while reporting baseline fidelity alongside the chord-model run.

## 2. Module Map and Automated Tests

| Module Group | Source Files | Test Module |
| :--- | :--- | :--- |
| Conda bridge & cache | `engine/conda_bridge.py`, `engine/worker_daemon.py`, `engine/audio_cache.py` | `tests/harmony_studio/test_conda_and_cache.py` |
| Windowing & Fourier tracker | `engine/window_slicer.py`, `engine/fourier_tracker.py` | `tests/harmony_studio/test_window_and_fourier.py` |
| Tonality, voice leading & basket | `engine/tonality_tracker.py`, `engine/composition_basket.py`, `config/scales_and_modes.py` | `tests/harmony_studio/test_tonality_and_advisor.py` |
| Melody & audio synthesis | `engine/melody_generator.py`, `engine/audio_synthesizer.py` | `tests/harmony_studio/test_melody_and_synthesis.py` |
| Composer & Markov chord planner | `engine/section_composer.py`, `engine/chord_markov.py` | `tests/harmony_studio/test_section_composer.py`, `tests/harmony_studio/test_chord_markov.py` |
| UI server, plots & themes | `ui/server.py`, `ui/plots_builder.py`, `ui/theme.py`, `ui/static/` | `tests/harmony_studio/test_ui_and_server.py` |
| DAW & notation exporters | `exporters/*.py` | `tests/harmony_studio/test_exporters.py` |

## 3. Directory Layout

```text
tethys_harmony_studio/
├── README.md                  # Architecture overview and module map
├── run_studio.bat             # Windows launcher (auto-detects tethys-env)
├── app.py                     # CLI and uvicorn entry point
├── config/                    # Scale and mode templates, default settings
├── engine/                    # Conda bridge, cache, windowing, Fourier, tonality, melody, composer
├── exporters/                 # MIDI, MusicXML, DAW markers, cue sheets, WAV stems, MP4 renderer
└── ui/                        # FastAPI server, figure builder, themes, and static web client
```
