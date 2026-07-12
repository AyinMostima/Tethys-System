"""Tests for checkpoint manager resilience to disk errors (e.g. quota exceeded).

Verifies that CheckpointManager._save_checkpoint() and
SensitivityCheckpointManager._save() / add_result() gracefully
handle OSError without crashing the process.
"""
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch, MagicMock

from tethys_system.utils.checkpoint import CheckpointManager, SensitivityCheckpointManager


class TestCheckpointDiskError(unittest.TestCase):
    """CheckpointManager should log warnings, not crash, on disk errors."""

    def setUp(self):
        self.temp_dir = tempfile.mkdtemp()
        self.checkpoint_path = Path(self.temp_dir) / "test_ckpt.json"
        self.manager = CheckpointManager(str(self.checkpoint_path))

    def test_add_survives_oserror(self):
        """add() should not raise when json.dump triggers OSError."""
        # First add succeeds (creates file)
        self.manager.add("file1.wav")
        self.assertTrue(self.manager.is_processed("file1.wav"))

        # Simulate disk quota exceeded on subsequent save
        with patch("builtins.open", side_effect=OSError(122, "Disk quota exceeded")):
            # Should NOT raise
            self.manager.add("file2.wav")

        # In-memory state should still be updated
        self.assertTrue(self.manager.is_processed("file2.wav"))

    def test_add_batch_survives_oserror(self):
        """add_batch() should not raise when disk write fails."""
        with patch("builtins.open", side_effect=OSError(122, "Disk quota exceeded")):
            self.manager.add_batch(["a.wav", "b.wav", "c.wav"])

        # In-memory state intact
        self.assertTrue(self.manager.is_processed("a.wav"))
        self.assertTrue(self.manager.is_processed("b.wav"))
        self.assertTrue(self.manager.is_processed("c.wav"))

    def test_complete_batch_survives_oserror(self):
        """complete_batch() should not raise when disk write fails."""
        self.manager.start_batch(0, ["x.wav"])
        with patch("builtins.open", side_effect=OSError(122, "Disk quota exceeded")):
            self.manager.complete_batch(0)

        # In-memory state intact
        self.assertTrue(self.manager.is_batch_completed(0))


class TestSensitivityCheckpointDiskError(unittest.TestCase):
    """SensitivityCheckpointManager should log warnings on disk errors."""

    def setUp(self):
        self.temp_dir = tempfile.mkdtemp()
        self.checkpoint_path = Path(self.temp_dir) / "sens_ckpt.json"
        self.manager = SensitivityCheckpointManager(str(self.checkpoint_path))

    def test_mark_completed_survives_oserror(self):
        """mark_completed() should not raise on disk error."""
        with patch("builtins.open", side_effect=OSError(122, "Disk quota exceeded")):
            self.manager.mark_completed("v001", "audio1.wav")

        # In-memory state intact
        self.assertTrue(self.manager.is_completed("v001", "audio1.wav"))

    def test_add_result_survives_oserror(self):
        """add_result() should not raise on disk error."""
        with patch("builtins.open", side_effect=OSError(122, "Disk quota exceeded")):
            self.manager.add_result("v002", "audio2.wav", {"metric": 0.5})

        # In-memory state intact
        self.assertTrue(self.manager.is_completed("v002", "audio2.wav"))

    def test_recovery_after_transient_error(self):
        """After a transient disk error, the next save should succeed."""
        # First: cause a disk error
        with patch("builtins.open", side_effect=OSError(122, "Disk quota exceeded")):
            self.manager.mark_completed("v001", "audio1.wav")

        # Second: disk is back, save should work
        self.manager.mark_completed("v002", "audio2.wav")

        # Verify persistence by reloading
        manager2 = SensitivityCheckpointManager(str(self.checkpoint_path))
        # v002 was saved after disk recovered
        self.assertTrue(manager2.is_completed("v002", "audio2.wav"))
        # v001 may or may not be in file depending on timing, but is in memory
        # The important thing: v002 proves the save path recovered


if __name__ == "__main__":
    unittest.main()
