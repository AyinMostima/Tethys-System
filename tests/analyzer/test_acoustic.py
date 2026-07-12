import pytest
import pandas as pd
import json
import shutil
from pathlib import Path
from tethys_system.analyzer.acoustic import AcousticAnalyzer
from tethys_system.utils.config import ConfigManager

# Use project-local temp directory to avoid Windows permission issues
_TEST_TMP_ROOT = Path(__file__).parent.parent.parent / ".test_tmp"

@pytest.fixture
def acoustic_analyzer(silent_audio_file):
    # Create a temporary config directory
    config_dir = _TEST_TMP_ROOT / "acoustic_test"
    if config_dir.exists():
        shutil.rmtree(config_dir, ignore_errors=True)
    config_dir.mkdir(parents=True, exist_ok=True)
    
    # Create a temporary config file for the test
    config_data = {
        "global": {
            "device": "cpu", "num_processes": 1, "gain": 42, "vadc": 2, "sensitivity": -35
        },
        "analyzer": {"acoustic": {"enabled": True}}
    }
    config_file = config_dir / "config.json"
    with open(config_file, 'w') as f:
        json.dump(config_data, f)
    
    # Reset singleton and pass config path directly
    ConfigManager._instance = None
    config_manager = ConfigManager(config_path=config_file)
    
    yield AcousticAnalyzer(str(silent_audio_file), config_manager)
    
    # Cleanup
    shutil.rmtree(config_dir, ignore_errors=True)

def test_acoustic_analyzer_runs(acoustic_analyzer):
    results = acoustic_analyzer.run()
    assert isinstance(results, tuple)
    assert len(results) == 2
    
    df_indices, df_indices_per_bin = results
    assert isinstance(df_indices, pd.DataFrame)
    assert isinstance(df_indices_per_bin, pd.DataFrame)
    assert not df_indices.empty
    assert not df_indices_per_bin.empty
    
    # For silent audio, most indices should be zero or very close to it
    assert abs(df_indices['MEANf'].iloc[0]) < 1e-9
    # NDSI is expected to be NaN for silent audio
    assert pd.isna(df_indices['NDSI'].iloc[0]) 