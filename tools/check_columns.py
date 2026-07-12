import pandas as pd
import sys

pkl_path = r"F:\Homework\soundscape\tethys-dynamics\examples\output\harmonic_niche\data\runs\20260208_233055\master_analysis_results.pkl"
df = pd.read_pickle(pkl_path)

# Filter chord-related and summary columns
targets = ['chord', 'chordtime', 'chord_root_pc', 'chord_quality',
           'chord_sequence_json',
           'summary_change_rate_hz', 'summary_harmonic_entropy',
           'summary_dominant_chord', 'summary_dominant_ratio',
           'summary_overall_quality']

print("=== PKL Column Audit ===")
print(f"Total columns: {len(df.columns)}")
print("")

found_redundant = []
found_correct = []
for c in sorted(df.columns):
    if c in targets:
        found_redundant.append(c)
    elif any(x in c for x in ['chord', 'chordtime', 'summary_', 'dominant', 'change_rate', 'entropy', 'overall_quality']):
        found_correct.append(c)

print(f"REDUNDANT (should NOT exist): {len(found_redundant)}")
for c in found_redundant:
    print(f"  [X] {c}")

print(f"\nCORRECT chord/stats columns: {len(found_correct)}")
for c in found_correct:
    print(f"  [OK] {c}")
