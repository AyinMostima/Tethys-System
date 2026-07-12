"""
Table S0 Parameter Export Tool

Exports all configuration parameters to CSV and Markdown format
for publication supplementary materials (Supplementary Table S0).

Usage:
    python tools/export_params_table_s0.py --config configs/hs_main.json --out_dir outputs/params_table_s0
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any, Dict, List, Tuple


def flatten(d: Dict[str, Any], parent: str = "") -> List[Tuple[str, Any]]:
    """Flatten nested dict to list of (dotted.path, value) pairs."""
    items: List[Tuple[str, Any]] = []
    for k, v in d.items():
        key = f"{parent}.{k}" if parent else str(k)
        if isinstance(v, dict):
            items.extend(flatten(v, key))
        else:
            items.append((key, v))
    return items


def main() -> None:
    ap = argparse.ArgumentParser(
        description="Export config parameters to Table S0 format (CSV + Markdown)"
    )
    ap.add_argument("--config", required=True, help="Path to config.json")
    ap.add_argument("--out_dir", default="outputs/params_table_s0", help="Output directory")
    args = ap.parse_args()

    cfg_path = Path(args.config)
    out_dir = Path(args.out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)

    if not cfg_path.exists():
        raise FileNotFoundError(f"Config file not found: {cfg_path}")

    cfg = json.loads(cfg_path.read_text(encoding="utf-8"))
    flat = flatten(cfg)

    # 1) CSV output
    csv_path = out_dir / "Table_S0_parameters.csv"
    with csv_path.open("w", encoding="utf-8", newline="") as f:
        f.write("parameter,value\n")
        for k, v in sorted(flat, key=lambda x: x[0]):
            # Escape commas in values
            val_str = json.dumps(v, ensure_ascii=False)
            f.write(f"{k},{val_str}\n")

    # 2) Markdown output (can be directly pasted into supplement)
    md_path = out_dir / "Table_S0_parameters.md"
    with md_path.open("w", encoding="utf-8") as f:
        f.write("# Supplementary Table S0 - Analysis Parameters\n\n")
        f.write("This table lists all parameters used in the analysis pipeline.\n\n")
        f.write("| Parameter | Value |\n")
        f.write("|---|---|\n")
        for k, v in sorted(flat, key=lambda x: x[0]):
            val_str = json.dumps(v, ensure_ascii=False) if not isinstance(v, str) else v
            # Escape pipe characters for markdown
            val_str = str(val_str).replace("|", "\\|")
            f.write(f"| `{k}` | `{val_str}` |\n")

    print("Table S0 export complete:")
    print(f"  - CSV: {csv_path.absolute()}")
    print(f"  - Markdown: {md_path.absolute()}")


if __name__ == "__main__":
    main()
