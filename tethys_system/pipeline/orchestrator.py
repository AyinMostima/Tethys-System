from pathlib import Path
from typing import List
import pandas as pd
import os
import math
import torch

from tethys_system.utils.checkpoint import CheckpointManager
from tethys_system.utils.config import get_config
from tethys_system.analyzer.acoustic import AcousticAnalyzer
from tethys_system.analyzer.yamnet import YamnetAnalyzer
from tethys_system.analyzer.chord import ChordAnalyzer
from tethys_system.analyzer.birdnet import BirdNetAnalyzer
from tethys_system.analyzer.musical import MusicalAnalyzer
from tethys_system.analyzer.dissonance import DissonanceAnalyzer
from tethys_system.analyzer.tempo import TempoAnalyzer
from tethys_system.analyzer.harmonic_topology_analyzer import HarmonicTopologyAnalyzer
from tethys_system.analyzer.eventfulness_analyzer import EventfulnessAnalyzer
from tethys_system.analyzer.tonnetz import TonnetzAnalyzer
from tethys_system.analyzer.segmented import SegmentedAnalyzer
from tethys_system.utils.run_meta import new_run_id, config_hash, git_commit_short, config_to_dict
import json
import re

# Single source of truth for which "analyzer.<key>" selects which analyzer.
ANALYZER_REGISTRY = {
    "acoustic": AcousticAnalyzer,
    "yamnet": YamnetAnalyzer,
    "chord": ChordAnalyzer,
    "birdnet": BirdNetAnalyzer,
    "musical": MusicalAnalyzer,
    "dissonance": DissonanceAnalyzer,
    "tempo": TempoAnalyzer,
    "harmonic_topology": HarmonicTopologyAnalyzer,
    "eventfulness": EventfulnessAnalyzer,
    "tonnetz": TonnetzAnalyzer,
    "segmented": SegmentedAnalyzer,
}

# Sections that legitimately live under "analyzer" without being an analyzer.
NON_ANALYZER_SECTIONS = {"chroma"}

# Recording filenames are "<DEVICE_ID>_YYYYMMDD_HHMMSS". Device ids themselves
# contain underscores (SH_GQ_01, SH_JH_02), so anchor on the two trailing
# numeric groups instead of splitting on "_" and taking fields 1 and 2 -- that
# produced "GQ 01::" for every device whose id was not a single token.
_RECORDING_STEM_RE = re.compile(r"^(?P<device>.+)_(?P<date>\d{8})_(?P<time>\d{6})$")


def _recording_timestamp(stem: str) -> str:
    """Return 'YYYYMMDD HH:MM:SS' for a recording filename stem, else 'Unknown'."""
    match = _RECORDING_STEM_RE.match(stem)
    if not match:
        return "Unknown"
    date_str, time_str = match.group("date"), match.group("time")
    return f"{date_str} {time_str[:2]}:{time_str[2:4]}:{time_str[4:6]}"


