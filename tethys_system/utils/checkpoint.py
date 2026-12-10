import json
import re
import threading
from pathlib import Path
from typing import Any, Dict, List, Optional, Set, Union

import filelock

# Consecutive checkpoint write failures tolerated before aborting the run.
_MAX_CHECKPOINT_SAVE_FAILURES = 3

_BATCH_RESULT_RE = re.compile(r"^batch_(\d+)_results\.(pkl|xlsx|xls)$", re.IGNORECASE)


def _batch_file_is_readable(batch_file: Path) -> bool:
    """True if the batch result file deserializes, i.e. it was written in full."""
    import pandas as pd

    try:
        if batch_file.suffix.lower() == ".pkl":
            pd.read_pickle(batch_file)
        else:
            pd.read_excel(batch_file)
        return True
    except Exception:
        return False


class CheckpointManager:
    DEFAULT_VERSION = 1
    _MAX_SAVE_FAILURES = _MAX_CHECKPOINT_SAVE_FAILURES

    def __init__(
        self,
        checkpoint_file: Union[str, Path] = "tethys_checkpoint.json",
        batch_state_file: Optional[Union[str, Path]] = None,
    ):
        self.checkpoint_file = Path(checkpoint_file)
        self.batch_state_file = (
            Path(batch_state_file)
            if batch_state_file is not None
            else self.checkpoint_file.with_name("tethys_batch_state.json")
        )
        self.lock_file = self.checkpoint_file.with_suffix(self.checkpoint_file.suffix + ".lock")

        self._version: int = self.DEFAULT_VERSION
        self._consecutive_save_failures: int = 0
        self._processed_files: Set[str] = set()
        self._batch_state: Dict[str, Any] = self._default_batch_state()
        # Thread lock protects in-memory state (_processed_files, _batch_state)
        # from concurrent read-modify-write cycles.  filelock guards only
        # file I/O; without this, concurrent add()/add_batch() can lose writes.
        self._state_lock = threading.Lock()

        self._load_or_initialize()

    @staticmethod
    def _default_batch_state() -> Dict[str, Any]:
        return {
            "last_batch_num": -1,
            "batch_files": {},
            "completed_batches": [],
        }

    def _load_or_initialize(self) -> None:
        if not self.checkpoint_file.exists():
            self.checkpoint_file.parent.mkdir(parents=True, exist_ok=True)
            self._save_checkpoint()
            return

        with open(self.checkpoint_file, "r", encoding="utf-8") as f:
            data = json.load(f)

        self._version = int(data.get("version", self.DEFAULT_VERSION))
        self._processed_files = set(data.get("processed_files", []))

        batch_state = data.get("batch_state")
        if isinstance(batch_state, dict):
            self._batch_state = self._normalize_batch_state(batch_state)
            return

        # Legacy support: allow a separate batch state file if present.
        if self.batch_state_file.exists():
            with open(self.batch_state_file, "r", encoding="utf-8") as f:
                legacy_batch_state = json.load(f)
            if isinstance(legacy_batch_state, dict):
                self._batch_state = self._normalize_batch_state(legacy_batch_state)
                self._save_checkpoint()

    @staticmethod
    def _normalize_batch_state(batch_state: Dict[str, Any]) -> Dict[str, Any]:
        normalized = CheckpointManager._default_batch_state()

        normalized["last_batch_num"] = int(batch_state.get("last_batch_num", -1))
        normalized["batch_files"] = dict(batch_state.get("batch_files", {}))

        completed = batch_state.get("completed_batches", [])
        if isinstance(completed, list):
            normalized["completed_batches"] = [int(x) for x in completed]
        else:
            normalized["completed_batches"] = []

        return normalized

    def _save_checkpoint(self) -> None:
        """Save checkpoint state to disk.

        Logs a warning on disk errors (e.g. quota exceeded) but does NOT
        crash, so the run can continue.  In-memory state remains intact and
        will be persisted on the next successful save event.
        """
        payload = {
            "version": self._version,
            "processed_files": sorted(self._processed_files),
            "batch_state": self._batch_state,
        }

        self.checkpoint_file.parent.mkdir(parents=True, exist_ok=True)
        try:
            with filelock.FileLock(str(self.lock_file)):
                # Atomic write: write to temp file first, then rename.
                # This prevents data loss if the process crashes mid-write,
                # because rename is atomic on both NTFS and ext4.
                tmp = self.checkpoint_file.with_suffix(".tmp")
                with open(tmp, "w", encoding="utf-8") as f:
                    json.dump(payload, f, indent=2, ensure_ascii=True)
                tmp.replace(self.checkpoint_file)
        except OSError as e:
            # Clean up partially written temp file
            try:
                tmp_path = self.checkpoint_file.with_suffix(".tmp")
                if tmp_path.exists():
                    tmp_path.unlink()
            except OSError:
                pass
            # One transient failure is survivable -- in-memory state is intact
            # and the next save retries. Repeated failures are not: the run
            # keeps computing while the checkpoint silently falls behind, and
            # the next resume then deletes or recomputes everything written
            # since. Stop before that state is reached.
            self._consecutive_save_failures += 1
            print(
                f"WARNING: checkpoint save failed (disk error, "
                f"{self._consecutive_save_failures}/{self._MAX_SAVE_FAILURES}): {e}"
            )
            if self._consecutive_save_failures >= self._MAX_SAVE_FAILURES:
                raise RuntimeError(
                    f"Checkpoint could not be written {self._consecutive_save_failures} "
                    f"times in a row ({self.checkpoint_file}). Refusing to continue: "
                    f"results would be produced that no resume can account for."
                ) from e
            print("In-memory state is intact; will retry on next save event.")
            return

        self._consecutive_save_failures = 0

        # Keep a separate batch state file for compatibility/debugging.
        if self.batch_state_file != self.checkpoint_file:
            try:
                self.batch_state_file.parent.mkdir(parents=True, exist_ok=True)
                with open(self.batch_state_file, "w", encoding="utf-8") as f:
                    json.dump(self._batch_state, f, indent=2, ensure_ascii=True)
            except Exception:
                pass

    @property
    def processed_files(self) -> Set[str]:
        return self._processed_files.copy()

    def add(self, file_path: str) -> None:
        with self._state_lock:
            if file_path not in self._processed_files:
                self._processed_files.add(file_path)
                self._save_checkpoint()

    def remove(self, file_path: str) -> None:
        with self._state_lock:
            if file_path in self._processed_files:
                self._processed_files.remove(file_path)
                self._save_checkpoint()

    def add_batch(self, file_paths: List[str]) -> None:
        """Register multiple files as processed in a single save.

        This is more efficient than calling ``add()`` in a loop because
        the checkpoint file is written only once instead of N times,
        reducing I/O overhead and the crash-window.
        """
        with self._state_lock:
            new = set(file_paths) - self._processed_files
            if new:
                self._processed_files.update(new)
                self._save_checkpoint()

    def is_processed(self, file_path: str) -> bool:
        return file_path in self._processed_files

    def get_next_batch_num(self, intermediate_dir: Union[str, Path]) -> int:
        intermediate_dir = Path(intermediate_dir)

        max_from_files = -1
        if intermediate_dir.exists():
            for p in intermediate_dir.iterdir():
                if not p.is_file():
                    continue
                m = _BATCH_RESULT_RE.match(p.name)
                if not m:
                    continue
                max_from_files = max(max_from_files, int(m.group(1)))

        max_from_state = int(self._batch_state.get("last_batch_num", -1))
        completed = self._batch_state.get("completed_batches", [])
        max_completed = max(completed) if isinstance(completed, list) and completed else -1

        return max(max_from_files, max_from_state, max_completed) + 1

    def start_batch(self, batch_num: int, file_paths: List[Union[str, Path]]) -> None:
        self._batch_state["last_batch_num"] = int(batch_num)
        self._batch_state["batch_files"][str(batch_num)] = [str(p) for p in file_paths]
        self._save_checkpoint()

    def complete_batch(self, batch_num: int) -> None:
        batch_num = int(batch_num)
        if batch_num not in self._batch_state["completed_batches"]:
            self._batch_state["completed_batches"].append(batch_num)
        self._save_checkpoint()

    def commit_batch(self, batch_num: int, file_paths: List[str]) -> None:
        """Mark a batch complete and its files processed in ONE atomic save.

        complete_batch() followed by add_batch() is two independent writes. A
        job killed between them leaves the batch recorded as complete while its
        files are not recorded as processed: cleanup then keeps the batch file,
        run() recomputes the very same files into the next batch, and the master
        table ends up with duplicated rows -- silently, with status "completed".
        """
        with self._state_lock:
            batch_num = int(batch_num)
            if batch_num not in self._batch_state["completed_batches"]:
                self._batch_state["completed_batches"].append(batch_num)
            self._processed_files.update(file_paths)
            self._save_checkpoint()

    def is_batch_completed(self, batch_num: int) -> bool:
        return int(batch_num) in self._batch_state.get("completed_batches", [])

    def get_batch_files(self, batch_num: int) -> List[str]:
        return list(self._batch_state.get("batch_files", {}).get(str(batch_num), []))

    def cleanup_incomplete_batches(
        self,
        intermediate_dir: Union[str, Path],
        file_format: Optional[str] = None,
    ) -> List[str]:
        intermediate_dir = Path(intermediate_dir)
        cleaned_files: List[str] = []

        formats: List[str]
        if file_format:
            formats = [file_format.lstrip(".").lower()]
        else:
            formats = []
            if list(intermediate_dir.glob("batch_*_results.xlsx")) or list(intermediate_dir.glob("batch_*_results.xls")):
                formats.append("xlsx")
            if list(intermediate_dir.glob("batch_*_results.pkl")):
                formats.append("pkl")

        processed_changed = False
        state_changed = False
        recovered_files: List[str] = []

        for fmt in formats:
            for batch_file in intermediate_dir.glob(f"batch_*_results.{fmt}"):
                m = _BATCH_RESULT_RE.match(batch_file.name)
                if not m:
                    continue
                batch_num = int(m.group(1))

                if self.is_batch_completed(batch_num):
                    continue

                # Not recorded as complete -- but the batch file itself is the
                # evidence, not the checkpoint. A file that deserializes was
                # written in full, so the checkpoint is the stale party (the job
                # died before committing, or the checkpoint was lost/rolled
                # back). Deleting on that basis destroyed results that had cost
                # hours to compute. Adopt them instead, and only delete what is
                # genuinely unreadable.
                recorded = self.get_batch_files(batch_num)
                if recorded and _batch_file_is_readable(batch_file):
                    self._batch_state["completed_batches"].append(batch_num)
                    self._processed_files.update(recorded)
                    processed_changed = True
                    state_changed = True
                    recovered_files.append(str(batch_file))
                    continue

                for file_path in recorded:
                    if file_path in self._processed_files:
                        self._processed_files.discard(file_path)
                        processed_changed = True

                self._batch_state.get("batch_files", {}).pop(str(batch_num), None)
                state_changed = True

                try:
                    batch_file.unlink()
                except FileNotFoundError:
                    pass
                cleaned_files.append(str(batch_file))

        if processed_changed or state_changed:
            self._save_checkpoint()

        if recovered_files:
            print(
                f"Recovered {len(recovered_files)} complete batch file(s) missing "
                f"from the checkpoint: {[Path(f).name for f in recovered_files]}"
            )

        return cleaned_files

    def get_resume_info(self) -> Dict[str, Any]:
        batch_files = self._batch_state.get("batch_files", {})
        return {
            "processed_files_count": len(self._processed_files),
            "completed_batches_count": len(self._batch_state.get("completed_batches", [])),
            "last_batch_num": int(self._batch_state.get("last_batch_num", -1)),
            "completed_batches": list(self._batch_state.get("completed_batches", [])),
            "total_batch_files": len(batch_files) if isinstance(batch_files, dict) else 0,
        }

    def get_checkpoint_stats(self) -> Dict[str, Any]:
        return {
            "checkpoint_file_exists": self.checkpoint_file.exists(),
            "batch_state_file_exists": self.batch_state_file.exists(),
            "processed_files_count": len(self._processed_files),
            "completed_batches_count": len(self._batch_state.get("completed_batches", [])),
            "sample_processed_files": list(self._processed_files)[:5],
        }


