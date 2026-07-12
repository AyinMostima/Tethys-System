import pytest
import json
import shutil
from pathlib import Path
from tethys_system.utils.config import ConfigManager

# Use project-local temp directory to avoid Windows permission issues
_TEST_TMP_ROOT = Path(__file__).parent.parent.parent / ".test_tmp"

@pytest.fixture
def temp_config_file():
    config_dir = _TEST_TMP_ROOT / "config_test"
    if config_dir.exists():
        shutil.rmtree(config_dir, ignore_errors=True)
    config_dir.mkdir(parents=True, exist_ok=True)
    
    config_data = {
        "global": {"device": "cpu"},
        "analyzer": {"acoustic": {"enabled": True}}
    }
    config_file = config_dir / "config.json"
    with open(config_file, 'w') as f:
        json.dump(config_data, f)
    yield config_file
    # Cleanup
    shutil.rmtree(config_dir, ignore_errors=True)

def test_config_manager_loads_correctly(temp_config_file):
    # Reset singleton instance for isolated test
    ConfigManager._instance = None
    config = ConfigManager(config_path=temp_config_file)
    assert config.global_.device == "cpu"
    assert config.analyzer.acoustic.enabled is True

def test_config_manager_file_not_found():
    # Reset singleton instance for isolated test
    ConfigManager._instance = None
    with pytest.raises(FileNotFoundError):
        ConfigManager(config_path="non_existent_config.json")

def test_config_manager_is_singleton(temp_config_file):
    ConfigManager._instance = None
    c1 = ConfigManager(config_path=temp_config_file)
    c2 = ConfigManager(config_path="some_other_path.json")
    assert c1 is c2
    assert c1.config_path == temp_config_file 