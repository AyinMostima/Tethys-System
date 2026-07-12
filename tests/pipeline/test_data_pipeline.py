import pytest
import pandas as pd
import numpy as np
import tempfile
from pathlib import Path

from tethys_system.utils.merger import Merger
from tethys_system.utils.aggregator import Aggregator

@pytest.fixture
def sample_batch_results():
    """Generate sample batch results and save them to a temporary directory."""
    with tempfile.TemporaryDirectory() as tmpdir:
        intermediate_dir = Path(tmpdir)
        num_batches = 3
        
        for i in range(num_batches):
            data = {
                'file_path': [f'audio_{i}_0.wav', f'audio_{i}_1.wav'],
                'acoustic_complexity': [np.random.rand(), np.random.rand()],
                'peak_count': [np.random.randint(10, 20), np.random.randint(5, 15)],
                'mean_dissonance': [np.random.uniform(0.1, 0.5), np.random.uniform(0.2, 0.6)]
            }
            df = pd.DataFrame(data)
            df.to_pickle(intermediate_dir / f"batch_{i}_results.pkl")
        
        yield intermediate_dir

def test_merger_and_aggregator_pipeline(sample_batch_results):
    """
    Test the full data pipeline from merging batch results to aggregating them.
    """
    intermediate_dir = sample_batch_results
    
    # 1. Test Merger
    merger = Merger(str(intermediate_dir))
    master_df = merger.merge_results()
    
    # Check that the merged DataFrame has the correct number of rows (3 batches * 2 files/batch)
    assert len(master_df) == 6
    assert 'file_path' in master_df.columns
    assert 'acoustic_complexity' in master_df.columns

    # 2. Save the merged DataFrame to a temporary file for the aggregator
    with tempfile.NamedTemporaryFile(suffix=".pkl", delete=False) as tmp_master:
        master_df.to_pickle(tmp_master.name)
        master_file_path = tmp_master.name

    # 3. Test Aggregator
    aggregator = Aggregator(master_file_path, 'file_path')
    aggregated_df = aggregator.aggregate_data(
        metrics_to_aggregate={
            'acoustic_complexity': ['mean', 'std'],
            'peak_count': ['sum'],
            'mean_dissonance': ['mean']
        }
    )
    
    # Check aggregation results
    # The aggregator in this context will just return the data since we are grouping by a unique key.
    # A more sophisticated test could group by a non-unique key.
    assert len(aggregated_df) == 6
    assert 'acoustic_complexity_mean' in aggregated_df.columns
    assert 'peak_count_sum' in aggregated_df.columns
    assert 'mean_dissonance_mean' in aggregated_df.columns
    
    # Clean up temporary master file
    Path(master_file_path).unlink()

def test_merger_with_no_files():
    """Test Merger with a directory containing no matching files."""
    with tempfile.TemporaryDirectory() as tmpdir:
        merger = Merger(str(tmpdir))
        master_df = merger.merge_results()
        assert master_df is None 