class Orchestrator:
    def __init__(self, input_dir: str, output_dir: str, checkpoint_path: str = None, 
                 failed_files_checkpoint: str = None, site_name: str = None, project_name: str = None,
                 run_id: str = None, resume_latest: bool = True):
        """
        Initialize Orchestrator with site-granular output structure.
        
        Args:
            input_dir: Directory containing audio files
            output_dir: Base output directory (will be structured as [project]/output/[site]/runs/[run_id]/)
            checkpoint_path: Optional custom checkpoint path
            failed_files_checkpoint: Optional custom failed files checkpoint path
            site_name: Site identifier for output organization (extracted from input_dir if not provided)
            project_name: Project identifier for output organization (extracted from input_dir if not provided)
            run_id: Explicit run ID (directory name) to resume/overwrite. If None, see resume_latest.
            resume_latest: If True and run_id is None, attempt to resume from the most recent run directory.
                          If False or no runs exist, creates a new run with current timestamp.
        """
        self.input_dir = Path(input_dir)
        
        # Extract or use provided site/project names
        self.site_name = site_name or self._extract_site_name(str(input_dir))
        self.project_name = project_name or self._extract_project_name(str(input_dir))
        
        # Resolve base output paths first to check for existing runs
        self.base_output_dir = Path(output_dir)
        self.project_output_dir = self.base_output_dir / self.project_name
        self.site_output_dir = self.project_output_dir / self.site_name
        self.runs_root_dir = self.site_output_dir / "runs"
        
        # Create run timestamp/ID logic
        from datetime import datetime
        
        if run_id:
            # Case 1: Explicit run ID provided
            self.run_timestamp = run_id
            print(f"Using explicit Run ID: {self.run_timestamp}")
        elif resume_latest:
            # Case 2: Auto-resume requested (default)
            # Find latest run in runs_root_dir
            latest_run = self._find_latest_run_id()
            if latest_run:
                self.run_timestamp = latest_run
                print(f"Resuming latest run: {self.run_timestamp}")
            else:
                self.run_timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
                print(f"No previous runs found. Created new Run ID: {self.run_timestamp}")
        else:
            # Case 3: Force new run
            self.run_timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
            print(f"Created new Run ID: {self.run_timestamp}")
        
        # Final run output directory
        self.run_output_dir = self.runs_root_dir / self.run_timestamp
        
        # For backward compatibility, output_dir points to run directory
        self.output_dir = self.run_output_dir
        self.intermediate_dir = self.output_dir / "intermediate"
        
        # Create all directories
        self.output_dir.mkdir(parents=True, exist_ok=True)
        self.intermediate_dir.mkdir(parents=True, exist_ok=True)
        self.intermediate_dir.mkdir(parents=True, exist_ok=True)
        
        # Config archive directory for versioning
        self.config_archive_dir = self.site_output_dir / "config_history"
        self.config_archive_dir.mkdir(parents=True, exist_ok=True)
        
        # Get config instance
        self.config = get_config()
        
        # Use batch size from config file
        self.batch_size = self.config.global_.batch_size if hasattr(self.config, 'global_') else 10
        
        # Number of parallel workers for file processing.
        # Reads global.processing.num_workers (default=1 = serial).
        # When > 1, files within a batch are processed concurrently
        # using ThreadPoolExecutor (C-extension libs release the GIL).
        _processing = getattr(getattr(self.config, 'global_', None), 'processing', None)
        self.num_workers = max(1, int(getattr(_processing, 'num_workers', 1) or 1))
        
        # Checkpoint path resolution logic:
        # Priority: passed parameter > config (if absolute) > output_dir (safe fallback)
        # CRITICAL: Relative paths are ALWAYS resolved relative to output_dir
        if checkpoint_path:
            cp = Path(checkpoint_path)
            if cp.is_absolute():
                checkpoint_file = checkpoint_path
            else:
                # Relative path - make it absolute in output_dir
                checkpoint_file = str(self.output_dir / checkpoint_path)
        else:
            # Check config path
            cfg_checkpoint = None
            if hasattr(self.config, 'global_') and hasattr(self.config.global_, 'checkpoint_path'):
                cfg_checkpoint = self.config.global_.checkpoint_path
            
            # Only use config path if it's a valid absolute path with reasonable length
            if cfg_checkpoint and Path(cfg_checkpoint).is_absolute() and len(cfg_checkpoint) > 20:
                checkpoint_file = cfg_checkpoint
            else:
                # Default to output_dir - this is the SAFE fallback
                checkpoint_file = str(self.output_dir / "tethys_checkpoint.json")
        
        # Same logic for failed files checkpoint
        if failed_files_checkpoint:
            fp = Path(failed_files_checkpoint)
            if fp.is_absolute():
                failed_files_file = failed_files_checkpoint
            else:
                failed_files_file = str(self.output_dir / failed_files_checkpoint)
        else:
            cfg_failed = None
            if hasattr(self.config, 'global_') and hasattr(self.config.global_, 'failed_files_checkpoint'):
                cfg_failed = self.config.global_.failed_files_checkpoint
            
            if cfg_failed and Path(cfg_failed).is_absolute() and len(cfg_failed) > 20:
                failed_files_file = cfg_failed
            else:
                failed_files_file = str(self.output_dir / "tethys_failed_files.json")
        
        # Checkpoint managers
        # checkpoint_file is the main checkpoint file, batch_state_file is the batch state file
        batch_state_file = str(Path(checkpoint_file).parent / "tethys_batch_state.json")
        self.checkpoint_manager = CheckpointManager(
            checkpoint_file=checkpoint_file,
            batch_state_file=batch_state_file
        )
        
        # Failed files manager uses a separate checkpoint
        failed_batch_state_file = str(Path(failed_files_file).parent / "tethys_failed_batch_state.json")
        self.failed_files_manager = CheckpointManager(
            checkpoint_file=failed_files_file,
            batch_state_file=failed_batch_state_file
        )
        
        self.analyzers = self._get_enabled_analyzers()
        
        # Initialize run metadata for traceability
        self.run_id = new_run_id()
        self.config_hash = config_hash(config_to_dict(self.config))
        self.code_version = git_commit_short()

    def _find_latest_run_id(self) -> str:
        """Find the most recent run ID in the output directory."""
        if not self.runs_root_dir.exists():
            return None
            
        # List all subdirectories in runs_root_dir
        run_dirs = [d for d in self.runs_root_dir.iterdir() if d.is_dir()]
        
        if not run_dirs:
            return None
            
        # Filter for directories that look like timestamps (YYYYMMDD_HHMMSS)
        # We'll just sort them alphabetically since the format ensures chronological order
        # But we should be careful about non-timestamp folders if any
        timestamp_dirs = []
        for d in run_dirs:
            # Simple check for timestamp format (approximate)
            if len(d.name) == 15 and '_' in d.name:
                timestamp_dirs.append(d.name)
        
        if not timestamp_dirs:
            return None
            
        # Sort and pick the last one (latest)
        timestamp_dirs.sort()
        return timestamp_dirs[-1]

    def _extract_site_name(self, input_dir: str) -> str:
        """Extract site name from input directory path."""
        path = Path(input_dir)
        # Try to get site name from directory name
        if path.name:
            return path.name.replace(" ", "_").replace("-", "_")
        return "default_site"

    def _extract_project_name(self, input_dir: str) -> str:
        """Extract project name from input directory path."""
        path = Path(input_dir)
        # Try to get project from parent directory or higher
        if path.parent.name and path.parent.name not in ("output", "data", "audio"):
            return path.parent.name.replace(" ", "_").replace("-", "_")
        return "default_project"

    def _archive_config(self) -> str:
        """
        Archive current configuration with timestamp for version history.
        
        Returns:
            Path to the archived config file
        """
        config_dict = config_to_dict(self.config)
        config_filename = f"config_{self.run_timestamp}.json"
        config_path = self.config_archive_dir / config_filename
        
        with open(config_path, 'w', encoding='utf-8') as f:
            json.dump({
                "timestamp": self.run_timestamp,
                "run_id": self.run_id,
                "site_name": self.site_name,
                "project_name": self.project_name,
                "config_hash": self.config_hash,
                "code_version": self.code_version,
                "config": config_dict
            }, f, indent=2, ensure_ascii=False)
        
        return str(config_path)

    def get_run_info(self) -> dict:
        """Get information about current run for external use."""
        return {
            "run_id": self.run_id,
            "run_timestamp": self.run_timestamp,
            "site_name": self.site_name,
            "project_name": self.project_name,
            "output_dir": str(self.run_output_dir),
            "config_archive": str(self.config_archive_dir),
            "relative_path": f"{self.project_name}/output/{self.site_name}/runs/{self.run_timestamp}"
        }

    def _get_enabled_analyzers(self):
        """Resolve the enabled analyzers from the config.

        A misspelled analyzer key used to be invisible: the old hasattr chain
        simply never matched, so "eventfullness" silently dropped the entire T
        metric family from every row while the run still reported completed.
        Validating against the registry turns that into an immediate error.
        """
        section = getattr(self.config, "analyzer", None)
        if section is None:
            raise ValueError("[config] Missing required section: analyzer")

        # Keys starting with "_" are documentation (e.g. _comment), not settings.
        configured = {k for k in section.keys() if not k.startswith("_")}
        unknown = configured - set(ANALYZER_REGISTRY) - NON_ANALYZER_SECTIONS
        if unknown:
            raise ValueError(
                f"[config] Unknown analyzer section(s): {sorted(unknown)}. "
                f"Known analyzers: {sorted(ANALYZER_REGISTRY)}; "
                f"other allowed sections: {sorted(NON_ANALYZER_SECTIONS)}"
            )

        return [
            cls for name, cls in ANALYZER_REGISTRY.items()
            if getattr(getattr(section, name, None), "enabled", False)
        ]

    def _process_file(self, audio_file: Path) -> pd.DataFrame:
        """Process a single audio file through all enabled analyzers.

        Audio is loaded once per file and shared across analyzers via the
        ``preloaded_audio`` parameter, eliminating redundant disk I/O.
        BirdNET and YAMNet use their own loaders and are excluded from caching.
        """
        print(f"Processing file: {audio_file.name}")
        results = []
        
        try:
            # Pre-load audio ONCE for this file (shared by compatible analyzers).
            # BirdNET / YAMNet have their own internal audio loading pipelines
            # and will ignore this cached version.
            from tethys_system.utils.audio import load_audio
            preloaded_audio = None
            try:
                preloaded_audio = load_audio(str(audio_file), self.config)
            except Exception as e:
                print(f"Warning: pre-loading audio failed for {audio_file.name}: {e}")
                # Analyzers will fall back to loading from disk individually

            for analyzer_class in self.analyzers:
                kwargs = {}
                # Pass preloaded audio to analyzers that support it.
                # BirdNET and YAMNet are excluded - they have specialized loaders.
                if preloaded_audio is not None:
                    kwargs['preloaded_audio'] = preloaded_audio
                
                analyzer_instance = analyzer_class(str(audio_file), self.config, **kwargs)
                result = analyzer_instance.run()
                
                # Handle different return formats from analyzers
                if isinstance(result, tuple):
                    # AcousticAnalyzer with per_bin indices enabled returns tuple
                    df_indices, df_indices_per_bin = result
                    if df_indices is not None and not df_indices.empty:
                        results.append(df_indices)
                    if df_indices_per_bin is not None and not df_indices_per_bin.empty:
                        # Add prefix to per_bin columns to avoid naming conflicts
                        df_indices_per_bin_renamed = df_indices_per_bin.add_prefix('per_bin_')
                        results.append(df_indices_per_bin_renamed)
                else:
                    # Handle single DataFrame return (other analyzers or AcousticAnalyzer with per_bin disabled)
                    if result is not None and not result.empty:
                        results.append(result)
            
            if results:
                date_time_str = _recording_timestamp(audio_file.stem)

                # Add file and date columns to all results
                for df in results:
                    df['file'] = audio_file.name
                    df['Date'] = date_time_str
                
                final_result = pd.concat(results, axis=1)
                final_result = final_result.loc[:,~final_result.columns.duplicated()]
                
                # Reorder columns with Date and file first
                columns = final_result.columns.tolist()
                priority_columns = ['Date', 'file']
                other_columns = [col for col in columns if col not in priority_columns]
                final_result = final_result[priority_columns + other_columns]
                
                return final_result
                
        except Exception as e:
            print(f"Error processing file {audio_file.name}: {e}")
            relative_path = self._get_relative_path(audio_file)
            self.failed_files_manager.add(relative_path)
            return None
        
        return None

    def _get_file_processing_index(self, file_path: Path, all_files: list) -> int:
        """Get the actual index of a file in the complete file list for accurate progress tracking"""
        try:
            return all_files.index(file_path) + 1
        except ValueError:
            return -1

    def _validate_checkpoint_integrity(self):
        """Validate checkpoint file integrity and consistency"""
        print("Validating checkpoint integrity...")
        
        # Check if processed files actually exist - but be more careful about removal
        processed_files = list(self.checkpoint_manager.processed_files)
        missing_files = []
        
        # Checkpoint keys are relative paths anchored at input_dir.parent (see
        # _get_relative_path). Resolving them against the process CWD instead
        # made every entry look missing whenever the job was launched from a
        # different directory -- and the pruned set was then written out by the
        # next batch save, permanently losing the record of completed work.
        base_dir = self.input_dir.parent
        for file_path in processed_files:
            candidate = Path(file_path)
            if not candidate.is_absolute():
                candidate = base_dir / candidate
            if not candidate.exists():
                missing_files.append(file_path)

        if missing_files:
            # Absence is reported, never acted on: a network mount that is
            # slow to attach, or a shard directory not yet materialized, is
            # indistinguishable here from a genuinely deleted recording.
            print(
                f"Warning: {len(missing_files)} processed file(s) are not present under "
                f"{base_dir}. Leaving the checkpoint untouched; "
                f"e.g. {missing_files[:3]}"
            )
        
        # Validate batch consistency - but don't auto-fix, just warn
        batch_state = self.checkpoint_manager._batch_state
        batch_files = batch_state.get("batch_files", {})
        completed_batches = batch_state.get("completed_batches", set())
        
        inconsistent_batches = []
        for batch_num_str, files in batch_files.items():
            batch_num = int(batch_num_str)
            if batch_num in completed_batches:
                # Check if all files in this batch are marked as processed
                for file_path in files:
                    if not self.checkpoint_manager.is_processed(file_path):
                        inconsistent_batches.append(batch_num)
                        break
        
        if inconsistent_batches:
            print(f"Warning: Found {len(inconsistent_batches)} potentially inconsistent batches")
            # Don't auto-fix - let cleanup_incomplete_batches handle this
        
        print("Checkpoint validation completed")

    def _export_dataframe_xlsx_full(
        self,
        df: pd.DataFrame,
        final_xlsx_path: Path,
        tmp_xlsx_path: Path,
        record_id_prefix: str,
        stop_event=None,
        artifact_base_dir: Path = None,
        artifact_mode: str = "meta",
    ) -> bool:
        """
        Export a DataFrame to an Excel workbook while avoiding UI/Excel freezes.

        Design goals:
        - Keep the workbook responsive: write scalar-friendly values into "Results".
        - Do NOT stringify huge arrays/matrices into a single cell (can freeze Windows/Excel).
        - Preserve full scientific outputs outside the workbook as sidecar artifacts when needed.

        Sheet layout:
        - "Results": scalar-friendly table with an added "record_id" column.
        - "META": mapping from complex columns to artifact storage (see *.meta.json).

        Artifacts:
        - When artifact_mode == "meta": only metadata for complex values is stored in artifacts/records.jsonl.
        - When artifact_mode == "full": complex values are stored in artifacts/records.jsonl and arrays in per-record .npz.
        """
        import base64
        import datetime
        import numpy as np

        EXCEL_MAX_ROWS = 1048576
        EXCEL_SHEET_ROW_CAP = EXCEL_MAX_ROWS - 1  # keep 1 row for header
        EXCEL_CELL_CHAR_LIMIT = 32767
        TEXT_CHUNK_SIZE = 30000  # keep a safe margin under the Excel per-cell limit

        if stop_event is not None and stop_event.is_set():
            print("Excel export skipped (stop_event set).")
            return False

        try:
            from openpyxl import Workbook, load_workbook
        except Exception:
            Workbook = None
            load_workbook = None

        meta_path = final_xlsx_path.with_suffix(".meta.json")

        artifact_mode = (artifact_mode or "meta").strip().lower()
        if artifact_mode not in ("off", "meta", "full"):
            artifact_mode = "meta"

        artifacts_dir = final_xlsx_path.parent / f"{final_xlsx_path.stem}_artifacts"
        records_path = artifacts_dir / "records.jsonl"
        records_tmp_path = artifacts_dir / "records.tmp.jsonl"

        def _rel_path(p: Path) -> str:
            # Prefer relative paths to keep outputs portable across machines.
            if artifact_base_dir is not None:
                try:
                    return str(p.relative_to(artifact_base_dir))
                except Exception:
                    pass
            # Fallback: just a filename to avoid embedding absolute paths.
            return p.name

        if Workbook is None:
            # Fallback: pandas uses an engine (may be memory heavy). Keep for environments without openpyxl.
            df.to_excel(tmp_xlsx_path, index=False)
            try:
                tmp_xlsx_path.replace(final_xlsx_path)
            except Exception:
                try:
                    if final_xlsx_path.exists():
                        final_xlsx_path.unlink()
                except Exception:
                    pass
                tmp_xlsx_path.replace(final_xlsx_path)
            # Minimal metadata for fallback mode.
            try:
                meta = {
                    "format_version": 1,
                    "generated_at": datetime.datetime.utcnow().replace(microsecond=0).isoformat() + "Z",
                    "xlsx_file": final_xlsx_path.name,
                    "results_sheets": ["Sheet1"],
                    "meta_sheet": None,
                    "complex_columns": {},
                    "artifact_mode": artifact_mode,
                    "notes": "openpyxl not available; pandas exported a flat workbook and may stringify complex objects.",
                }
                meta_path.write_text(json.dumps(meta, ensure_ascii=True, indent=2), encoding="utf-8")
            except Exception:
                pass
            return True

        def _sanitize_sheet_token(token: str) -> str:
            # Excel sheet name constraints: <= 31 chars and cannot contain: []:*?/\\
            s = str(token) if token is not None else ""
            for ch in ["[", "]", ":", "*", "?", "/", "\\"]:
                s = s.replace(ch, "_")
            s = s.strip()
            if not s:
                s = "COL"
            return s

        def _make_sheet_name(prefix: str, col: str, part: int) -> str:
            base = f"{prefix}{_sanitize_sheet_token(col)}"
            suffix = "" if part <= 1 else f"_{part}"
            # Ensure <= 31 chars total.
            max_base_len = 31 - len(suffix)
            if max_base_len < 1:
                base = base[:31]
                suffix = ""
                max_base_len = 31
            if len(base) > max_base_len:
                base = base[:max_base_len]
            return f"{base}{suffix}"

        def _is_na(v: object) -> bool:
            try:
                return pd.isna(v)
            except Exception:
                return False

        def _excel_scalar(v: object) -> object:
            # Convert common scientific/python types into Excel-friendly scalar values.
            if v is None:
                return None
            if isinstance(v, float) and (math.isnan(v) or math.isinf(v)):
                return None
            if _is_na(v):
                return None
            if isinstance(v, (np.integer, np.floating, np.bool_)):
                try:
                    return v.item()
                except Exception:
                    return None
            if isinstance(v, (bool, int, float)):
                return v
            if isinstance(v, (datetime.datetime, datetime.date)):
                try:
                    return v.isoformat()
                except Exception:
                    return str(v)
            if hasattr(v, "isoformat"):
                try:
                    return v.isoformat()
                except Exception:
                    pass
            if isinstance(v, str):
                return v
            # Last resort: avoid expensive conversions for known large containers elsewhere.
            return str(v)

        wb = Workbook(write_only=True)

        columns = list(df.columns)
        header = ["record_id"] + columns

        # Results sheet (possibly split by row cap)
        base_part = 1
        base_ws = wb.create_sheet(title="Results")
        base_ws.append(header)
        base_rows_in_sheet = 0
        results_sheets = ["Results"]

        # META sheet (kept small)
        meta_ws = wb.create_sheet(title="META")
        meta_ws.append(["col_name", "storage", "notes"])

        # Detail sheet managers keyed by column name
        detail_mgr: dict[str, dict] = {}
        exported_cols: set[str] = set()

        def _note_complex_col(col: str):
            # Record complex columns once in META to keep the workbook small.
            if col in exported_cols:
                return
            if artifact_mode == "off":
                meta_ws.append([col, "none", "complex value not exported"])
            else:
                meta_ws.append([col, "artifacts", f"artifact_mode={artifact_mode}; see {_rel_path(records_path)}"])
            exported_cols.add(col)

        def _detail_ws_for(col: str):
            if col in detail_mgr:
                return detail_mgr[col]["ws"]

            sheet_name = _make_sheet_name("D_", col, 1)
            ws = wb.create_sheet(title=sheet_name)
            ws.append(["record_id", "file", "Date", "kind", "key", "idx0", "idx1", "chunk_index", "value"])
            detail_mgr[col] = {
                "ws": ws,
                "base": sheet_name,
                "part": 1,
                "rows": 0,
                "sheets": [sheet_name],
            }
            # Record mapping once.
            if col not in exported_cols:
                meta_ws.append([col, sheet_name, "complex values expanded into detail rows"])
                exported_cols.add(col)
            return ws

        def _detail_append(col: str, row_vals: list):
            mgr = detail_mgr.get(col)
            if mgr is None:
                _detail_ws_for(col)
                mgr = detail_mgr[col]

            # Split detail sheets when reaching the Excel per-sheet row cap.
            if mgr["rows"] >= EXCEL_SHEET_ROW_CAP:
                mgr["part"] += 1
                sheet_name = _make_sheet_name("D_", col, mgr["part"])
                ws = wb.create_sheet(title=sheet_name)
                ws.append(["record_id", "file", "Date", "kind", "key", "idx0", "idx1", "chunk_index", "value"])
                mgr["ws"] = ws
                mgr["rows"] = 0
                mgr["sheets"].append(sheet_name)
            mgr["ws"].append(row_vals)
            mgr["rows"] += 1

        def _write_long_text(col: str, record_id: str, file_v: object, date_v: object, kind: str, text: str):
            # Write a long string in chunks (no truncation).
            if text is None:
                return
            s = str(text)
            chunk_i = 0
            for start in range(0, len(s), TEXT_CHUNK_SIZE):
                if stop_event is not None and stop_event.is_set():
                    return
                chunk = s[start : start + TEXT_CHUNK_SIZE]
                _detail_append(
                    col,
                    [record_id, file_v, date_v, kind, "", "", "", chunk_i, chunk],
                )
                chunk_i += 1

        # Provide context columns if present
        file_idx = columns.index("file") if "file" in columns else None
        date_idx = columns.index("Date") if "Date" in columns else None

        records_fp = None
        if artifact_mode != "off":
            # Artifacts live next to the workbook and are referenced via *.meta.json.
            artifacts_dir.mkdir(parents=True, exist_ok=True)
            try:
                if records_tmp_path.exists():
                    records_tmp_path.unlink()
            except Exception:
                pass
            records_fp = open(records_tmp_path, "w", encoding="utf-8", newline="\n")

        row_i = 0
        for row in df.itertuples(index=False, name=None):
            if stop_event is not None and stop_event.is_set():
                print("Excel export cancelled (stop_event set).")
                return False

            record_id = f"{record_id_prefix}{row_i}"
            file_v = row[file_idx] if file_idx is not None else ""
            date_v = row[date_idx] if date_idx is not None else ""

            # Split the base sheet if needed.
            if base_rows_in_sheet >= EXCEL_SHEET_ROW_CAP:
                base_part += 1
                base_title = f"Results_{base_part}"
                if len(base_title) > 31:
                    base_title = base_title[:31]
                base_ws = wb.create_sheet(title=base_title)
                base_ws.append(header)
                base_rows_in_sheet = 0
                results_sheets.append(base_ws.title)

            record_complex: dict = {}
            arrays_to_save: dict = {}
            npz_path = None
            npz_rel = None
            if artifact_mode == "full":
                npz_path = artifacts_dir / f"{record_id}.npz"
                npz_rel = _rel_path(npz_path)

            def _store_array(arr_in: object, key_hint: str) -> dict:
                arr = np.asarray(arr_in)
                meta = {
                    "shape": list(arr.shape),
                    "dtype": str(arr.dtype),
                    "nbytes": int(getattr(arr, "nbytes", 0)),
                }
                if artifact_mode == "full":
                    key = _sanitize_sheet_token(key_hint)
                    if not key:
                        key = "array"
                    if key in arrays_to_save:
                        suffix = 2
                        while f"{key}_{suffix}" in arrays_to_save:
                            suffix += 1
                        key = f"{key}_{suffix}"
                    arrays_to_save[key] = arr
                    meta.update({"kind": "npz", "npz_file": npz_rel, "key": key})
                else:
                    meta.update({"kind": "array_meta"})
                return meta

            def _to_jsonable(obj: object, path_key: str):
                # Convert to JSON-friendly structures. Arrays are stored in .npz when artifact_mode == "full".
                if obj is None:
                    return None
                if isinstance(obj, (bool, int, float, str)):
                    return obj
                if isinstance(obj, (datetime.datetime, datetime.date)):
                    try:
                        return obj.isoformat()
                    except Exception:
                        return str(obj)
                if isinstance(obj, (np.integer, np.floating, np.bool_)):
                    try:
                        return obj.item()
                    except Exception:
                        return None
                if isinstance(obj, np.ndarray):
                    return _store_array(obj, path_key)
                if isinstance(obj, (list, tuple)):
                    if artifact_mode != "full":
                        return {"kind": "list_meta", "len": len(obj)}
                    return [_to_jsonable(vv, f"{path_key}.{i}") for i, vv in enumerate(obj)]
                if isinstance(obj, dict):
                    if artifact_mode != "full":
                        return {"kind": "dict_meta", "len": len(obj)}
                    out = {}
                    for kk, vv in obj.items():
                        out[str(kk)] = _to_jsonable(vv, f"{path_key}.{kk}")
                    return out
                if isinstance(obj, bytes):
                    if artifact_mode != "full":
                        return {"kind": "bytes_meta", "len": len(obj)}
                    return {"kind": "bytes_b64", "value": base64.b64encode(obj).decode("ascii")}
                # Fallback: keep a cheap string representation.
                return {"kind": "repr", "type": type(obj).__name__, "repr": str(obj)}

            out_row = [record_id]
            for j, v in enumerate(row):
                col = columns[j]

                is_long_str = isinstance(v, str) and len(v) > EXCEL_CELL_CHAR_LIMIT
                if isinstance(v, (list, tuple, dict, np.ndarray, bytes)) or is_long_str:
                    _note_complex_col(col)

                    # Write a lightweight summary to the cell and store metadata/full content as artifacts.
                    if artifact_mode != "off":
                        if isinstance(v, np.ndarray):
                            arr = np.asarray(v)
                            record_complex[col] = _store_array(arr, col)
                            out_row.append(f"ARRAY shape={tuple(arr.shape)} dtype={str(arr.dtype)}")
                        elif isinstance(v, (list, tuple)):
                            record_complex[col] = _to_jsonable(v, col)
                            out_row.append(f"LIST len={len(v)}")
                        elif isinstance(v, dict):
                            record_complex[col] = _to_jsonable(v, col)
                            out_row.append(f"DICT len={len(v)}")
                        elif isinstance(v, bytes):
                            record_complex[col] = _to_jsonable(v, col)
                            out_row.append(f"BYTES len={len(v)}")
                        elif is_long_str:
                            if artifact_mode == "full":
                                record_complex[col] = v
                            else:
                                record_complex[col] = {"kind": "str_meta", "len": len(v)}
                            out_row.append(f"STR len={len(v)}")
                        else:
                            record_complex[col] = {"kind": "repr", "type": type(v).__name__, "repr": str(v)}
                            out_row.append(f"OBJ type={type(v).__name__}")
                    else:
                        out_row.append(None)
                    continue

                out_row.append(_excel_scalar(v))

            base_ws.append(out_row)
            base_rows_in_sheet += 1

            if records_fp is not None and record_complex:
                if artifact_mode == "full" and arrays_to_save and npz_path is not None:
                    try:
                        np.savez(npz_path, **arrays_to_save)
                    except Exception as e:
                        record_complex["_array_save_error"] = {"kind": "error", "error": str(e)}
                rec = {
                    "record_id": record_id,
                    "file": _excel_scalar(file_v),
                    "Date": _excel_scalar(date_v),
                    "complex": record_complex,
                }
                try:
                    records_fp.write(json.dumps(rec, ensure_ascii=True) + "\n")
                except Exception:
                    pass

            row_i += 1

        if records_fp is not None:
            try:
                records_fp.close()
            except Exception:
                pass
            try:
                if records_path.exists():
                    records_path.unlink()
            except Exception:
                pass
            try:
                records_tmp_path.replace(records_path)
            except Exception:
                try:
                    records_tmp_path.rename(records_path)
                except Exception:
                    pass

        # Save workbook
        if stop_event is not None and stop_event.is_set():
            print("Excel export skipped at save (stop_event set).")
            return False

        wb.save(tmp_xlsx_path)

        # Atomic-ish replace on Windows to avoid partially written files.
        try:
            tmp_xlsx_path.replace(final_xlsx_path)
        except Exception:
            try:
                if final_xlsx_path.exists():
                    final_xlsx_path.unlink()
            except Exception:
                pass
            tmp_xlsx_path.replace(final_xlsx_path)

        # Write sidecar metadata JSON (best-effort; do not fail the run if this fails).
        try:
            complex_columns = sorted(list(exported_cols))
            meta = {
                "format_version": 2,
                "generated_at": datetime.datetime.utcnow().replace(microsecond=0).isoformat() + "Z",
                "xlsx_file": final_xlsx_path.name,
                "results_sheets": results_sheets,
                "meta_sheet": "META",
                "results_record_id_column": "record_id",
                "record_id_prefix": record_id_prefix,
                "artifact_mode": artifact_mode,
                "artifact_dir": _rel_path(artifacts_dir) if artifact_mode != "off" else None,
                "records_index": _rel_path(records_path) if artifact_mode != "off" else None,
                "npz_naming": "<record_id>.npz" if artifact_mode == "full" else None,
                "complex_columns": complex_columns,
                "notes": (
                    "Results contains scalar-friendly values. Complex values are not expanded into worksheet cells. "
                    "Use artifacts (see *.meta.json) for metadata or full content depending on artifact_mode."
                ),
            }
            meta_path.write_text(json.dumps(meta, ensure_ascii=True, indent=2), encoding="utf-8")
        except Exception:
            pass
        return True

    def _merge_batch_excels_to_master(self, batch_xlsx_files: list[Path], master_xlsx_path: Path, stop_event=None) -> bool:
        """
        Merge per-batch Excel workbooks into a single master workbook.

        This path is used when batch_output_format == "xlsx" and no pickles are produced.
        It preserves all sheets (Results/META/detail sheets) without relying on external files.
        """
        import datetime

        if stop_event is not None and stop_event.is_set():
            print("Excel merge cancelled before start (stop_event set).")
            return False

        try:
            from openpyxl import Workbook, load_workbook
        except Exception as e:
            print(f"Error: openpyxl is required for Excel merge but is not available: {e}")
            return False

        EXCEL_MAX_ROWS = 1048576
        EXCEL_SHEET_ROW_CAP = EXCEL_MAX_ROWS - 1

        tmp_xlsx_path = master_xlsx_path.with_name("master_analysis_results.tmp.xlsx")
        meta_path = master_xlsx_path.with_suffix(".meta.json")

        wb_out = Workbook(write_only=True)

        # Results sheet(s)
        base_ws = wb_out.create_sheet(title="Results")
        base_header_written = False
        base_rows_in_sheet = 0
        base_part = 1
        results_sheets = ["Results"]

        # META sheet
        meta_ws = wb_out.create_sheet(title="META")
        meta_ws.append(["col_name", "detail_sheet_base", "notes"])
        seen_meta_cols: set[str] = set()
        meta_entries: dict[str, dict] = {}

        # Detail sheet mapping: sheet title -> manager
        detail_mgr: dict[str, dict] = {}
        detail_sheets: dict[str, list[str]] = {}

        def _ensure_detail_sheet(title: str, header: list):
            mgr = detail_mgr.get(title)
            if mgr is None:
                ws = wb_out.create_sheet(title=title)
                ws.append(header)
                mgr = {"ws": ws, "rows": 0, "part": 1, "base": title, "header": header}
                detail_mgr[title] = mgr
                detail_sheets[title] = [title]
            return mgr

        def _append_detail_row(title: str, header: list, row_vals: list):
            mgr = _ensure_detail_sheet(title, header)
            if mgr["rows"] >= EXCEL_SHEET_ROW_CAP:
                mgr["part"] += 1
                # Keep within Excel's 31-char sheet title limit.
                suffix = f"_{mgr['part']}"
                base = title
                max_base_len = 31 - len(suffix)
                if len(base) > max_base_len:
                    base = base[:max_base_len]
                new_title = f"{base}{suffix}"
                ws = wb_out.create_sheet(title=new_title)
                ws.append(header)
                mgr["ws"] = ws
                mgr["rows"] = 0
                detail_sheets.setdefault(title, []).append(new_title)
            mgr["ws"].append(row_vals)
            mgr["rows"] += 1

        for bf in batch_xlsx_files:
            if stop_event is not None and stop_event.is_set():
                print("Excel merge cancelled (stop_event set).")
                return False
            try:
                wb_in = load_workbook(bf, read_only=True, data_only=True)
            except Exception as e:
                print(f"Warning: failed to open batch xlsx {bf}: {e}")
                continue

            for sheet_name in wb_in.sheetnames:
                if stop_event is not None and stop_event.is_set():
                    break
                ws_in = wb_in[sheet_name]

                # Results sheets: append all rows (skip header after first)
                if sheet_name.startswith("Results"):
                    rows_iter = ws_in.iter_rows(values_only=True)
                    try:
                        header = next(rows_iter)
                    except StopIteration:
                        continue
                    if not base_header_written:
                        base_header = list(header)
                        base_index = {name: i for i, name in enumerate(base_header)}
                        base_ws.append(base_header)
                        base_header_written = True

                    # Rows are appended positionally, so a batch whose column
                    # set differs from the first one would write its values
                    # under the wrong headers. Batches do differ: _process_batch
                    # drops all-NaN columns, so a metric that is empty for one
                    # batch disappears from it. Map every row onto the master
                    # header by name instead.
                    header_list = list(header)
                    if header_list != base_header:
                        extra = [c for c in header_list if c not in base_index]
                        if extra:
                            raise RuntimeError(
                                f"Batch file {f.name} has columns absent from the master "
                                f"header: {extra}. Cannot merge Excel batches safely."
                            )
                        remap = [base_index[c] for c in header_list]
                    else:
                        remap = None

                    for r in rows_iter:
                        if stop_event is not None and stop_event.is_set():
                            break
                        if base_rows_in_sheet >= EXCEL_SHEET_ROW_CAP:
                            base_part += 1
                            # Create a new results sheet part.
                            suffix = f"_{base_part}"
                            title = "Results"
                            new_title = f"{title}{suffix}"
                            if len(new_title) > 31:
                                new_title = new_title[:31]
                            base_ws = wb_out.create_sheet(title=new_title)
                            base_ws.append(base_header)
                            base_rows_in_sheet = 0
                            results_sheets.append(base_ws.title)
                        if remap is None:
                            base_ws.append(list(r))
                        else:
                            aligned = [None] * len(base_header)
                            for src, dst in enumerate(remap):
                                aligned[dst] = r[src]
                            base_ws.append(aligned)
                        base_rows_in_sheet += 1
                    continue

                # META sheet: dedupe by col_name
                if sheet_name == "META":
                    rows_iter = ws_in.iter_rows(values_only=True)
                    try:
                        _ = next(rows_iter)  # header
                    except StopIteration:
                        continue
                    for r in rows_iter:
                        if stop_event is not None and stop_event.is_set():
                            break
                        if not r:
                            continue
                        col_name = r[0]
                        if not col_name or col_name in seen_meta_cols:
                            continue
                        meta_ws.append(list(r))
                        seen_meta_cols.add(col_name)
                        try:
                            meta_entries[str(col_name)] = {
                                "detail_sheet_base": str(r[1]) if len(r) > 1 and r[1] is not None else None,
                                "notes": str(r[2]) if len(r) > 2 and r[2] is not None else None,
                            }
                        except Exception:
                            meta_entries[str(col_name)] = {"detail_sheet_base": None, "notes": None}
                    continue

                # Detail sheets: append under the same sheet name
                rows_iter = ws_in.iter_rows(values_only=True)
                try:
                    header = next(rows_iter)
                except StopIteration:
                    continue
                for r in rows_iter:
                    if stop_event is not None and stop_event.is_set():
                        break
                    _append_detail_row(sheet_name, list(header), list(r))

        if stop_event is not None and stop_event.is_set():
            print("Excel merge cancelled at save (stop_event set).")
            return False

        wb_out.save(tmp_xlsx_path)
        try:
            tmp_xlsx_path.replace(master_xlsx_path)
        except Exception:
            try:
                if master_xlsx_path.exists():
                    master_xlsx_path.unlink()
            except Exception:
                pass
            tmp_xlsx_path.replace(master_xlsx_path)

        # Sidecar metadata JSON (best-effort).
        try:
            meta = {
                "format_version": 1,
                "generated_at": datetime.datetime.utcnow().replace(microsecond=0).isoformat() + "Z",
                "xlsx_file": master_xlsx_path.name,
                "results_sheets": results_sheets,
                "meta_sheet": "META",
                "results_record_id_column": "record_id",
                "detail_sheet_schema": ["record_id", "file", "Date", "kind", "key", "idx0", "idx1", "chunk_index", "value"],
                "complex_columns": meta_entries,
                "detail_sheets": detail_sheets,
                "notes": (
                    "Master workbook is merged from per-batch xlsx files. "
                    "Complex values are stored in detail sheets. Join using record_id."
                ),
            }
            meta_path.write_text(json.dumps(meta, ensure_ascii=True, indent=2), encoding="utf-8")
        except Exception:
            pass
        return True

    def _process_batch(self, batch_results: list, batch_num: int, stop_event=None):
        """Process batch and save based on configuration"""
        if not batch_results:
            return None

        try:
            if stop_event is not None and stop_event.is_set():
                # Avoid heavy IO when cancellation is requested.
                print("Batch save skipped (stop_event set).")
                return None

            # Filter out empty DataFrames to avoid FutureWarning
            non_empty_results = [df for df in batch_results if not df.empty]
            if not non_empty_results:
                return None

            # Drop columns that are entirely NA to avoid FutureWarning about
            # empty/all-NA column handling in concat
            non_empty_results = [df.dropna(axis=1, how='all') for df in non_empty_results]
            batch_df = pd.concat(non_empty_results, ignore_index=True)

            # Add traceability columns in one operation to avoid DataFrame
            # fragmentation (PerformanceWarning from repeated frame.insert calls)
            trace_df = pd.DataFrame({
                "run_id": self.run_id,
                "config_hash": self.config_hash,
                "code_version": self.code_version,
            }, index=batch_df.index)
            batch_df = pd.concat([batch_df, trace_df], axis=1)

            # Get batch output format from config (default to pkl)
            batch_format = str(getattr(self.config.global_, "batch_output_format", "pkl")).lower()
            if batch_format not in ("pkl", "xlsx"):
                batch_format = "pkl"
            write_pkl = batch_format == "pkl"

            # Ensure directory exists
            self.intermediate_dir.mkdir(parents=True, exist_ok=True)

            batch_pkl_path = self.intermediate_dir / f"batch_{batch_num}_results.pkl"
            batch_xlsx_path = self.intermediate_dir / f"batch_{batch_num}_results.xlsx"
            tmp_xlsx_path = self.intermediate_dir / f"batch_{batch_num}_results.tmp.xlsx"

            # Output rule:
            # - batch_output_format == "pkl": write ONLY .pkl for batches (fast, full-fidelity)
            # - batch_output_format == "xlsx": write ONLY .xlsx for batches
            if write_pkl:
                if stop_event is not None and stop_event.is_set():
                    print("Batch pickle save skipped (stop_event set).")
                    return None
                batch_df.to_pickle(batch_pkl_path)
                print(f"Batch {batch_num} complete. Results saved to {batch_pkl_path}")
                return batch_pkl_path

            if stop_event is not None and stop_event.is_set():
                print("Batch Excel save skipped (stop_event set).")
                return None

            ok = self._export_dataframe_xlsx_full(
                df=batch_df,
                final_xlsx_path=batch_xlsx_path,
                tmp_xlsx_path=tmp_xlsx_path,
                record_id_prefix=f"batch{batch_num}_row_",
                stop_event=stop_event,
                artifact_base_dir=self.output_dir,
                artifact_mode="full",
            )
            if not ok:
                return None

            print(f"Batch {batch_num} complete. Results saved to {batch_xlsx_path}")
            return batch_xlsx_path
        except Exception as e:
            print(f"Error saving batch {batch_num}: {e}")
            return None

    def _aggregate_results(self, stop_event=None) -> bool:
        """Aggregates intermediate batch results into master outputs.

        Notes:
        - Writes a full-fidelity master pickle: master_analysis_results.pkl
        - Writes a full-fidelity master Excel file: master_analysis_results.xlsx
          (no row/column/value truncation). Excel export is streamed when possible
          to reduce peak memory usage and to allow cancellation via stop_event.

        Returns:
            bool: True if aggregation ran to completion, False if cancelled/aborted.
        """
        print("--- Aggregating all batch results ---")

        if stop_event is not None and stop_event.is_set():
            print("Aggregation cancelled before start (stop_event set).")
            return False

        output_format = str(getattr(self.config.global_, "batch_output_format", "pkl")).lower()
        if output_format not in ("pkl", "xlsx"):
            output_format = "pkl"

        pkl_files = sorted(self.intermediate_dir.glob("batch_*_results.pkl"))
        xlsx_files = sorted(self.intermediate_dir.glob("batch_*_results.xlsx"))

        # Output rule:
        # - batch_output_format == "pkl": write BOTH master .pkl and master .xlsx
        # - batch_output_format == "xlsx": write ONLY master .xlsx
        if output_format == "xlsx":
            if xlsx_files:
                master_xlsx_path = self.output_dir / "master_analysis_results.xlsx"
                ok = self._merge_batch_excels_to_master(xlsx_files, master_xlsx_path, stop_event=stop_event)
                if ok:
                    print(f"Master Excel saved: {master_xlsx_path}")
                return ok

            # Fallback for legacy runs: if only pickles exist, still produce Excel only.
            if not pkl_files:
                print("No batch results found to aggregate (looking for .xlsx batch files).")
                return True

            all_batch_files = pkl_files
            read_fn = pd.read_pickle
        else:
            # output_format == "pkl"
            if pkl_files:
                all_batch_files = pkl_files
                read_fn = pd.read_pickle
            elif xlsx_files:
                all_batch_files = xlsx_files
                read_fn = pd.read_excel
            else:
                print("No batch results found to aggregate (looking for .pkl or .xlsx batch files).")
                return True

        all_dfs = []
        for f in all_batch_files:
            if stop_event is not None and stop_event.is_set():
                print("Aggregation cancelled while reading batches (stop_event set).")
                return False
            try:
                df = read_fn(f)
            except Exception as e:
                # Skipping here silently dropped up to batch_size rows from the
                # master table while the run still reported "completed" and the
                # checkpoint still claimed those files were processed -- so they
                # were never recomputed. The batch file is recoverable state;
                # refuse to build a master table that is missing part of it.
                raise RuntimeError(
                    f"Corrupt or unreadable batch file: {f} ({e}). "
                    f"Delete it and re-run to recompute that batch."
                ) from e
            if df is None or df.empty:
                continue
            all_dfs.append(df)

        if not all_dfs:
            # Returning True here made run() report status 'completed' with no
            # master table at all.
            print("[ERROR] All batch files are empty, no data to aggregate.")
            return False

        # Drop all-NA columns before concat to avoid FutureWarning
        all_dfs = [df.dropna(axis=1, how='all') for df in all_dfs]
        master_df = pd.concat(all_dfs, ignore_index=True)

        master_xlsx_path = self.output_dir / "master_analysis_results.xlsx"
        tmp_xlsx_path = self.output_dir / "master_analysis_results.tmp.xlsx"

        if output_format == "pkl":
            master_pkl_path = self.output_dir / "master_analysis_results.pkl"
            try:
                master_df.to_pickle(master_pkl_path)
                print(f"Master pickle saved: {master_pkl_path}")
            except Exception as e:
                print(f"Error saving master pickle: {e}")

        if stop_event is not None and stop_event.is_set():
            print("Skipping master Excel export (stop_event set).")
            return False

        excel_artifact_mode = "meta" if output_format == "pkl" else "full"
        ok = self._export_dataframe_xlsx_full(
            df=master_df,
            final_xlsx_path=master_xlsx_path,
            tmp_xlsx_path=tmp_xlsx_path,
            record_id_prefix="master_row_",
            stop_event=stop_event,
            artifact_base_dir=self.output_dir,
            artifact_mode=excel_artifact_mode,
        )
        if ok:
            print(f"Master Excel saved: {master_xlsx_path} (rows={len(master_df)})")
            self._reconcile_master_rows(master_df)
        return ok

    def _reconcile_master_rows(self, master_df) -> None:
        """Check the master table against the checkpoint and fail loudly on drift.

        Three separate defects each show up here first: duplicated rows from a
        run interrupted between complete_batch() and add_batch(), rows lost to a
        batch file deleted by cleanup, and files marked processed whose results
        never reached a batch file. None of them raised anything on their own --
        the run reported 'completed' and the drift went into the analysis.
        """
        processed = len(self.checkpoint_manager.processed_files)
        if "file" not in master_df.columns:
            return

        rows = len(master_df)
        unique = master_df["file"].nunique()

        if rows != unique:
            duplicated = master_df["file"].value_counts()
            duplicated = duplicated[duplicated > 1]
            raise RuntimeError(
                f"Master table has {rows} rows for {unique} distinct files. "
                f"Duplicated: {duplicated.head(5).to_dict()}"
                f"{' ...' if len(duplicated) > 5 else ''}. "
                f"This indicates batches were reprocessed after an interrupted run."
            )

        if unique != processed:
            raise RuntimeError(
                f"Master table holds {unique} files but the checkpoint records "
                f"{processed} as processed. Results and checkpoint have diverged; "
                f"inspect {self.intermediate_dir} before using these outputs."
            )
        print(f"Reconciled: {unique} files in master table == checkpoint processed count")

    def _get_relative_path(self, file_path: Path) -> str:
        """Convert file path to relative path for consistent storage"""
        try:
            # Calculate relative path based on the parent of input_dir (the examples directory)
            base_dir = self.input_dir.parent
            if file_path.is_absolute():
                return str(file_path.relative_to(base_dir))
            else:
                return str(file_path)
        except ValueError:
            # If relative_to fails, try to base on the current working directory
            try:
                if file_path.is_absolute():
                    return str(file_path.relative_to(Path.cwd()))
                else:
                    return str(file_path)
            except ValueError:
                # As a last resort, use the original path
                return str(file_path)

    def run(self, progress_callback=None, stop_event=None):
        """Run audio processing pipeline with checkpoint resumption support and cancellation
        
        Args:
            progress_callback: Optional callable(current_file, total_files, filename, batch_num, total_batches)
                              Called after each file is processed to report progress.
            stop_event: Optional threading.Event to signal cancellation. If set, processing stops gracefully.
        
        Returns:
            dict: Run result with status, processed count, and run_info
        """
        print("=== Starting Audio Processing Pipeline ===")
        
        # Archive configuration for this run
        config_archive_path = self._archive_config()
        print(f"Configuration archived to: {config_archive_path}")
        
        # Print run information
        run_info = self.get_run_info()
        print(f"Run Information:")
        print(f"  Project: {run_info['project_name']}")
        print(f"  Site: {run_info['site_name']}")
        print(f"  Run ID: {run_info['run_id']}")
        print(f"  Timestamp: {run_info['run_timestamp']}")
        print(f"  Output Directory: {run_info['output_dir']}")
        
        # Validate checkpoint integrity first
        self._validate_checkpoint_integrity()
        
        # Get batch format from config
        batch_format = getattr(self.config.global_, 'batch_output_format', 'pkl')
        
        # Clean up incomplete batches to ensure state consistency
        # NOTE: Always scan both .pkl and .xlsx to avoid leaving inconsistent artifacts behind.
        cleaned_files = self.checkpoint_manager.cleanup_incomplete_batches(self.intermediate_dir, None)
        if cleaned_files:
            print(f"Cleaned {len(cleaned_files)} incomplete batch files")
        
        # Get all audio files first (for accurate indexing)
        all_audio_files = sorted(list(self.input_dir.glob('*.wav')))
        print(f"Total audio files found: {len(all_audio_files)}")
        
        # Get resumption information
        resume_info = self.checkpoint_manager.get_resume_info()
        print(f"Resume info: {resume_info['processed_files_count']} files processed, "
              f"{resume_info['completed_batches_count']} batches completed")
        
        # Filter out already processed and failed files
        unprocessed_files = []
        processed_count = 0
        for f in all_audio_files:
            # Convert to relative path for consistent comparison
            relative_path = self._get_relative_path(f)
            if self.checkpoint_manager.is_processed(relative_path):
                processed_count += 1
                print(f"Skipping already processed file: {relative_path}")
                continue
            if self.failed_files_manager.is_processed(relative_path):
                print(f"Skipping previously failed file: {relative_path}")
                continue
            unprocessed_files.append(f)
        
        print(f"Files to process: {len(unprocessed_files)}")
        print(f"Progress: {processed_count}/{len(all_audio_files)} files completed")
        
        if not all_audio_files:
            # Reporting "completed" for zero files turned every misconfigured
            # path, unmounted share and un-materialized shard directory into a
            # silent success with an exit code of 0.
            raise RuntimeError(
                f"No .wav files found in {self.input_dir}. "
                f"Check the input path (matching is case-sensitive on Linux)."
            )

        if not unprocessed_files:
            print("All files have been processed, aggregating existing results...")
            agg_ok = self._aggregate_results(stop_event=stop_event)
            if (stop_event and stop_event.is_set()) or not agg_ok:
                return {
                    "status": "cancelled",
                    "processed": processed_count,
                    "total": len(all_audio_files),
                    "message": "Processing was cancelled by user",
                    "run_info": run_info,
                }
            return {
                "status": "completed",
                "processed": processed_count,
                "total": len(all_audio_files),
                "run_info": run_info
            }

        # Get next batch number ensuring continuity
        current_batch_num = self.checkpoint_manager.get_next_batch_num(self.intermediate_dir)
        print(f"Resuming from batch {current_batch_num}")

        total_files = len(all_audio_files)
        total_batches = (len(unprocessed_files) + self.batch_size - 1) // self.batch_size

        if self.num_workers > 1:
            print(f"Parallel mode: {self.num_workers} workers")

        # Split unprocessed files into batch-sized chunks and process each batch.
        for batch_idx in range(total_batches):
            batch_start = batch_idx * self.batch_size
            batch_end = min(batch_start + self.batch_size, len(unprocessed_files))
            batch_files = unprocessed_files[batch_start:batch_end]

            # --- Cancellation check before each batch ---
            if stop_event and stop_event.is_set():
                print("=== Processing cancelled by user ===")
                return {
                    "status": "cancelled",
                    "processed": processed_count + batch_start,
                    "total": total_files,
                    "message": "Processing was cancelled by user",
                    "run_info": run_info
                }

            # --- Process files: parallel or serial ---
            batch_results = []
            processed_files_in_current_batch = []

            if self.num_workers > 1 and len(batch_files) > 1:
                # ========== PARALLEL PATH ==========
                # Process all files in this batch concurrently using threads.
                # C-extension libraries (librosa, numpy, maad) release the GIL,
                # so ThreadPoolExecutor provides real speedup for I/O + native math.
                from concurrent.futures import ThreadPoolExecutor, as_completed

                futures_map = {}
                with ThreadPoolExecutor(max_workers=self.num_workers) as pool:
                    for af in batch_files:
                        file_index = processed_count + batch_start + len(futures_map) + 1
                        print(f"Submitting file {file_index}/{total_files}: {af.name}")
                        fut = pool.submit(self._process_file, af)
                        futures_map[fut] = af

                    for future in as_completed(futures_map):
                        if stop_event and stop_event.is_set():
                            # Cancel remaining futures (Python 3.9+)
                            pool.shutdown(wait=False, cancel_futures=True)
                            print("=== Processing cancelled by user (parallel) ===")
                            return {
                                "status": "cancelled",
                                "processed": processed_count + batch_start,
                                "total": total_files,
                                "message": "Processing was cancelled by user",
                                "run_info": run_info,
                            }

                        audio_file = futures_map[future]
                        try:
                            result = future.result()
                        except Exception as exc:
                            print(f"Error processing {audio_file.name}: {exc}")
                            result = None

                        if result is not None:
                            batch_results.append((audio_file, result))
                            processed_files_in_current_batch.append(audio_file)

                        # Progress callback per completed file
                        file_index = processed_count + batch_start + len(batch_results)
                        if progress_callback:
                            try:
                                progress_callback(
                                    file_index, total_files, audio_file.name,
                                    current_batch_num, total_batches
                                )
                            except Exception as e:
                                print(f"Progress callback error: {e}")

                # Sort results to match original file order (deterministic output)
                batch_results.sort(key=lambda pair: batch_files.index(pair[0]))
                batch_results_df = [r for _, r in batch_results]
            else:
                # ========== SERIAL PATH (num_workers == 1) ==========
                # Zero overhead: identical to original behavior.
                batch_results_df = []
                for j, audio_file in enumerate(batch_files):
                    if stop_event and stop_event.is_set():
                        print("=== Processing cancelled by user ===")
                        return {
                            "status": "cancelled",
                            "processed": processed_count + batch_start + j,
                            "total": total_files,
                            "message": "Processing was cancelled by user",
                            "run_info": run_info
                        }

                    file_index = processed_count + batch_start + j + 1
                    print(f"Processing file {file_index}/{total_files}: {audio_file.name}")

                    result = self._process_file(audio_file)
                    if result is not None:
                        batch_results_df.append(result)
                        processed_files_in_current_batch.append(audio_file)

                    if progress_callback:
                        try:
                            progress_callback(
                                file_index, total_files, audio_file.name,
                                current_batch_num, total_batches
                            )
                        except Exception as e:
                            print(f"Progress callback error: {e}")

            # --- Save batch if we have results ---
            if batch_results_df:
                relative_paths = [self._get_relative_path(f) for f in processed_files_in_current_batch]
                self.checkpoint_manager.start_batch(current_batch_num, relative_paths)

                batch_path = self._process_batch(batch_results_df, current_batch_num, stop_event=stop_event)

                if batch_path:
                    # One atomic save: marking the batch complete and its files
                    # processed must not be separable by a kill signal.
                    self.checkpoint_manager.commit_batch(
                        current_batch_num,
                        [self._get_relative_path(f) for f in processed_files_in_current_batch],
                    )

                    print(f"Batch {current_batch_num} completed successfully with {len(processed_files_in_current_batch)} files")
                    updated_resume_info = self.checkpoint_manager.get_resume_info()
                    current_progress = updated_resume_info['processed_files_count']
                    print(f"Progress update: {current_progress}/{total_files} files completed")

                else:
                    if stop_event and stop_event.is_set():
                        print("=== Batch save cancelled by user (stop_event set) ===")
                        return {
                            "status": "cancelled",
                            "processed": processed_count + batch_end,
                            "total": total_files,
                            "message": "Processing was cancelled by user",
                            "run_info": run_info,
                        }

                    print(f"Error: Batch {current_batch_num} save failed")
                    for file_in_batch in processed_files_in_current_batch:
                        relative_path = self._get_relative_path(file_in_batch)
                        try:
                            self.failed_files_manager.add(relative_path)
                        except OSError as e:
                            print(f"WARNING: cannot save failed-file checkpoint: {e}")
                    print(f"Marked {len(processed_files_in_current_batch)} files as failed")

                current_batch_num += 1

        # Allow cancellation before/at aggregation to avoid heavy IO during stop.
        if stop_event and stop_event.is_set():
            print("=== Aggregation cancelled by user (stop_event set) ===")
            final_resume_info = self.checkpoint_manager.get_resume_info()
            return {
                "status": "cancelled",
                "processed": final_resume_info["processed_files_count"],
                "total": len(all_audio_files),
                "message": "Processing was cancelled by user",
                "run_info": run_info,
            }

        print("=== All batches processed, starting result aggregation ===")
        agg_ok = self._aggregate_results(stop_event=stop_event)
        if (stop_event and stop_event.is_set()) or not agg_ok:
            final_resume_info = self.checkpoint_manager.get_resume_info()
            return {
                "status": "cancelled",
                "processed": final_resume_info["processed_files_count"],
                "total": len(all_audio_files),
                "message": "Processing was cancelled by user",
                "run_info": run_info,
            }
        
        # Print final statistics
        final_resume_info = self.checkpoint_manager.get_resume_info()
        print(f"Processing completed! Final statistics:")
        print(f"   - Successfully processed files: {final_resume_info['processed_files_count']}")
        print(f"   - Completed batches: {final_resume_info['completed_batches_count']}")
        print(f"   - Failed files: {len(self.failed_files_manager.processed_files)}")
        
        return {
            "status": "completed",
            "processed": final_resume_info['processed_files_count'],
            "total": len(all_audio_files),
            "run_info": run_info
        }
