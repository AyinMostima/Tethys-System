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
    c2 = ConfigManager()
    assert c1 is c2
    assert c1.config_path == temp_config_file


def test_config_manager_does_not_discard_an_explicit_path(temp_config_file, tmp_path):
    """A second, explicit config must be loaded -- not silently ignored.

    The singleton used to return early once initialized, so callers who passed
    a new config kept reading the previously loaded one with no error. Variant
    sweeps built that way compared a config against itself.
    """
    ConfigManager._instance = None
    first = ConfigManager(config_path=temp_config_file)
    assert first.global_.device == "cpu"

    other = tmp_path / "other.json"
    other.write_text(json.dumps({
        "global": {"device": "cuda"},
        "analyzer": {"acoustic": {"enabled": False}},
    }), encoding="utf-8")

    second = ConfigManager(config_path=other)
    assert second.global_.device == "cuda"
    assert second.analyzer.acoustic.enabled is False
    assert second.config_path == other


def test_config_is_copyable_and_picklable_without_touching_the_singleton(temp_config_file):
    """copy/deepcopy/pickle must yield detached instances.

    All three reconstruct through __new__, which returns the singleton. Without
    the explicit hooks, copying a config to modify it -- or merely unpickling
    one in a worker process -- rewrites the global configuration instead.
    """
    import copy
    import pickle

    ConfigManager._instance = None
    cfg = ConfigManager(config_path=temp_config_file)

    for clone in (copy.copy(cfg), copy.deepcopy(cfg), pickle.loads(pickle.dumps(cfg))):
        assert clone is not cfg
        assert clone.global_.device == "cpu"

    detached = copy.deepcopy(cfg)
    detached._config.global_.device = "cuda"
    assert cfg.global_.device == "cpu" 