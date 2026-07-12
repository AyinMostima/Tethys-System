"""
Tests for checkpoint robustness under parallel execution.

Covers:
  1. add_batch() correctness and single-save efficiency
  2. Concurrent thread-safe writes via ThreadPoolExecutor
  3. Atomic write-then-rename crash safety
  4. SensitivityCheckpointManager concurrent add_result (JSONL + filelock)
  5. Full batch workflow matching the orchestrator parallel path
"""
import json
import tempfile
import threading
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path

import pytest

from tethys_system.utils.checkpoint import (
    CheckpointManager,
    SensitivityCheckpointManager,
)


@pytest.fixture
def temp_dir():
    """Create a temporary directory for test files."""
    with tempfile.TemporaryDirectory() as tmpdir:
        yield Path(tmpdir)


# ---------------------------------------------------------------
# 1. add_batch() basic correctness
# ---------------------------------------------------------------
class TestAddBatch:
    def test_add_batch_registers_all_files(self, temp_dir):
        """add_batch should register every file as processed."""
        mgr = CheckpointManager(str(temp_dir / "ckpt.json"))
        files = [f"file_{i}.wav" for i in range(20)]
        mgr.add_batch(files)
        for f in files:
            assert mgr.is_processed(f), f"{f} not marked processed"

    def test_add_batch_persists_after_reload(self, temp_dir):
        """State saved by add_batch must survive manager reload."""
        ckpt_path = temp_dir / "ckpt.json"
        mgr = CheckpointManager(str(ckpt_path))
        files = [f"audio_{i}.wav" for i in range(10)]
        mgr.add_batch(files)

        mgr2 = CheckpointManager(str(ckpt_path))
        for f in files:
            assert mgr2.is_processed(f)

    def test_add_batch_idempotent(self, temp_dir):
        """Calling add_batch with the same files twice should be a no-op."""
        mgr = CheckpointManager(str(temp_dir / "ckpt.json"))
        files = ["a.wav", "b.wav"]
        mgr.add_batch(files)
        mgr.add_batch(files)  # second call -- should not error
        assert mgr.is_processed("a.wav")
        assert mgr.is_processed("b.wav")

    def test_add_batch_merges_with_existing(self, temp_dir):
        """add_batch should merge with previously added files."""
        mgr = CheckpointManager(str(temp_dir / "ckpt.json"))
        mgr.add("old.wav")
        mgr.add_batch(["new1.wav", "new2.wav"])
        assert mgr.is_processed("old.wav")
        assert mgr.is_processed("new1.wav")
        assert mgr.is_processed("new2.wav")


# ---------------------------------------------------------------
# 2. Concurrent thread-safe writes (CheckpointManager)
# ---------------------------------------------------------------
class TestConcurrentCheckpointWrites:
    def test_concurrent_add_no_data_loss(self, temp_dir):
        """
        Multiple threads calling add() concurrently must not lose files.
        This simulates the worst case where checkpoint save is truly
        concurrent (the orchestrator currently serialises these, but the
        lock must still hold).
        """
        mgr = CheckpointManager(str(temp_dir / "ckpt.json"))
        n_threads = 8
        files_per_thread = 50
        all_files = [f"t{t}_f{i}.wav" for t in range(n_threads)
                     for i in range(files_per_thread)]

        def add_files(thread_id):
            for i in range(files_per_thread):
                mgr.add(f"t{thread_id}_f{i}.wav")

        with ThreadPoolExecutor(max_workers=n_threads) as pool:
            futures = [pool.submit(add_files, t) for t in range(n_threads)]
            for f in as_completed(futures):
                f.result()  # propagate exceptions

        # Reload from disk and verify zero loss
        mgr2 = CheckpointManager(str(temp_dir / "ckpt.json"))
        missing = [f for f in all_files if not mgr2.is_processed(f)]
        assert missing == [], f"Lost {len(missing)} files: {missing[:5]}..."

    def test_concurrent_add_batch_no_data_loss(self, temp_dir):
        """
        Multiple threads calling add_batch() concurrently.
        """
        mgr = CheckpointManager(str(temp_dir / "ckpt.json"))
        n_threads = 4
        files_per_batch = 25

        def add_batch(thread_id):
            batch = [f"t{thread_id}_f{i}.wav" for i in range(files_per_batch)]
            mgr.add_batch(batch)

        with ThreadPoolExecutor(max_workers=n_threads) as pool:
            futures = [pool.submit(add_batch, t) for t in range(n_threads)]
            for f in as_completed(futures):
                f.result()

        mgr2 = CheckpointManager(str(temp_dir / "ckpt.json"))
        total_expected = n_threads * files_per_batch
        total_found = sum(1 for t in range(n_threads)
                         for i in range(files_per_batch)
                         if mgr2.is_processed(f"t{t}_f{i}.wav"))
        assert total_found == total_expected, (
            f"Expected {total_expected} files, found {total_found}"
        )


