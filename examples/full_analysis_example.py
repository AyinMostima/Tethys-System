import warnings
# Suppress audio processing related warnings
warnings.filterwarnings("ignore", category=UserWarning)
warnings.filterwarnings("ignore", category=RuntimeWarning, module="madmom")
warnings.filterwarnings("ignore", message="Chunk (non-data) not understood, skipping it.")

import os
from pathlib import Path

# Set the config path first
script_dir = Path(__file__).parent
config_path = script_dir / "config.json"

# Set the config path
from tethys_system.utils.config import set_config_path
set_config_path(str(config_path))

# Now it's safe to import other modules
from tethys_system.pipeline.orchestrator import Orchestrator
from tethys_system.utils.logger import setup_logger

def run_test():
    # Set up logger
    logger = setup_logger()
    
    """
    An example script demonstrating an end-to-end Tethys workflow
    and testing the checkpointing and batch processing functionalities in serial mode.
    """
    # Ensure all paths are relative to the examples directory
    script_dir = Path(__file__).parent
    
    input_dir = script_dir / "data"
    output_dir = script_dir / "output"
    checkpoint_path = output_dir / "tethys_checkpoint.json"
    failed_files_path = output_dir / "tethys_failed_files.json"
    
    # Ensure the output directory exists
    output_dir.mkdir(exist_ok=True)
    
    # Ensure the checkpoint file doesn't exist from a previous run for a clean test
    # Comment out this line to test the actual checkpoint resume functionality
    # if checkpoint_path.exists():
    #     checkpoint_path.unlink()

    # 1. Initialize and run the orchestrator for the first time
    logger.info("="*50)
    logger.info("Running Tethys pipeline for the first time (SERIAL MODE)...")
    logger.info("="*50)

    orchestrator1 = Orchestrator(
        input_dir=str(input_dir),
        output_dir=str(output_dir),
        checkpoint_path=str(checkpoint_path),
        failed_files_checkpoint=str(failed_files_path),
        project_name="tethys_demo"
    )
    orchestrator1.run()

    # 2. Initialize and run the orchestrator for the second time to test checkpointing
    logger.info("="*50)
    logger.info("Running Tethys pipeline for the second time to test checkpointing...")
    logger.info("="*50)

    orchestrator2 = Orchestrator(
        input_dir=str(input_dir),
        output_dir=str(output_dir),
        checkpoint_path=str(checkpoint_path),
        failed_files_checkpoint=str(failed_files_path),
        project_name="tethys_demo"
    )
    orchestrator2.run()
    
    logger.info("\n" + "="*50)
    logger.info("Second run complete.");
    logger.info(f"Check the '{output_dir}' directory for intermediate and final results.")
    logger.info("="*50)


if __name__ == "__main__":
    run_test() 