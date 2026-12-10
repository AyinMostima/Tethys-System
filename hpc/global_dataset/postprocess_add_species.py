"""
postprocess_add_species.py
===========================
Post-processing script for the global bird species dataset.

After Tethys finishes, the master_analysis_results contains filenames like:
  Aegithalos_glaucogularis__Silver-throated_Bushtit___XC128225_00010101_000000.wav

This script:
  1. Loads the master results (pkl or xlsx)
  2. Extracts the XC ID from each filename (e.g. "XC128225" -> "128225")
  3. Loads df_dataset.joblib (the full Xeno-Canto metadata table)
  4. Joins on XC ID to add rich metadata columns:
     - Taxonomy: gen, sp, ssp, en (English name)
     - Recording: lat, lng, alt, cnt (country), loc (location), rec (recordist)
     - Context: type (call/song), sex, stage, method, q (quality), date, time
     - Technical: smp (sample rate), dvc (device), mic (microphone)
     - Additional: bird-seen, playback-used, rmk (remarks), also (other sp.)
  5. Also keeps the filename-parsed species for fallback
  6. Saves enhanced results as:
     - global_dataset_results_with_species.pkl
     - global_dataset_results_with_species.xlsx

Usage:
  python postprocess_add_species.py [--output-dir ./output] [--metadata /path/to/df_dataset.joblib]
"""

import argparse
import sys
from pathlib import Path


def extract_xc_id_from_filename(filename):
    """Extract XC numeric ID from preprocessed filename.

    Expected format:
      {species_safe}___{XC_ID}_{dummy_date}_{dummy_time}.wav

    The XC_ID may be followed by additional text separated by hyphens,
    e.g., "XC949240-Fuligulemorillon_31102024_..." -> 949240

    Parameters
    ----------
    filename : str
        The filename (with or without extension).

    Returns
    -------
    int or None
        The numeric XC ID, or None if parsing fails.
    """
    import re

    stem = Path(filename).stem

    # Split on triple underscore separator
    parts = stem.split("___")
    if len(parts) < 2:
        return None

    remainder = parts[1]

    # remainder: "XC128225_00010101_000000"
    # or:        "XC949240-Fuligulemorillon_31102024_OuessantLampaul-22h30_00010101_000000"
    # or:        "_XC12345_00010101_000000" (when species folder has trailing underscore)
    # Extract XC ID: find "XC" followed by digits anywhere in the string
    match = re.search(r'XC(\d+)', remainder, re.IGNORECASE)
    if match:
        return int(match.group(1))

    # Fallback: try to extract any digits
    match = re.search(r'(\d{4,})', remainder)
    if match:
        return int(match.group(1))

    return None


def parse_species_from_filename(filename):
    """Fallback: parse species info from preprocessed filename.

    Parameters
    ----------
    filename : str
        The filename.

    Returns
    -------
    dict
        Keys: species_scientific, species_common
    """
    stem = Path(filename).stem
    parts = stem.split("___")
    if len(parts) < 2:
        return {"species_scientific": "Unknown", "species_common": "Unknown"}

    species_part = parts[0]
    tokens = species_part.split("_")
    if len(tokens) >= 2:
        species_scientific = " ".join(tokens[:2])
        species_common = " ".join(tokens[2:]) if len(tokens) > 2 else ""
    else:
        species_scientific = species_part.replace("_", " ")
        species_common = ""

    return {
        "species_scientific": species_scientific,
        "species_common": species_common,
    }


