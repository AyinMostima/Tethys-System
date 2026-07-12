import unittest
import tempfile
import json
from pathlib import Path
from unittest.mock import patch, MagicMock

from tethys_system.utils.checkpoint import CheckpointManager


class TestCheckpointManager(unittest.TestCase):
    def setUp(self):
        self.temp_dir = tempfile.mkdtemp()
        self.checkpoint_path = Path(self.temp_dir) / "test_checkpoint.json"
        self.manager = CheckpointManager(str(self.checkpoint_path))

    def test_basic_checkpoint_functionality(self):
        """Test basic checkpoint functionality"""
        # Add files to processed list
        self.manager.add("file1.wav")
        self.manager.add("file2.wav")
        
        # Check if files are marked as processed
        self.assertTrue(self.manager.is_processed("file1.wav"))
        self.assertTrue(self.manager.is_processed("file2.wav"))
        self.assertFalse(self.manager.is_processed("file3.wav"))
        
        # Verify persistence
        manager2 = CheckpointManager(str(self.checkpoint_path))
        self.assertTrue(manager2.is_processed("file1.wav"))
        self.assertTrue(manager2.is_processed("file2.wav"))

    def test_batch_state_management(self):
        """Test batch state management"""
        intermediate_dir = Path(self.temp_dir) / "intermediate"
        intermediate_dir.mkdir()
        
        # Test getting next batch number
        batch_num = self.manager.get_next_batch_num(intermediate_dir)
        self.assertEqual(batch_num, 0)
        
        # Start a batch
        files = ["file1.wav", "file2.wav", "file3.wav"]
        self.manager.start_batch(batch_num, files)
        
        # Verify batch state
        self.assertEqual(self.manager.get_batch_files(batch_num), [str(f) for f in files])
        self.assertFalse(self.manager.is_batch_completed(batch_num))
        
        # Complete batch
        self.manager.complete_batch(batch_num)
        self.assertTrue(self.manager.is_batch_completed(batch_num))
        
        # Next batch number should increment
        next_batch = self.manager.get_next_batch_num(intermediate_dir)
        self.assertEqual(next_batch, 1)

    def test_cleanup_incomplete_batches(self):
        """Test cleanup of incomplete batches functionality"""
        intermediate_dir = Path(self.temp_dir) / "intermediate"
        intermediate_dir.mkdir()
        
        # Create some fake batch files
        (intermediate_dir / "batch_0_results.xlsx").touch()
        (intermediate_dir / "batch_1_results.xlsx").touch()
        (intermediate_dir / "batch_2_results.xlsx").touch()
        
        # Set batch state: batch 0 and 2 completed, batch 1 incomplete
        files_batch0 = ["file1.wav", "file2.wav"]
        files_batch1 = ["file3.wav", "file4.wav"]  # This batch is incomplete
        files_batch2 = ["file5.wav", "file6.wav"]
        
        self.manager.start_batch(0, files_batch0)
        self.manager.complete_batch(0)
        
        self.manager.start_batch(1, files_batch1)
        # Note: batch 1 does not call complete_batch
        
        self.manager.start_batch(2, files_batch2)
        self.manager.complete_batch(2)
        
        # Mark some files as processed
        for f in files_batch0 + files_batch1 + files_batch2:
            self.manager.add(f)
        
        # Execute cleanup
        cleaned_files = self.manager.cleanup_incomplete_batches(intermediate_dir)
        
        # Verify results
        self.assertEqual(len(cleaned_files), 1)  # Should clean batch_1
        self.assertIn("batch_1_results.xlsx", cleaned_files[0])
        
        # Verify incomplete batch files are removed from processed list
        for f in files_batch1:
            self.assertFalse(self.manager.is_processed(f))
        
        # Verify complete batch files remain in processed list
        for f in files_batch0 + files_batch2:
            self.assertTrue(self.manager.is_processed(f))
        
        # Verify filesystem state
        self.assertTrue((intermediate_dir / "batch_0_results.xlsx").exists())
        self.assertFalse((intermediate_dir / "batch_1_results.xlsx").exists())
        self.assertTrue((intermediate_dir / "batch_2_results.xlsx").exists())

    def test_resume_info(self):
        """Test resume info functionality"""
        # Add some processed files
        for i in range(5):
            self.manager.add(f"file{i}.wav")
        
        # Add some batches
        self.manager.start_batch(0, ["file1.wav", "file2.wav"])
        self.manager.complete_batch(0)
        
        self.manager.start_batch(1, ["file3.wav", "file4.wav"])
        self.manager.complete_batch(1)
        
        # Get resume info
        resume_info = self.manager.get_resume_info()
        
        self.assertEqual(resume_info["processed_files_count"], 5)
        self.assertEqual(resume_info["last_batch_num"], 1)
        self.assertEqual(resume_info["completed_batches_count"], 2)
        self.assertEqual(resume_info["total_batch_files"], 2)

    def test_batch_numbering_with_existing_files(self):
        """Test batch numbering logic with existing files"""
        intermediate_dir = Path(self.temp_dir) / "intermediate"
        intermediate_dir.mkdir()
        
        # Create some existing batch files
        (intermediate_dir / "batch_5_results.xlsx").touch()
        (intermediate_dir / "batch_10_results.xlsx").touch()
        (intermediate_dir / "batch_15_results.xlsx").touch()
        
        # Set last batch number in state
        self.manager._batch_state["last_batch_num"] = 12
        
        # Next batch number should be max(15, 12) + 1 = 16
        next_batch = self.manager.get_next_batch_num(intermediate_dir)
        self.assertEqual(next_batch, 16)

    def test_persistence_of_batch_state(self):
        """Test persistence of batch state"""
        files = ["file1.wav", "file2.wav"]
        
        # Set state in first manager
        self.manager.start_batch(5, files)
        self.manager.complete_batch(5)
        
        # Create new manager instance
        manager2 = CheckpointManager(str(self.checkpoint_path))
        
        # Verify state was loaded correctly
        self.assertTrue(manager2.is_batch_completed(5))
        self.assertEqual(manager2.get_batch_files(5), [str(f) for f in files])
        
        resume_info = manager2.get_resume_info()
        self.assertEqual(resume_info["last_batch_num"], 5)
        self.assertEqual(resume_info["completed_batches_count"], 1)


if __name__ == '__main__':
    unittest.main() 