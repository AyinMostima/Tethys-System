import pytest
import pandas as pd
from pathlib import Path
import tempfile

from tethys_system.utils.analyzer_runner import AnalyzerRunner
from tethys_system.analyzer.base import BaseAnalyzer
from tethys_system.utils.config import ConfigManager

# Mock Analyzer for testing purposes
class MockAnalyzer(BaseAnalyzer):
    def run(self) -> pd.DataFrame:
        print(f"Running MockAnalyzer on {self.audio_path}...")
        return pd.DataFrame({'mock_metric': [100], 'file': [self.audio_path.name]})

@pytest.fixture
def mock_config():
    """Provides a mock ConfigManager instance."""
    # Create a dummy config file
    with tempfile.NamedTemporaryFile(mode='w', suffix=".json", delete=False) as tmp:
        tmp.write('{"global": {}, "analyzer": {"mock": {"enabled": true}}}')
        config_path = tmp.name
    
    # Reset singleton and load new config
    ConfigManager._instance = None
    config = ConfigManager(config_path=config_path)
    
    yield config
    
    Path(config_path).unlink()

@pytest.fixture
def sample_audio_file():
    """Creates a dummy audio file for testing."""
    with tempfile.NamedTemporaryFile(suffix=".wav", delete=False) as tmp:
        audio_path = tmp.name
    
    yield Path(audio_path)
    
    Path(audio_path).unlink()

def test_analyzer_runner_execution(mock_config, sample_audio_file):
    """
    Test that the AnalyzerRunner can correctly initialize and run a mock analyzer.
    """
    # Define a mapping from config names to analyzer classes
    analyzer_mapping = {
        'mock': MockAnalyzer
    }
    
    # Initialize the runner
    runner = AnalyzerRunner(str(sample_audio_file), mock_config, analyzer_mapping)
    
    # Run the analysis
    results_df = runner.run_analysis()
    
    # Verify the results
    assert not results_df.empty
    assert 'mock_metric' in results_df.columns
    assert results_df['mock_metric'].iloc[0] == 100
    assert results_df['file'].iloc[0] == sample_audio_file.name

def test_analyzer_runner_with_no_enabled_analyzers(mock_config, sample_audio_file):
    """
    Test that the AnalyzerRunner returns an empty DataFrame if no analyzers are enabled.
    """
    # Create a different mapping where the 'mock' analyzer is not present
    analyzer_mapping = {
        'another_analyzer': MockAnalyzer
    }
    
    runner = AnalyzerRunner(str(sample_audio_file), mock_config, analyzer_mapping)
    results_df = runner.run_analysis()
    
    assert results_df.empty 