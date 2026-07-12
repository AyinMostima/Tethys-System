"""Quick HMM fix verification: does p derived from target_dur=1.0 + T=1.0 produce changes?"""
import sys, os, json
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
import warnings; warnings.filterwarnings("ignore")
os.environ["TF_CPP_MIN_LOG_LEVEL"] = "3"

import numpy as np
import librosa
from pathlib import Path

out = []
def log(msg): out.append(str(msg))

DATA_DIR = Path(__file__).parent.parent / "examples" / "data"
wav = sorted(DATA_DIR.glob("*.wav"))[0]
y, sr = librosa.load(str(wav), sr=22050)
dur = len(y)/sr
log(f"File: {wav.name}, dur={dur:.1f}s")

hop = 512
chroma = librosa.feature.chroma_stft(y=y, sr=sr, hop_length=hop, n_fft=4096)
T = chroma.shape[1]
frame_dur = hop / sr

from tethys_system.analyzer.chord import generate_chord_templates, CHORD_LABELS
templates = generate_chord_templates(a=0.6, nonchord=False)
n_ch = templates.shape[1]

# L2 norm + template match
eps = 1e-6
cn = np.maximum(np.linalg.norm(chroma, axis=0, keepdims=True), eps)
cu = chroma / cn
sim = np.dot(templates.T, cu)

# Argmax baseline
argmax_idx = np.argmax(sim, axis=0)
argmax_ch = np.sum(np.diff(argmax_idx) != 0)
log(f"Argmax (raw): changes={argmax_ch}, unique={len(np.unique(argmax_idx))}, rate={argmax_ch/dur:.2f}Hz")

from tethys_system.core.hmm_utils import (
    softmax_stable, uniform_transition_matrix, apply_observation_smoothing,
    viterbi_decode, create_initial_distribution
)

# NEW config: target_dur=1.0 -> p = 1 - frame_dur/1.0
p_new = max(0.5, min(0.9999, 1.0 - frame_dur / 1.0))
log(f"frame_dur={frame_dur:.4f}s, p_new={p_new:.6f}")
log(f"expected_chord_dur={frame_dur/(1-p_new):.2f}s")

# Test matrix: p x temperature
for p in [p_new, 0.95, 0.90, 0.85]:
    for temp in [0.5, 1.0, 1.5, 2.0]:
        obs = apply_observation_smoothing(sim, method="softmax", temperature=temp)
        A = uniform_transition_matrix(self_transition_prob=p, n_states=n_ch)
        C = create_initial_distribution(n_states=n_ch, mode="uniform")
        path = viterbi_decode(A, C, obs)
        ch = np.sum(np.diff(path) != 0)
        uniq = len(np.unique(path))
        mark = " *** NEW CONFIG ***" if (abs(p-p_new)<0.001 and temp==1.0) else ""
        log(f"p={p:.4f} T={temp:.1f}: changes={ch:3d}, unique={uniq:2d}, rate={ch/dur:.2f}Hz{mark}")

# Show the NEW CONFIG chord sequence
obs_new = apply_observation_smoothing(sim, method="softmax", temperature=1.0)
A_new = uniform_transition_matrix(self_transition_prob=p_new, n_states=n_ch)
C_new = create_initial_distribution(n_states=n_ch, mode="uniform")
path_new = viterbi_decode(A_new, C_new, obs_new)
seq = [CHORD_LABELS[i] for i in path_new]
reduced = [seq[0]]
for c in seq[1:]:
    if c != reduced[-1]:
        reduced.append(c)
log(f"NEW CONFIG chord sequence: {' -> '.join(reduced)}")

log_path = os.path.join(os.path.dirname(__file__), "chord_fix_verify.json")
with open(log_path, "w") as f:
    json.dump(out, f, indent=2)
print(f"Saved to {log_path}")
