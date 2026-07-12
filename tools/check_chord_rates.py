"""Diagnose median vs HMM chord change rates."""
import pandas as pd

pkl = r"F:\Homework\soundscape\tethys-dynamics\examples\output\harmonic_niche\data\runs\20260208_233055\master_analysis_results.pkl"
df = pd.read_pickle(pkl)

print("=== Chord Change Rate Comparison ===")
print(f"{'File':<30} {'MED rate':<12} {'HMM rate':<12} {'MED uniq':<10} {'HMM uniq':<10}")
print("-" * 74)
for i, row in df.iterrows():
    fname = str(row.get('filename', f'row_{i}'))[-28:]
    med_rate = row.get('med_change_rate_hz', float('nan'))
    hmm_rate = row.get('hmm_change_rate_hz', float('nan'))
    med_chords = row.get('med_chord', [])
    hmm_chords = row.get('hmm_chord', [])
    med_u = len(set(med_chords)) if isinstance(med_chords, list) else 0
    hmm_u = len(set(hmm_chords)) if isinstance(hmm_chords, list) else 0
    print(f"{fname:<30} {med_rate:<12.4f} {hmm_rate:<12.4f} {med_u:<10} {hmm_u:<10}")

print()
print(f"Average MED change rate: {df['med_change_rate_hz'].mean():.4f} Hz")
print(f"Average HMM change rate: {df['hmm_change_rate_hz'].mean():.4f} Hz")
print(f"Ratio MED/HMM: {df['med_change_rate_hz'].mean() / max(df['hmm_change_rate_hz'].mean(), 1e-9):.1f}x")