# ---------------------------------------------------------------
# 3. Atomic write: .tmp file does not linger after success
# ---------------------------------------------------------------
class TestAtomicWrite:
    def test_no_tmp_file_left_after_save(self, temp_dir):
        """After a successful save, no .tmp file should remain."""
        ckpt_path = temp_dir / "ckpt.json"
        mgr = CheckpointManager(str(ckpt_path))
        mgr.add_batch([f"f{i}.wav" for i in range(10)])

        tmp_files = list(temp_dir.glob("*.tmp"))
        assert tmp_files == [], f"Leftover tmp files: {tmp_files}"
        assert ckpt_path.exists(), "Checkpoint file should exist"

    def test_checkpoint_valid_json_after_concurrent_writes(self, temp_dir):
        """Checkpoint file must be valid JSON after concurrent writes."""
        ckpt_path = temp_dir / "ckpt.json"
        mgr = CheckpointManager(str(ckpt_path))

        def writer(tid):
            for i in range(20):
                mgr.add(f"t{tid}_f{i}.wav")

        with ThreadPoolExecutor(max_workers=4) as pool:
            futures = [pool.submit(writer, t) for t in range(4)]
            for f in as_completed(futures):
                f.result()

        # The file must be parseable JSON
        with open(ckpt_path, "r", encoding="utf-8") as fh:
            data = json.load(fh)
        assert "processed_files" in data
        assert "batch_state" in data
        assert "version" in data


# ---------------------------------------------------------------
# 4. SensitivityCheckpointManager concurrent add_result
# ---------------------------------------------------------------
class TestSensitivityParallel:
    def test_concurrent_add_result_no_loss(self, temp_dir):
        """
        Multiple threads calling add_result() concurrently must not lose
        entries in the JSONL results file.
        """
        ckpt_path = temp_dir / "sens_ckpt.json"
        results_path = temp_dir / "results.jsonl"
        mgr = SensitivityCheckpointManager(
            str(ckpt_path), results_file=str(results_path)
        )

        n_threads = 4
        variants_per_thread = 20

        def add_results(tid):
            for i in range(variants_per_thread):
                mgr.add_result(
                    variant_id=f"v_{tid}_{i}",
                    audio_file=f"audio_{tid}.wav",
                    result={"metric": tid * 100 + i},
                )

        with ThreadPoolExecutor(max_workers=n_threads) as pool:
            futures = [pool.submit(add_results, t) for t in range(n_threads)]
            for f in as_completed(futures):
                f.result()

        # Verify JSONL line count
        with open(results_path, "r", encoding="utf-8") as fh:
            lines = [line.strip() for line in fh if line.strip()]
        expected = n_threads * variants_per_thread
        assert len(lines) == expected, (
            f"Expected {expected} JSONL lines, got {len(lines)}"
        )

        # Verify each line is valid JSON
        for i, line in enumerate(lines):
            try:
                json.loads(line)
            except json.JSONDecodeError:
                pytest.fail(f"JSONL line {i} is invalid JSON: {line[:80]}...")

    def test_sensitivity_checkpoint_persists(self, temp_dir):
        """SensitivityCheckpointManager state must survive reload."""
        ckpt_path = temp_dir / "sens_ckpt.json"
        results_path = temp_dir / "results.jsonl"
        mgr = SensitivityCheckpointManager(
            str(ckpt_path), results_file=str(results_path)
        )
        mgr.add_result("v1", "a.wav", {"x": 1})
        mgr.add_result("v2", "b.wav", {"x": 2})

        mgr2 = SensitivityCheckpointManager(
            str(ckpt_path), results_file=str(results_path)
        )
        assert mgr2.is_completed("v1", "a.wav")
        assert mgr2.is_completed("v2", "b.wav")
        assert not mgr2.is_completed("v3", "c.wav")

    def test_no_tmp_file_after_sensitivity_save(self, temp_dir):
        """Atomic write should not leave .tmp files for sensitivity ckpt."""
        ckpt_path = temp_dir / "sens_ckpt.json"
        mgr = SensitivityCheckpointManager(str(ckpt_path))
        mgr.mark_completed("v1", "a.wav")

        tmp_files = list(temp_dir.glob("*.tmp"))
        assert tmp_files == [], f"Leftover tmp files: {tmp_files}"