class SensitivityCheckpointManager:
    """
    Unified checkpoint manager for sensitivity analysis.
    
    Tracks completed (variant_id, audio_file) evaluation pairs and supports
    incremental save and resume functionality.
    
    Usage:
        ckpt = SensitivityCheckpointManager(output_dir / "sensitivity_checkpoint.json")
        
        for vid, fp in evaluations:
            if ckpt.is_completed(vid, fp):
                continue  # Skip completed evaluations
            
            result = compute_metrics(...)
            ckpt.add_result(vid, fp, result)
            
            if ckpt.completed_count % 10 == 0:
                ckpt.update_csv(output_dir / "results.csv")
    """
    
    VERSION = 1
    
    def __init__(
        self,
        checkpoint_file: Union[str, Path],
        results_file: Optional[Union[str, Path]] = None,
    ):
        self.checkpoint_file = Path(checkpoint_file)
        self.results_file = (
            Path(results_file) if results_file 
            else self.checkpoint_file.with_suffix(".jsonl")
        )
        self.lock_file = self.checkpoint_file.with_suffix(".lock")
        
        self._version: int = self.VERSION
        self._completed_evals: Set[str] = set()  # "variant_id::audio_file" keys
        self._metadata: Dict[str, Any] = {}
        self._start_time: Optional[str] = None
        
        self._load_or_initialize()
    
    def _make_key(self, variant_id: str, audio_file: str) -> str:
        """Create a unique key for (variant_id, audio_file) pair."""
        return f"{variant_id}::{audio_file}"
    
    def _parse_key(self, key: str) -> tuple:
        """Parse key back to (variant_id, audio_file)."""
        parts = key.split("::", 1)
        return (parts[0], parts[1]) if len(parts) == 2 else (key, "")
    
    def _load_or_initialize(self) -> None:
        """Load existing checkpoint or initialize new one."""
        if not self.checkpoint_file.exists():
            self.checkpoint_file.parent.mkdir(parents=True, exist_ok=True)
            self._start_time = self._get_timestamp()
            self._save()
            return
        
        try:
            with open(self.checkpoint_file, "r", encoding="utf-8") as f:
                data = json.load(f)
            
            self._version = int(data.get("version", self.VERSION))
            self._completed_evals = set(data.get("completed_evals", []))
            self._metadata = data.get("metadata", {})
            self._start_time = data.get("start_time")
        except Exception:
            # If checkpoint is corrupted, try to recover from results file
            self._recover_from_results()
    
    def _recover_from_results(self) -> None:
        """Recover checkpoint state from results JSONL file."""
        self._completed_evals = set()
        if self.results_file.exists():
            try:
                with open(self.results_file, "r", encoding="utf-8") as f:
                    for line in f:
                        if line.strip():
                            row = json.loads(line)
                            vid = row.get("variant_id", "")
                            af = row.get("audio_file", "")
                            if vid and af:
                                self._completed_evals.add(self._make_key(vid, af))
            except Exception:
                pass
        self._start_time = self._get_timestamp()
        self._save()
    
    @staticmethod
    def _get_timestamp() -> str:
        from datetime import datetime
        return datetime.now().isoformat()
    
    def _save(self) -> None:
        """Save checkpoint state to file (atomic write-then-rename).

        Logs a warning on disk errors (e.g. quota exceeded) but does NOT
        crash, so the run can continue.
        """
        payload = {
            "version": self._version,
            "completed_evals": sorted(self._completed_evals),
            "completed_count": len(self._completed_evals),
            "metadata": self._metadata,
            "start_time": self._start_time,
            "last_update": self._get_timestamp(),
        }
        
        self.checkpoint_file.parent.mkdir(parents=True, exist_ok=True)
        try:
            with filelock.FileLock(str(self.lock_file)):
                tmp = self.checkpoint_file.with_suffix(".tmp")
                with open(tmp, "w", encoding="utf-8") as f:
                    json.dump(payload, f, indent=2, ensure_ascii=True)
                tmp.replace(self.checkpoint_file)
        except OSError as e:
            print(f"WARNING: sensitivity checkpoint save failed (disk error): {e}")
            print("In-memory state is intact; will retry on next save event.")
            try:
                tmp_path = self.checkpoint_file.with_suffix(".tmp")
                if tmp_path.exists():
                    tmp_path.unlink()
            except OSError:
                pass
    
    def is_completed(self, variant_id: str, audio_file: str) -> bool:
        """Check if an evaluation is already completed."""
        return self._make_key(variant_id, audio_file) in self._completed_evals
    
    def mark_completed(self, variant_id: str, audio_file: str) -> None:
        """Mark an evaluation as completed."""
        key = self._make_key(variant_id, audio_file)
        if key not in self._completed_evals:
            self._completed_evals.add(key)
            self._save()
    
    def add_result(self, variant_id: str, audio_file: str, result: Dict[str, Any]) -> None:
        """Add a result and mark as completed. Appends to JSONL file.

        Logs a warning on disk errors but does NOT crash.
        """
        # Ensure result has required fields
        result["variant_id"] = variant_id
        result["audio_file"] = audio_file
        
        # Append to JSONL results file (under lock for multi-process safety)
        self.results_file.parent.mkdir(parents=True, exist_ok=True)
        try:
            with filelock.FileLock(str(self.lock_file)):
                with open(self.results_file, "a", encoding="utf-8") as f:
                    f.write(json.dumps(result, default=str) + "\n")
        except OSError as e:
            print(f"WARNING: sensitivity result append failed (disk error): {e}")
        
        # Mark as completed
        self.mark_completed(variant_id, audio_file)
    
    @property
    def completed_count(self) -> int:
        """Number of completed evaluations."""
        return len(self._completed_evals)
    
    def get_completed_pairs(self) -> List[tuple]:
        """Get list of completed (variant_id, audio_file) pairs."""
        return [self._parse_key(k) for k in self._completed_evals]
    
    def update_csv(self, csv_path: Union[str, Path]) -> int:
        """Update CSV file from JSONL results. Returns row count."""
        import pandas as pd
        
        rows = []
        if self.results_file.exists():
            with open(self.results_file, "r", encoding="utf-8") as f:
                for line in f:
                    if line.strip():
                        rows.append(json.loads(line))
        
        if rows:
            df = pd.DataFrame(rows)
            df.to_csv(csv_path, index=False)
            return len(df)
        return 0
    
    def set_metadata(self, key: str, value: Any) -> None:
        """Set metadata value (e.g., total_evals, config_hash)."""
        self._metadata[key] = value
        self._save()
    
    def get_metadata(self, key: str, default: Any = None) -> Any:
        """Get metadata value."""
        return self._metadata.get(key, default)
    
    def get_resume_info(self) -> Dict[str, Any]:
        """Get information for resume display."""
        return {
            "completed_count": self.completed_count,
            "start_time": self._start_time,
            "last_update": self._metadata.get("last_update"),
            "total_evals": self._metadata.get("total_evals"),
            "results_file": str(self.results_file),
        }
    
    def reset(self) -> None:
        """Reset checkpoint (delete all progress)."""
        self._completed_evals = set()
        self._metadata = {}
        self._start_time = self._get_timestamp()
        self._save()
        
        # Also delete results file
        if self.results_file.exists():
            self.results_file.unlink()
