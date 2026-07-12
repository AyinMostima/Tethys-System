import os
import pandas as pd
from pathlib import Path
from typing import Dict, List
from tethys_system.utils.checkpoint import CheckpointManager

class Aggregator:
    def __init__(self, master_results_path: str, group_by: str):
        self.master_results_path = Path(master_results_path)
        self.group_by = group_by

    def _load_master(self) -> pd.DataFrame:
        if not self.master_results_path.exists():
            raise FileNotFoundError(f"Master results file not found: {self.master_results_path}")

        suffix = self.master_results_path.suffix.lower()
        if suffix == ".pkl":
            return pd.read_pickle(self.master_results_path)
        if suffix in {".xlsx", ".xls"}:
            return pd.read_excel(self.master_results_path)

        raise ValueError(f"Unsupported master results format: {self.master_results_path}")

    def aggregate_data(self, metrics_to_aggregate: Dict[str, List[str]]) -> pd.DataFrame:
        """
        Aggregate metrics by a grouping column.

        Args:
            metrics_to_aggregate: Mapping of metric column name -> list of aggregation functions.

        Returns:
            Aggregated DataFrame with flattened column names like '<metric>_<agg>'.
        """
        df = self._load_master()
        if df is None or df.empty:
            return pd.DataFrame()

        if self.group_by not in df.columns:
            raise KeyError(f"Group-by column not found: {self.group_by}")

        agg_df = df.groupby(self.group_by, dropna=False).agg(metrics_to_aggregate)
        agg_df.columns = [f"{col}_{func}" for col, func in agg_df.columns.to_flat_index()]
        return agg_df.reset_index()

class ResultAggregator:
    def __init__(self, input_dir: str, output_dir: str, checkpoint_path: str):  
        self.input_dir = Path(input_dir)
        self.output_dir = Path(output_dir)
        self.checkpoint_manager = CheckpointManager(checkpoint_path)
        self.output_dir.mkdir(parents=True, exist_ok=True)

    def run(self):
        """
        Aggregates analysis results from subdirectories.
        """
        subfolders = [f for f in self.input_dir.iterdir() if f.is_dir()]

        for folder in subfolders:
            if self.checkpoint_manager.is_processed(str(folder)):
                print(f"Skipping already aggregated folder: {folder.name}")
                continue
            
            # Assuming the structure from mergeasasheetbatch.py
            # and that each folder contains a final_merge_df_all_batches.pkl
            pkl_file = folder / "data" / "final_merge_df_all_batches.pkl"

            if pkl_file.exists():
                print(f"Aggregating results from {folder.name}")
                df = pd.read_pickle(pkl_file)
                
                try:
                    place = ''.join(filter(str.isalpha, folder.name.split('-')[0]))
                    level = int(folder.name.split('-')[-1])
                    df['place'] = place
                    df['level'] = level
                except (ValueError, IndexError):
                    print(f"Could not parse place/level from folder name: {folder.name}")
                    # Continue without this metadata or handle as an error
                
                output_file = self.output_dir / f"aggregated_{folder.name}.pkl"
                df.to_pickle(output_file)
                
                self.checkpoint_manager.add(str(folder))
                print(f"Saved aggregated data to {output_file}")
            else:
                print(f"No result file found in {folder}") 
