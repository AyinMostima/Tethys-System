"""
postprocess_build_master_table.py
==================================
Phase 3 of the Ecological Station 2026 pipeline: turn the per-shard Tethys
outputs into tidy tables.

run_calculation.py analyses one shard at a time, so results arrive as many
small result sets:

    output/ecostation_2026/<SHARD_ID>/runs/<run_id>/master_analysis_results.pkl

At 170k recordings a single combined table is the wrong default: the CSV runs
to hundreds of MB, Excel cannot open it, and one rebuild has to re-read
everything. So this script writes **one table per device** by default -- each a
few tens of thousands of rows, which is what an analysis actually loads -- plus
an index describing what exists. Month slices and a single combined table are
opt-in.

What it does
------------
  1. Reads the shard manifest to map shard_id -> site_id, so per-device tables
     gather every shard of that device.
  2. Pass 1 walks the shard results to build the union column order and the
     per-shard index (rows, run id, array-valued columns). Column sets differ
     between shards: when BirdNET detects nothing in a file, the all-empty
     bird_*/confidence_* columns are dropped at aggregation time.
  3. Pass 2 processes one device at a time -- concat, reindex onto the union
     column order, derive the time columns from the filename, join the station
     metadata -- then writes that device out and releases it. Peak memory is
     one device, not the whole dataset.
  4. Month slices (--by-month) and the combined table (--combine) are appended
     during pass 2, so neither needs a second read or more memory.

Array-valued columns (med_chord, Onsets, dissonance_over_time, forces_raw_*,
...) hold a list or dict per file. They stay in the per-device .pkl and are
excluded from every CSV/XLSX, where they would expand into unusable cells.

Usage
-----
    python postprocess_build_master_table.py
    python postprocess_build_master_table.py --by-month
    python postprocess_build_master_table.py --combine --excel
    python postprocess_build_master_table.py --sites HW01 SH_GQ_01
    python postprocess_build_master_table.py --export-site-metadata \\
        sample_audio_10/g_2026_site_audio_status.xlsx
"""

import argparse
import json
import os
import re
import sys
from pathlib import Path

SCRIPT_DIR = Path(__file__).parent.resolve()
DEFAULT_OUTPUT_DIR = Path(os.environ.get("TETHYS_ECO_OUTPUT") or (SCRIPT_DIR / "output"))
PROJECT_NAME = "ecostation_2026"
SITE_METADATA_JSON = SCRIPT_DIR / "site_metadata.json"

# Filename contract for this dataset: <DEVICE_ID>_YYYYMMDD_HHMMSS.wav
# DEVICE_ID itself contains underscores (SH_GQ_01), so anchor on the two
# trailing numeric groups instead of splitting on "_".
FILENAME_PATTERN = re.compile(r"^(?P<device>.+)_(?P<date>\d{8})_(?P<time>\d{6})$")

# Identity and context columns, in the order they should lead every table.
LEADING_COLUMNS = [
    "site_id",
    "park",
    "district",
    "urban_gradient",
    "file",
    "record_datetime",
    "record_date",
    "record_time",
    "year",
    "month",
    "day",
    "hour",
    "minute",
    "season",
    "duration_s",
    "shard_id",
    "run_id",
]


# ---------------------------------------------------------------------------
# Site metadata
# ---------------------------------------------------------------------------

