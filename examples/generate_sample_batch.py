from tethys_system.pipeline.orchestrator import Orchestrator
from tethys_system.utils.config import set_config_path
import os
from pathlib import Path
import shutil

def generate_sample_batch():
    """
    Runs the orchestrator on a small subset of data to generate a clean
    batch file for testing purposes.
    """
    print("--- Generating a clean sample batch file ---")
    
    # Define paths
    project_root = Path(__file__).resolve().parent.parent
    config_path = project_root / 'examples' / 'config.json'
    input_dir_base = project_root / 'examples' / 'data'
    output_dir = project_root / 'examples' / 'output'
    
    # Create a temporary input directory with just two files
    temp_input_dir = project_root / 'examples' / 'temp_input'
    if temp_input_dir.exists():
        shutil.rmtree(temp_input_dir)
    temp_input_dir.mkdir()

    # Copy two files to the temporary directory
    all_files = sorted(list(input_dir_base.glob('*.wav')))
    if len(all_files) < 2:
        print("Error: Not enough sample files in examples/data to run the test.")
        return
        
    for f in all_files[:2]:
        shutil.copy(f, temp_input_dir / f.name)
        
    print(f"Copied {len(list(temp_input_dir.glob('*.wav')))} files to temporary input directory.")

    # Clean up old output and checkpoints to ensure a fresh run
    if output_dir.exists():
        shutil.rmtree(output_dir)
    
    checkpoint_path = project_root / "tethys_checkpoint.json"
    batch_state_path = project_root / "tethys_batch_state.json"
    if checkpoint_path.exists():
        checkpoint_path.unlink()
    if batch_state_path.exists():
        batch_state_path.unlink()

    # Set the configuration path for the Tethys system
    set_config_path(config_path)

    # Initialize and run the orchestrator
    orchestrator = Orchestrator(
        input_dir=str(temp_input_dir),
        output_dir=str(output_dir)
    )
    orchestrator.run()
    
    # Clean up the temporary directory
    shutil.rmtree(temp_input_dir)
    
    print("\n--- Sample batch generation complete ---")
    print(f"Please check '{output_dir / 'intermediate'}' for 'batch_0_results.pkl'")

if __name__ == "__main__":
    generate_sample_batch() 