# ---------------------------------------------------------------
# 5. Full orchestrator-like batch workflow (parallel path)
# ---------------------------------------------------------------
class TestOrchestratorParallelWorkflow:
    def test_parallel_batch_then_checkpoint(self, temp_dir):
        """
        Simulate the orchestrator's parallel path:
          1. Multiple threads process files concurrently (pure computation)
          2. After convergence, a single thread does:
             start_batch -> complete_batch -> add_batch
          3. Verify state is correct after each batch
        """
        ckpt_path = temp_dir / "ckpt.json"
        intermediate = temp_dir / "intermediate"
        intermediate.mkdir()

        mgr = CheckpointManager(str(ckpt_path))
        batch_size = 10
        n_batches = 3

        for batch_num in range(n_batches):
            batch_files = [f"batch{batch_num}_f{i}.wav"
                           for i in range(batch_size)]

            # Simulate parallel file processing (just returns file name)
            results = {}
            with ThreadPoolExecutor(max_workers=4) as pool:
                futures = {
                    pool.submit(lambda f: f, fp): fp for fp in batch_files
                }
                for fut in as_completed(futures):
                    original = futures[fut]
                    results[original] = fut.result()

            # After convergence: single-thread checkpoint ops
            mgr.start_batch(batch_num, batch_files)
            # Simulate saving batch file
            batch_file = intermediate / f"batch_{batch_num}_results.pkl"
            batch_file.touch()
            mgr.complete_batch(batch_num)
            mgr.add_batch(batch_files)

        # Reload and verify full state
        mgr2 = CheckpointManager(str(ckpt_path))
        total_files = n_batches * batch_size
        processed = sum(
            1 for b in range(n_batches) for i in range(batch_size)
            if mgr2.is_processed(f"batch{b}_f{i}.wav")
        )
        assert processed == total_files

        for b in range(n_batches):
            assert mgr2.is_batch_completed(b)

        next_batch = mgr2.get_next_batch_num(intermediate)
        assert next_batch == n_batches

    def test_resume_after_partial_parallel_run(self, temp_dir):
        """
        Simulate a crash after batch 1 completes but batch 2 is incomplete:
        on resume, batch 2 files should NOT be marked as processed.
        """
        ckpt_path = temp_dir / "ckpt.json"
        intermediate = temp_dir / "intermediate"
        intermediate.mkdir()

        mgr = CheckpointManager(str(ckpt_path))

        # Batch 0: fully completed
        b0_files = ["b0_a.wav", "b0_b.wav", "b0_c.wav"]
        mgr.start_batch(0, b0_files)
        (intermediate / "batch_0_results.pkl").touch()
        mgr.complete_batch(0)
        mgr.add_batch(b0_files)

        # Batch 1: started but NOT completed (simulates crash)
        b1_files = ["b1_a.wav", "b1_b.wav", "b1_c.wav"]
        mgr.start_batch(1, b1_files)
        # NO complete_batch, NO add_batch -- crashed mid-batch

        # Reload = resume
        mgr2 = CheckpointManager(str(ckpt_path))
        for f in b0_files:
            assert mgr2.is_processed(f), f"batch 0 file {f} should be processed"
        for f in b1_files:
            assert not mgr2.is_processed(f), f"batch 1 file {f} should NOT be processed"
        assert mgr2.is_batch_completed(0)
        assert not mgr2.is_batch_completed(1)