def export_site_metadata(xlsx_path: Path, json_path: Path) -> int:
    """Export the device sheet of g_2026_site_audio_status.xlsx to JSON.

    The layout report is the authoritative source for park / district /
    urban-rural gradient. Exporting it once keeps the HPC run independent of
    the workbook, and keeps the values out of hand-typed code.
    """
    import pandas as pd

    sheet = "设备明细"
    frame = pd.read_excel(xlsx_path, sheet_name=sheet, header=3)

    column_map = {
        "设备编号": "device_id",
        "监测点": "park",
        "所在区域": "district",
        "城乡梯度": "urban_gradient",
        "WAV 数量": "expected_wav_count",
        "音频状态": "audio_status",
    }
    missing = [c for c in column_map if c not in frame.columns]
    if missing:
        raise KeyError(f"[ERROR] Sheet '{sheet}' is missing columns: {missing}")

    frame = frame[list(column_map)].rename(columns=column_map)
    frame = frame[frame["device_id"].notna()]

    records = {}
    for row in frame.to_dict(orient="records"):
        device_id = str(row.pop("device_id")).strip()
        count = row.get("expected_wav_count")
        row["expected_wav_count"] = int(count) if pd.notna(count) else 0
        records[device_id] = row

    payload = {
        "_source": str(xlsx_path.name),
        "_sheet": sheet,
        "_description": "Shanghai Ecological Station 2026 device -> park/district/gradient map",
        "devices": records,
    }
    json_path.write_text(
        json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    return len(records)


def load_site_metadata(json_path: Path) -> dict:
    if not json_path.exists():
        print(f"[WARNING] Site metadata not found: {json_path}")
        print("  park / district / urban_gradient will be empty.")
        print("  Regenerate with: --export-site-metadata <g_2026_site_audio_status.xlsx>")
        return {}
    payload = json.loads(json_path.read_text(encoding="utf-8"))
    return payload.get("devices", {})


# ---------------------------------------------------------------------------
# Result discovery
# ---------------------------------------------------------------------------

def load_shard_site_map(output_dir: Path) -> dict:
    """shard_id -> site_id, from the manifest written by run_calculation.py plan.

    Without a manifest (a run done before sharding, or a hand-made directory)
    the shard id is parsed as <SITE>_<NNN>, falling back to the id itself.
    """
    manifest_path = output_dir / "shards" / "manifest.json"
    if not manifest_path.exists():
        print(f"[WARNING] No shard manifest at {manifest_path}; "
              f"deriving site ids from directory names.")
        return {}
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    return {s["shard_id"]: s["site_id"] for s in manifest["shards"]}


def site_of(shard_id: str, shard_site_map: dict) -> str:
    if shard_id in shard_site_map:
        return shard_site_map[shard_id]
    head, _, tail = shard_id.rpartition("_")
    return head if head and tail.isdigit() else shard_id


def collect_result_files(output_dir: Path, all_runs: bool):
    """Return [(shard_id, run_id, pkl_path), ...].

    Run directories are named YYYYMMDD_HHMMSS, so lexical sort == chronological
    sort and the last entry is the latest run of that shard.
    """
    project_dir = output_dir / PROJECT_NAME
    if not project_dir.exists():
        raise FileNotFoundError(f"[ERROR] Project output not found: {project_dir}")

    collected = []
    for shard_dir in sorted(p for p in project_dir.iterdir() if p.is_dir()):
        runs = sorted((shard_dir / "runs").glob("*/master_analysis_results.pkl"))
        if not runs:
            print(f"  [SKIP] {shard_dir.name}: no master_analysis_results.pkl")
            continue
        for pkl in (runs if all_runs else [runs[-1]]):
            collected.append((shard_dir.name, pkl.parent.name, pkl))
    return collected


# ---------------------------------------------------------------------------
# Derived columns
# ---------------------------------------------------------------------------

def parse_filename_fields(filename: str) -> dict:
    """Split <DEVICE_ID>_YYYYMMDD_HHMMSS.wav into its parts.

    Returns empty strings when the name does not follow the contract, so one
    odd file never aborts a 170k-row build. Unparsed names are counted and
    reported at the end.
    """
    stem = Path(str(filename)).stem
    match = FILENAME_PATTERN.match(stem)
    if not match:
        return {"device_from_file": "", "record_date": "", "record_time": ""}
    date = match.group("date")
    time = match.group("time")
    return {
        "device_from_file": match.group("device"),
        "record_date": f"{date[0:4]}-{date[4:6]}-{date[6:8]}",
        "record_time": f"{time[0:2]}:{time[2:4]}:{time[4:6]}",
    }


def build_context_columns(df, devices):
    """Build every derived context column in one frame.

    Returned as a single DataFrame rather than assigned column by column:
    repeated insertion fragments the block manager, which pandas rightly warns
    about at this width. The caller concatenates once.

    'season' uses the standard meteorological definition for the northern
    hemisphere (WMO): spring = Mar-May, summer = Jun-Aug, autumn = Sep-Nov,
    winter = Dec-Feb. No dawn/dusk binning is added here: that depends on
    per-date sunrise/sunset at the site's coordinates, which this table does
    not carry.
    """
    import pandas as pd

    parsed = df["file"].apply(parse_filename_fields).apply(pd.Series)
    stamp = parsed["record_date"] + " " + parsed["record_time"]
    record_datetime = pd.to_datetime(stamp, format="%Y-%m-%d %H:%M:%S", errors="coerce")

    season_map = {
        12: "winter", 1: "winter", 2: "winter",
        3: "spring", 4: "spring", 5: "spring",
        6: "summer", 7: "summer", 8: "summer",
        9: "autumn", 10: "autumn", 11: "autumn",
    }
    month = record_datetime.dt.month
    site_id = df["site_id"]

    context = pd.DataFrame(
        {
            "park": site_id.map(lambda s: devices.get(s, {}).get("park", "")),
            "district": site_id.map(lambda s: devices.get(s, {}).get("district", "")),
            "urban_gradient": site_id.map(
                lambda s: devices.get(s, {}).get("urban_gradient", "")
            ),
            "record_datetime": record_datetime,
            "record_date": parsed["record_date"],
            "record_time": parsed["record_time"],
            "year": record_datetime.dt.year,
            "month": month,
            "day": record_datetime.dt.day,
            "hour": record_datetime.dt.hour,
            "minute": record_datetime.dt.minute,
            "season": month.map(season_map),
        },
        index=df.index,
    )
    return context, parsed


def find_array_columns(df) -> set:
    """Columns holding a list/tuple/dict/set/ndarray in any row."""
    import numpy as np

    array_types = (list, tuple, dict, set, np.ndarray)
    return {
        column for column in df.columns
        if df[column].map(lambda v: isinstance(v, array_types)).any()
    }


# ---------------------------------------------------------------------------
# Streaming CSV append
# ---------------------------------------------------------------------------

class CsvAppender:
    """Append frames to CSV files, writing the header only on first touch.

    Every frame passed in carries the same column order (the union order built
    in pass 1), so appended slices stay aligned.
    """

    def __init__(self):
        self._started = set()

    def append(self, path: Path, frame) -> None:
        path.parent.mkdir(parents=True, exist_ok=True)
        first = path not in self._started
        frame.to_csv(
            str(path),
            index=False,
            encoding="utf-8-sig",
            mode="w" if first else "a",
            header=first,
        )
        self._started.add(path)

    @property
    def paths(self):
        return sorted(self._started)


def _write_index(path: Path, rows, key: str, partial) -> None:
    """Write an index, merging with the existing one on a partial rebuild."""
    import pandas as pd

    frame = pd.DataFrame(rows)
    if partial and path.exists() and not frame.empty:
        previous = pd.read_csv(path, encoding="utf-8-sig")
        if key in previous.columns:
            previous = previous[~previous[key].isin(frame[key])]
            frame = pd.concat([previous, frame], ignore_index=True, sort=False)
            frame = frame.sort_values(key, kind="mergesort").reset_index(drop=True)
    frame.to_csv(str(path), index=False, encoding="utf-8-sig")


# ---------------------------------------------------------------------------
# Main
# ---------------------------------------------------------------------------

def parse_args():
    parser = argparse.ArgumentParser(
        description="Build tidy per-device tables from the sharded Tethys results."
    )
    parser.add_argument("--output-dir", default=str(DEFAULT_OUTPUT_DIR),
                        help="Tethys output directory (default: ./output).")
    parser.add_argument("--sites", nargs="+", default=None,
                        help="Only rebuild these devices (default: all).")
    parser.add_argument("--all-runs", action="store_true",
                        help="Include every run of every shard "
                             "(default: latest run per shard only).")
    parser.add_argument("--by-month", action="store_true",
                        help="Also write one CSV per calendar month across all devices.")
    parser.add_argument("--part-size-gb", type=float, default=3.0,
                        help="Target size of each file in parts/ (default: 3.0 GB, "
                             "0 disables). Devices are packed whole, so a part never "
                             "splits a device. 3.0 puts the current 2.99 GB corpus in "
                             "a single part; 2.5 would leave a 0.52 GB remainder.")
    parser.add_argument("--combine", action="store_true",
                        help="Also write one combined CSV for the whole dataset. "
                             "Hundreds of MB at full scale; the per-device tables "
                             "are the usable form.")
    parser.add_argument("--excel", action="store_true",
                        help="Also write each per-device table as .xlsx.")
    parser.add_argument("--export-site-metadata", metavar="XLSX", default=None,
                        help="Regenerate site_metadata.json from the layout workbook and exit.")
    return parser.parse_args()


def main():
    args = parse_args()

    if args.export_site_metadata:
        xlsx = Path(args.export_site_metadata)
        if not xlsx.is_absolute():
            xlsx = (SCRIPT_DIR / xlsx).resolve()
        if not xlsx.exists():
            raise FileNotFoundError(f"[ERROR] Workbook not found: {xlsx}")
        count = export_site_metadata(xlsx, SITE_METADATA_JSON)
        print(f"[OK] Exported {count} devices -> {SITE_METADATA_JSON}")
        return

    import pandas as pd

    output_dir = Path(args.output_dir)
    if not output_dir.is_absolute():
        output_dir = (SCRIPT_DIR / output_dir).resolve()

    tables_dir = output_dir / "tables"
    by_site_dir = tables_dir / "by_site"
    by_month_dir = tables_dir / "by_month"
    parts_dir = tables_dir / "parts"

    print("=" * 66)
    print("ECOSTATION 2026 - TABLE BUILD")
    print("=" * 66)
    print(f"  Output dir : {output_dir}")
    print(f"  Run scope  : {'all runs' if args.all_runs else 'latest run per shard'}")
    print("-" * 66)

    shard_site_map = load_shard_site_map(output_dir)
    results = collect_result_files(output_dir, args.all_runs)
    if not results:
        print("[ERROR] No master_analysis_results.pkl found. Run run_calculation.py first.")
        sys.exit(1)

    # ---- group shard results by device ----
    per_site = {}
    for shard_id, run_id, pkl in results:
        per_site.setdefault(site_of(shard_id, shard_site_map), []).append(
            (shard_id, run_id, pkl)
        )

    if args.sites:
        wanted = set(args.sites)
        missing = wanted - set(per_site)
        if missing:
            raise ValueError(f"[ERROR] No results for requested devices: {sorted(missing)}")
        # by_month and all_sites_master are cross-device views. Writing them
        # from a subset would overwrite complete files with partial ones, and
        # nothing in the output would show that they are partial.
        if args.by_month or args.combine or args.part_size_gb:
            raise ValueError(
                "[ERROR] --sites cannot be combined with --by-month, --combine or "
                "--part-size-gb: those are whole-dataset views and a subset would "
                "silently replace them with partial files. Rebuild everything, or "
                "pass --part-size-gb 0 to rebuild only the per-device tables."
            )
        per_site = {k: v for k, v in per_site.items() if k in wanted}

    # ---- pass 1: union column order, array columns, shard index ----
    print("  Pass 1: scanning shard results...")
    union_columns = []
    seen_columns = set()
    array_columns = set()
    shard_index = []

    for site_id in sorted(per_site):
        for shard_id, run_id, pkl in per_site[site_id]:
            frame = pd.read_pickle(str(pkl))
            for column in frame.columns:
                if column not in seen_columns:
                    seen_columns.add(column)
                    union_columns.append(column)
            array_columns |= find_array_columns(frame)
            shard_index.append(
                {
                    "site_id": site_id,
                    "shard_id": shard_id,
                    "run_id": run_id,
                    "rows": len(frame),
                    "columns": frame.shape[1],
                    "result_path": str(pkl.relative_to(output_dir)),
                }
            )
            del frame

    # LEADING_COLUMNS are produced here, not by Tethys, so add the ones missing
    # from the union and put the whole block in front.
    for column in LEADING_COLUMNS:
        if column not in seen_columns:
            seen_columns.add(column)
            union_columns.append(column)
    leading = [c for c in LEADING_COLUMNS if c in seen_columns]
    column_order = leading + [c for c in union_columns if c not in leading]
    scalar_order = [c for c in column_order if c not in array_columns]

    print(f"    shards       : {len(shard_index)}")
    print(f"    union columns: {len(column_order)} ({len(array_columns)} array-valued)")

    # ---- pass 2: one device at a time ----
    print("  Pass 2: building tables...")
    devices = load_site_metadata(SITE_METADATA_JSON)
    appender = CsvAppender()
    combined_csv = tables_dir / "all_sites_master.csv"

    # Packing state for parts/: devices go in whole, so a part is closed as soon
    # as adding the next device would overshoot the target. The size used is the
    # by_site CSV that was just written -- the exact bytes this device
    # contributes -- so no estimate is involved.
    part_target = int(args.part_size_gb * 1024 ** 3)
    part_index = 1
    part_bytes = 0
    part_index_rows = []

    site_index = []
    total_rows = 0
    total_unparsed = 0
    total_mismatched = 0
    unmatched_sites = []

    for site_id in sorted(per_site):
        frames = []
        for shard_id, run_id, pkl in per_site[site_id]:
            frame = pd.read_pickle(str(pkl))
            frame["shard_id"] = shard_id
            frame["run_id"] = run_id
            frame["site_id"] = site_id
            frames.append(frame)

        df = pd.concat(frames, axis=0, join="outer", ignore_index=True, sort=False)
        del frames

        if "file" not in df.columns:
            raise KeyError(f"[ERROR] 'file' column missing for device {site_id}")

        context, parsed = build_context_columns(df, devices)
        df = pd.concat([df.drop(columns=context.columns, errors="ignore"), context], axis=1)
        df = df.reindex(columns=column_order)
        df = df.sort_values("record_datetime", kind="mergesort").reset_index(drop=True)

        unparsed = int((parsed["record_date"] == "").sum())
        # The shard directory is authoritative for site_id; the filename prefix
        # is a cross-check that the recording sits under the right device.
        mismatched = int(
            ((parsed["device_from_file"] != "")
             & (parsed["device_from_file"] != site_id)).sum()
        )
        total_unparsed += unparsed
        total_mismatched += mismatched
        if site_id not in devices:
            unmatched_sites.append(site_id)

        # Full fidelity per device, including the array-valued columns.
        by_site_dir.mkdir(parents=True, exist_ok=True)
        pkl_out = by_site_dir / f"{site_id}_master.pkl"
        df.to_pickle(str(pkl_out))

        tidy = df[scalar_order]
        csv_out = by_site_dir / f"{site_id}_master.csv"
        tidy.to_csv(str(csv_out), index=False, encoding="utf-8-sig")
        if args.excel:
            tidy.to_excel(str(by_site_dir / f"{site_id}_master.xlsx"), index=False)

        if args.by_month:
            for period, chunk in tidy.groupby(
                tidy["record_datetime"].dt.to_period("M").astype(str)
            ):
                label = "unknown" if period in ("NaT", "nan") else period
                appender.append(by_month_dir / f"{label}.csv", chunk)

        if part_target:
            device_bytes = csv_out.stat().st_size
            if part_bytes and part_bytes + device_bytes > part_target:
                part_index += 1
                part_bytes = 0
            appender.append(parts_dir / f"part_{part_index:03d}.csv", tidy)
            part_bytes += device_bytes
            part_index_rows.append({
                "part": f"part_{part_index:03d}.csv",
                "site_id": site_id,
                "rows": len(tidy),
                "bytes": device_bytes,
            })

        if args.combine:
            appender.append(combined_csv, tidy)

        detected = int(df["bird_1"].notna().sum()) if "bird_1" in df.columns else 0
        valid = df["record_datetime"].notna()
        site_index.append(
            {
                "site_id": site_id,
                "park": devices.get(site_id, {}).get("park", ""),
                "district": devices.get(site_id, {}).get("district", ""),
                "urban_gradient": devices.get(site_id, {}).get("urban_gradient", ""),
                "shards": len(per_site[site_id]),
                "rows": len(df),
                "birdnet_detected": detected,
                "first_record": str(df.loc[valid, "record_datetime"].min()) if valid.any() else "",
                "last_record": str(df.loc[valid, "record_datetime"].max()) if valid.any() else "",
                "unparsed_filenames": unparsed,
                "prefix_mismatch": mismatched,
            }
        )
        total_rows += len(df)
        print(f"    {site_id:<12} {len(df):>8} rows  "
              f"{len(per_site[site_id]):>3} shard(s)  -> {csv_out.name}")
        del df, tidy

    # ---- indices ----
    tables_dir.mkdir(parents=True, exist_ok=True)
    # A --sites run rebuilds part of by_site/, so the index has to be merged
    # with what is already there; overwriting it would describe two devices
    # while ten tables sit in the directory.
    _write_index(tables_dir / "index_by_site.csv", site_index, "site_id", args.sites)
    _write_index(tables_dir / "index_by_shard.csv", shard_index, "shard_id", args.sites)
    if part_index_rows:
        pd.DataFrame(part_index_rows).to_csv(
            str(tables_dir / "index_by_part.csv"), index=False, encoding="utf-8-sig"
        )

    # ---- report ----
    print("=" * 66)
    print("TABLE BUILD COMPLETE")
    print("=" * 66)
    print(f"  Devices        : {len(site_index)}")
    print(f"  Shards         : {len(shard_index)}")
    print(f"  Files          : {total_rows}")
    print(f"  Table columns  : {len(scalar_order)} scalar "
          f"(+{len(array_columns)} array-valued, .pkl only)")
    print(f"  Per device     : {by_site_dir}")
    if part_index_rows:
        parts = sorted({r["part"] for r in part_index_rows})
        print(f"  Parts          : {parts_dir} ({len(parts)} file(s), "
              f"target {args.part_size_gb:g} GB, devices kept whole)")
        for name in parts:
            path = parts_dir / name
            devices = [r["site_id"] for r in part_index_rows if r["part"] == name]
            print(f"      {name}  {path.stat().st_size / 1024 ** 3:5.2f} GB  "
                  f"{len(devices)} device(s): {', '.join(devices)}")

    if args.by_month:
        months = [p for p in appender.paths if p.parent == by_month_dir]
        print(f"  Per month      : {by_month_dir} ({len(months)} file(s))")
    if args.combine:
        size_mb = combined_csv.stat().st_size / 1e6
        print(f"  Combined       : {combined_csv.name} ({size_mb:.1f} MB)")
    print(f"  Indices        : index_by_site.csv, index_by_shard.csv")
    if total_unparsed:
        print(f"  [WARNING] Filenames not matching <ID>_YYYYMMDD_HHMMSS: {total_unparsed}")
    if total_mismatched:
        print(f"  [WARNING] Filename prefix != device folder: {total_mismatched} file(s)")
    if unmatched_sites:
        print(f"  [WARNING] Devices absent from site_metadata.json: {unmatched_sites}")
    print("=" * 66)


if __name__ == "__main__":
    main()