def main():
    parser = argparse.ArgumentParser(
        description="Add species info + XC metadata to Tethys global dataset results"
    )
    parser.add_argument(
        "--output-dir", "-o",
        default="./output",
        help="Tethys output directory containing master results (default: ./output)"
    )
    parser.add_argument(
        "--metadata", "-m",
        default=None,
        help="Path to df_dataset.joblib (Xeno-Canto metadata table). "
             "If not specified, searches common locations."
    )
    args = parser.parse_args()

    output_dir = Path(args.output_dir).resolve()

    # -----------------------------------------------------------------
    # Step 1: Find and load master results
    # -----------------------------------------------------------------
    pkl_candidates = sorted(output_dir.rglob("master_analysis_results.pkl"))
    xlsx_candidates = sorted(output_dir.rglob("master_analysis_results.xlsx"))

    if not pkl_candidates and not xlsx_candidates:
        print(f"[ERROR] No master_analysis_results found in: {output_dir}")
        print("  Make sure Tethys analysis has completed before running post-processing.")
        sys.exit(1)

    import pandas as pd
    import joblib

    if pkl_candidates:
        master_path = pkl_candidates[-1]
        print(f"Loading Tethys results: {master_path}")
        df = pd.read_pickle(str(master_path))
    else:
        master_path = xlsx_candidates[-1]
        print(f"Loading Tethys results: {master_path}")
        df = pd.read_excel(str(master_path))

    print(f"  Rows: {len(df)}, Columns: {len(df.columns)}")

    if "file" not in df.columns:
        print("[ERROR] 'file' column not found in master results")
        sys.exit(1)

    # -----------------------------------------------------------------
    # Step 2: Extract XC ID from filenames
    # -----------------------------------------------------------------
    df["xc_id"] = df["file"].apply(extract_xc_id_from_filename)
    matched_count = df["xc_id"].notna().sum()
    print(f"  Extracted XC IDs: {matched_count}/{len(df)}")

    # Also parse species from filename as fallback
    species_fallback = df["file"].apply(parse_species_from_filename).apply(pd.Series)

    # -----------------------------------------------------------------
    # Step 3: Load df_dataset.joblib (XC metadata)
    # -----------------------------------------------------------------
    metadata_path = None

    if args.metadata:
        metadata_path = Path(args.metadata).resolve()
    else:
        # Search common locations
        search_paths = [
            Path.home() / "globaldataset" / "df_dataset.joblib",
            Path.home() / "globaldataset" / "data" / "df_dataset.joblib",
            Path.cwd() / "df_dataset.joblib",
            Path.cwd().parent / "df_dataset.joblib",
        ]
        for sp in search_paths:
            if sp.exists():
                metadata_path = sp
                break

    if metadata_path and metadata_path.exists():
        print(f"Loading XC metadata: {metadata_path}")
        df_meta = joblib.load(str(metadata_path))
        print(f"  Metadata rows: {len(df_meta)}, Columns: {len(df_meta.columns)}")

        # Ensure 'id' column is int for joining
        if "id" in df_meta.columns:
            df_meta["id"] = pd.to_numeric(df_meta["id"], errors="coerce")
        else:
            print("  [WARNING] 'id' column not found in metadata, trying 'realfilename'")
            if "realfilename" in df_meta.columns:
                # realfilename is like "XC949240" -> extract numeric part
                df_meta["id"] = df_meta["realfilename"].str.replace(
                    "XC", "", regex=False
                ).apply(pd.to_numeric, errors="coerce")

        # Select columns to merge (skip URL/image/internal cols)
        # Columns from df_dataset that provide useful scientific/recording context
        merge_cols = [
            "id",       # join key
            "gen",      # genus
            "sp",       # species
            "ssp",      # subspecies
            "en",       # English name
            "cnt",      # country
            "loc",      # location description
            "lat",      # latitude
            "lng",      # longitude
            "alt",      # altitude (meters)
            "type",     # vocalization type (call, song, nocturnal flight call, etc.)
            "sex",      # sex of the bird
            "stage",    # life stage (adult, juvenile, uncertain)
            "method",   # recording method
            "q",        # quality rating (A/B/C/D/E)
            "length",   # recording length
            "time",     # recording time
            "date",     # recording date
            "rec",      # recordist name
            "smp",      # sample rate
            "dvc",      # recording device
            "mic",      # microphone
            "rmk",      # remarks
            "bird-seen",     # was bird seen
            "playback-used", # was playback used
            "also",          # other species heard
        ]

        # Only keep columns that actually exist in metadata
        available_cols = [c for c in merge_cols if c in df_meta.columns]
        missing_cols = [c for c in merge_cols if c not in df_meta.columns]
        if missing_cols:
            print(f"  [INFO] Metadata columns not found (skipped): {missing_cols}")

        df_meta_subset = df_meta[available_cols].copy()

        # Rename 'id' to 'xc_id' for join, and prefix metadata cols to
        # avoid collision with Tethys output columns
        rename_map = {"id": "xc_id"}
        # Prefix metadata columns with "xc_" to distinguish from Tethys columns
        # But keep intuitive names for key columns
        meta_rename = {
            "gen": "xc_genus",
            "sp": "xc_species",
            "ssp": "xc_subspecies",
            "en": "xc_english_name",
            "cnt": "xc_country",
            "loc": "xc_location",
            "lat": "xc_lat",
            "lng": "xc_lng",
            "alt": "xc_altitude",
            "type": "xc_vocalization_type",
            "sex": "xc_sex",
            "stage": "xc_life_stage",
            "method": "xc_method",
            "q": "xc_quality",
            "length": "xc_duration",
            "time": "xc_recording_time",
            "date": "xc_recording_date",
            "rec": "xc_recordist",
            "smp": "xc_sample_rate",
            "dvc": "xc_device",
            "mic": "xc_microphone",
            "rmk": "xc_remarks",
            "bird-seen": "xc_bird_seen",
            "playback-used": "xc_playback_used",
            "also": "xc_other_species",
        }
        rename_map.update({k: v for k, v in meta_rename.items() if k in available_cols})
        df_meta_subset = df_meta_subset.rename(columns=rename_map)

        # CRITICAL: Deduplicate metadata by xc_id to prevent row multiplication
        # (some datasets may have duplicate entries for the same recording)
        n_before = len(df_meta_subset)
        df_meta_subset = df_meta_subset.drop_duplicates(subset=["xc_id"], keep="first")
        n_after = len(df_meta_subset)
        if n_before != n_after:
            print(f"  [INFO] Removed {n_before - n_after} duplicate XC IDs from metadata")

        # Merge
        n_rows_before = len(df)
        df = df.merge(df_meta_subset, on="xc_id", how="left")
        n_rows_after = len(df)
        if n_rows_before != n_rows_after:
            print(f"  [WARNING] Row count changed after merge: {n_rows_before} -> {n_rows_after}")
            print(f"  This may indicate duplicate xc_ids. Keeping first match only.")
            df = df.drop_duplicates(subset=["file"], keep="first")
        merged_count = df[
            [c for c in df_meta_subset.columns if c != "xc_id"]
        ].notna().any(axis=1).sum()
        print(f"  Successfully merged metadata for {merged_count}/{len(df)} files")

        # Use metadata species as primary, filename-parsed as fallback
        genus_col = df["xc_genus"].fillna("") if "xc_genus" in df.columns else pd.Series("", index=df.index)
        sp_col = df["xc_species"].fillna("") if "xc_species" in df.columns else pd.Series("", index=df.index)
        df["species_scientific"] = (genus_col + " " + sp_col).str.strip()
        # Fill gaps with filename-parsed values
        mask_empty = df["species_scientific"] == ""
        df.loc[mask_empty, "species_scientific"] = species_fallback.loc[mask_empty, "species_scientific"]

        if "xc_english_name" in df.columns:
            df["species_common"] = df["xc_english_name"].fillna(species_fallback["species_common"])
        else:
            df["species_common"] = species_fallback["species_common"]

        use_metadata = True
    else:
        print("[WARNING] df_dataset.joblib not found. Using filename-based species only.")
        if args.metadata:
            print(f"  Specified path: {metadata_path}")
        else:
            print("  Searched common locations (~/globaldataset/, cwd, etc.)")
        df["species_scientific"] = species_fallback["species_scientific"]
        df["species_common"] = species_fallback["species_common"]
        use_metadata = False

    # -----------------------------------------------------------------
    # Step 4: Reorder columns for readability
    # -----------------------------------------------------------------
    # Priority order: species info -> recording context -> XC metadata -> Tethys metrics
    priority_cols = ["species_scientific", "species_common", "xc_id"]

    if use_metadata:
        context_cols = [
            "xc_vocalization_type", "xc_sex", "xc_life_stage", "xc_quality",
            "xc_lat", "xc_lng", "xc_altitude", "xc_country", "xc_location",
            "xc_recording_date", "xc_recording_time", "xc_duration",
            "xc_recordist", "xc_sample_rate", "xc_device", "xc_microphone",
            "xc_bird_seen", "xc_playback_used", "xc_other_species", "xc_remarks",
            "xc_genus", "xc_species", "xc_subspecies", "xc_english_name", "xc_method",
        ]
        context_cols = [c for c in context_cols if c in df.columns]
    else:
        context_cols = []

    # file column
    file_cols = ["file"]

    # All remaining Tethys metric columns
    all_priority = priority_cols + context_cols + file_cols
    other_cols = [c for c in df.columns if c not in all_priority]
    df = df[priority_cols + context_cols + file_cols + other_cols]

    # -----------------------------------------------------------------
    # Step 5: Save enhanced results
    # -----------------------------------------------------------------
    save_dir = master_path.parent
    pkl_out = save_dir / "global_dataset_results_with_species.pkl"
    xlsx_out = save_dir / "global_dataset_results_with_species.xlsx"

    df.to_pickle(str(pkl_out))
    print(f"  Saved: {pkl_out}")

    try:
        df.to_excel(str(xlsx_out), index=False)
        print(f"  Saved: {xlsx_out}")
    except Exception as e:
        print(f"  [WARNING] Excel export failed: {e}")
        csv_out = save_dir / "global_dataset_results_with_species.csv"
        df.to_csv(str(csv_out), index=False)
        print(f"  Saved CSV fallback: {csv_out}")

    # -----------------------------------------------------------------
    # Step 6: Summary statistics
    # -----------------------------------------------------------------
    print("")
    print("=" * 60)
    print("POST-PROCESSING COMPLETE")
    print("=" * 60)
    print(f"  Total files:       {len(df)}")
    print(f"  Unique species:    {df['species_scientific'].nunique()}")
    print(f"  Total columns:     {len(df.columns)}")
    if use_metadata:
        print(f"  Metadata columns:  {len(context_cols)} from df_dataset.joblib")
        print(f"  Metadata match:    {merged_count}/{len(df)} files")
        if "xc_quality" in df.columns:
            qcounts = df["xc_quality"].value_counts().to_dict()
            print(f"  Quality dist:      {qcounts}")
        if "xc_vocalization_type" in df.columns:
            vcounts = df["xc_vocalization_type"].value_counts().head(5).to_dict()
            print(f"  Top voc. types:    {vcounts}")
    print(f"  Output:            {pkl_out.name}")
    print("=" * 60)


if __name__ == "__main__":
    main()
