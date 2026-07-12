"""Quick inspector for sensitivity PKL - writes result to _inspect.txt"""
import pandas as pd
import json
import os

PKL = r"hpc\新系统配置文件\sensitivity_JH20241220-2.pkl"
OUT = r"hpc\新系统配置文件\_inspect.txt"

df = pd.read_pickle(PKL)
lines = []

lines.append(f"=== Shape: {len(df)} rows x {len(df.columns)} cols ===")
lines.append("")

# variant_id
if "variant_id" in df.columns:
    vc = df["variant_id"].value_counts()
    lines.append(f"variant_id: {df['variant_id'].nunique()} unique values")
    for v, c in vc.items():
        lines.append(f"  {v}: {c} rows")
    lines.append("")

# audio_file
if "audio_file" in df.columns:
    lines.append(f"audio_file: {df['audio_file'].nunique()} unique")
    lines.append(f"  sample[0]: {df['audio_file'].iloc[0]}")
    lines.append(f"  sample[-1]: {df['audio_file'].iloc[-1]}")
    lines.append("")

# metadata columns
lines.append(f"place: {df['place'].unique().tolist() if 'place' in df.columns else 'N/A'}")
lines.append(f"level: {df['level'].unique().tolist() if 'level' in df.columns else 'N/A'}")
lines.append(f"site_folder: {df['site_folder'].unique().tolist() if 'site_folder' in df.columns else 'N/A'}")
lines.append("")

# _meta and _cfg columns
meta_cols = [c for c in df.columns if c.startswith("_meta")]
cfg_cols = [c for c in df.columns if c.startswith("_cfg")]
lines.append(f"_meta columns ({len(meta_cols)}): {meta_cols}")
lines.append(f"_cfg columns ({len(cfg_cols)}): {cfg_cols}")
lines.append("")

# _meta_overrides samples
if "_meta_overrides" in df.columns:
    lines.append("=== Override samples ===")
    for v in df["_meta_overrides"].dropna().unique()[:5]:
        lines.append(f"  {str(v)[:150]}")
    lines.append("")

# sensitivity_config
if "sensitivity_config" in df.columns:
    val = df["sensitivity_config"].iloc[0]
    lines.append(f"sensitivity_config: {str(val)[:500] if val else 'None'}")
    lines.append("")

# error
if "error" in df.columns:
    n_err = df["error"].notna().sum()
    lines.append(f"error rows: {n_err}/{len(df)}")
    if n_err > 0:
        for e, c in df[df["error"].notna()]["error"].value_counts().head(5).items():
            lines.append(f"  ({c}x) {str(e)[:120]}")
    lines.append("")

# Numeric stats
numeric_cols = [c for c in df.select_dtypes(include="number").columns
                if not c.startswith("_") and c != "level"]
lines.append(f"=== Numeric metrics: {len(numeric_cols)} ===")
if numeric_cols:
    stats = df[numeric_cols[:20]].describe().round(4)
    lines.append(stats.to_string())
    lines.append("")

    # Check for all-NaN or all-zero columns
    all_nan = [c for c in numeric_cols if df[c].isna().all()]
    all_zero = [c for c in numeric_cols if (df[c] == 0).all()]
    if all_nan:
        lines.append(f"ALL NaN columns: {all_nan}")
    if all_zero:
        lines.append(f"ALL ZERO columns: {all_zero}")

# All columns list
lines.append("")
lines.append("=== All columns ===")
for i, c in enumerate(df.columns):
    lines.append(f"  {i:3d}. {c}  ({df[c].dtype})")

with open(OUT, "w", encoding="utf-8") as f:
    f.write("\n".join(lines))
print(f"Written to {OUT}")
