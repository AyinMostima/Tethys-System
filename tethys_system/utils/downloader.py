import pandas as pd
from maad import util
import joblib
import os

def download_xc_data(species_list: list, root_dir: str, dataset_name: str):
    """
    Downloads audio data for a given list of species from Xeno-Canto.

    Args:
        species_list (list): A list of scientific names of the species to download.
        root_dir (str): The root directory to save the data.
        dataset_name (str): The name of the dataset directory.
    """
    gen = [name.split(' ')[0] for name in species_list]
    sp = [name.split(' ')[1] for name in species_list]

    df_query = pd.DataFrame({'param1': gen, 'param2': sp})

    df_dataset = util.xc_multi_query(df_query, format_time=False, format_date=False, verbose=True)

    # Save metadata
    metadata_path = os.path.join(root_dir, dataset_name)
    os.makedirs(metadata_path, exist_ok=True)
    joblib.dump(df_dataset, os.path.join(metadata_path, 'df_dataset.joblib'))
    df_dataset.to_excel(os.path.join(metadata_path, 'df_dataset.xlsx'))
    df_dataset.to_pickle(os.path.join(metadata_path, 'df_dataset.pkl'))

    util.xc_download(df_dataset, rootdir=root_dir, dataset_name=dataset_name, overwrite=True, save_csv=True, verbose=True)
    
    print(f"Data for {len(species_list)} species downloaded to {os.path.join(root_dir, dataset_name)}") 