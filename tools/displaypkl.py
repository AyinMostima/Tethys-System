"""
displaypkl.py - Auto-detect the latest PKL output and export to Excel.

Scans the examples/output directory tree for the most recent
master_analysis_results.pkl and converts it to an Excel file.
"""
import pandas as pd
from pathlib import Path
import sys

# Auto-detect: find the latest master_analysis_results.pkl under examples/output
project_root = Path(__file__).resolve().parent.parent
output_root = project_root / "examples" / "output"

pkl_files = sorted(
    output_root.rglob("master_analysis_results.pkl"),
    key=lambda p: p.stat().st_mtime,
    reverse=True,
)

if not pkl_files:
    print(f"[ERROR] No master_analysis_results.pkl found under {output_root}")
    sys.exit(1)

pkl_path = pkl_files[0]
out_path = Path(__file__).parent / "analysis_results.xlsx"

print(f"Latest PKL : {pkl_path}")
print(f"Modified   : {pd.Timestamp.fromtimestamp(pkl_path.stat().st_mtime)}")

df = pd.read_pickle(str(pkl_path))
print(f"Loaded     : {len(df)} rows, {len(df.columns)} columns")

try:
    df.to_excel(str(out_path), index=False)
    print(f"Saved to   : {out_path}")
except PermissionError:
    print(f"[ERROR] Cannot write to {out_path}")
    print("        Please close the Excel file first and retry.")
    sys.exit(1)
