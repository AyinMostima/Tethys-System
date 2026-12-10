import pandas as pd
from pathlib import Path
from typing import List, Optional

class Merger:
    def __init__(self, intermediate_dir: str, pattern: str = "batch_*_results.pkl"):
        self.intermediate_dir = Path(intermediate_dir)
        self.pattern = pattern

    def merge_results(self) -> Optional[pd.DataFrame]:
        """
        Merge batch result files under an intermediate directory into a single DataFrame.

        Returns:
            pd.DataFrame if any batch results exist; otherwise None.
        """
        if not self.intermediate_dir.exists():
            return None

        batch_files = sorted(self.intermediate_dir.glob(self.pattern))
        if not batch_files:
            return None

        dataframes: List[pd.DataFrame] = []
        for batch_file in batch_files:
            try:
                if batch_file.suffix.lower() == ".pkl":
                    df = pd.read_pickle(batch_file)
                elif batch_file.suffix.lower() in {".xlsx", ".xls"}:
                    df = pd.read_excel(batch_file)
                else:
                    continue

                if df is not None and not df.empty:
                    dataframes.append(df)
            except Exception as e:
                # Skipping silently dropped an entire batch from the merged
                # result with no log line and no change in the return value.
                raise RuntimeError(
                    f"Corrupt or unreadable batch file: {batch_file} ({e})"
                ) from e

        if not dataframes:
            return None

        return pd.concat(dataframes, ignore_index=True)

    @staticmethod
    def merge(dataframes: List[pd.DataFrame], on: str, how: str = 'outer') -> pd.DataFrame:
        """
        Merge a list of DataFrames.

        Args:
            dataframes (List[pd.DataFrame]): A list of DataFrames to merge.
            on (str): The column to merge on.
            how (str, optional): The type of merge to perform. Defaults to 'outer'.

        Returns:
            pd.DataFrame: The merged DataFrame.
        """
        if not dataframes:
            return pd.DataFrame()

        merged_df = dataframes[0]
        for i in range(1, len(dataframes)):
            merged_df = pd.merge(merged_df, dataframes[i], on=on, how=how)

        return merged_df
