import pytest
import tempfile
import json
from pathlib import Path
from tethys_system.utils.checkpoint import CheckpointManager

@pytest.fixture
def temp_dir():
    """Create a temporary directory for test files."""
    with tempfile.TemporaryDirectory() as tmpdir:
        yield Path(tmpdir)

def test_init_with_nonexistent_path(temp_dir):
    """Test that CheckpointManager creates a new file if it doesn't exist."""
    checkpoint_path = temp_dir / "new_checkpoint.json"
    assert not checkpoint_path.exists()
    
    manager = CheckpointManager(str(checkpoint_path))
    assert checkpoint_path.exists()
    
    # Verify the created file has the correct initial structure
    with open(checkpoint_path, 'r') as f:
        data = json.load(f)
    assert "processed_files" in data
    assert "batch_state" in data
    assert "version" in data

def test_handling_corrupted_json(temp_dir):
    """Test how CheckpointManager handles a syntactically incorrect JSON file."""
    checkpoint_path = temp_dir / "corrupted.json"
    with open(checkpoint_path, 'w') as f:
        f.write("{'processed_files': [], 'batch_state': {")  # Invalid JSON
    
    with pytest.raises(json.JSONDecodeError):
        CheckpointManager(str(checkpoint_path))

def test_handling_empty_file(temp_dir):
    """Test how CheckpointManager handles an empty checkpoint file."""
    checkpoint_path = temp_dir / "empty.json"
    checkpoint_path.touch()
    
    # It should treat it as a loading error or initialize a default state.
    # Based on current implementation, it might raise JSONDecodeError.
    with pytest.raises(json.JSONDecodeError):
        CheckpointManager(str(checkpoint_path))

def test_get_next_batch_num_with_irrelevant_files(temp_dir):
    """
    Test that get_next_batch_num ignores files that don't match the pattern.
    """
    manager = CheckpointManager(temp_dir / "checkpoint.json")
    intermediate_dir = temp_dir / "intermediate"
    intermediate_dir.mkdir()
    
    # Create some irrelevant files
    (intermediate_dir / "some_other_file.txt").touch()
    (intermediate_dir / "results.pkl").touch()
    
    # Without any matching files, the next batch number should be 0
    next_batch = manager.get_next_batch_num(intermediate_dir)
    assert next_batch == 0
    
    # Add a correctly named file
    (intermediate_dir / "batch_5_results.pkl").touch()
    
    # Now it should be 6
    next_batch = manager.get_next_batch_num(intermediate_dir)
    assert next_batch == 6 