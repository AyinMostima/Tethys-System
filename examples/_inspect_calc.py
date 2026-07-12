"""Temp script to inspect calculation output only."""
import pandas as pd

calc_pkl = r'F:\Homework\soundscape\tethys-dynamics\examples\output\harmonic_niche\data\runs\20260207_233313\master_analysis_results.pkl'
df = pd.read_pickle(calc_pkl)
print(f"Shape: {df.shape[0]} rows x {df.shape[1]} columns")
print()
for i, col in enumerate(df.columns):
    dtype = str(df[col].dtype)
    sample = str(df[col].iloc[0]) if len(df) > 0 else "N/A"
    if len(sample) > 70:
        sample = sample[:70] + "..."
    print(f"  {i:3d}. {col:<50s} [{dtype:<10s}] = {sample}")
