#!/usr/bin/env python3
"""
Checkpoint Functionality Demonstration Script
=============================================

This script demonstrates the enhanced checkpoint functionality of the Tethys system,
showcasing how to implement true checkpoint resumption processing.
"""

from pathlib import Path
import tempfile
import shutil
from tethys_system.utils.checkpoint import CheckpointManager


def create_demo_audio_files(input_dir: Path, count: int = 20):
    """Create some simulated audio files for demonstration"""
    input_dir.mkdir(parents=True, exist_ok=True)
    
    for i in range(count):
        audio_file = input_dir / f"demo_audio_{i:03d}.wav"
        # Create empty files to simulate audio files
        audio_file.touch()
        
    print(f"Created {count} simulated audio files")


def simulate_processing_interruption():
    """Simulate processing interruption scenario"""
    print("\n=== Simulating Audio Processing Pipeline Interruption Scenario ===")
    
    # Create temporary directory
    with tempfile.TemporaryDirectory() as temp_dir:
        temp_path = Path(temp_dir)
        input_dir = temp_path / "input"
        output_dir = temp_path / "output"
        intermediate_dir = output_dir / "intermediate"
        
        # Create directories and simulated files
        intermediate_dir.mkdir(parents=True, exist_ok=True)
        create_demo_audio_files(input_dir, 15)
        
        # Initialize checkpoint manager
        checkpoint_path = output_dir / "checkpoint.json"
        manager = CheckpointManager(str(checkpoint_path))
        
        print(f"\nWorking directory: {temp_path}")
        
        # First run: process some files then "interrupt"
        print("\nFirst run - processing partial files...")
        audio_files = sorted(list(input_dir.glob('*.wav')))
        batch_size = 5
        
        # Simulate processing first few batches
        for batch_num in range(2):  # Only process first 2 batches
            start_idx = batch_num * batch_size
            end_idx = min(start_idx + batch_size, len(audio_files))
            batch_files = audio_files[start_idx:end_idx]
            
            print(f"  Processing batch {batch_num}: {len(batch_files)} files")
            
            # Start batch
            next_batch_num = manager.get_next_batch_num(intermediate_dir)
            manager.start_batch(next_batch_num, batch_files)
            
            # Simulate batch file creation
            batch_file = intermediate_dir / f"batch_{next_batch_num}_results.xlsx"
            batch_file.touch()
            
            # Complete batch and mark files as processed
            manager.complete_batch(next_batch_num)
            for file_path in batch_files:
                manager.add(str(file_path))
            
            print(f"    Batch {next_batch_num} completed")
        
        # Start third batch but "interrupt" in the middle
        print("  Starting batch 2...")
        incomplete_batch_files = audio_files[10:15]
        incomplete_batch_num = manager.get_next_batch_num(intermediate_dir)
        manager.start_batch(incomplete_batch_num, incomplete_batch_files)
        
        # Create incomplete batch file (but don't mark as completed)
        incomplete_batch_file = intermediate_dir / f"batch_{incomplete_batch_num}_results.xlsx"
        incomplete_batch_file.touch()
        print("  Processing interrupted! (simulating power outage, program crash, etc.)")
        
        # Show state after first run
        resume_info = manager.get_resume_info()
        print(f"\nState after first run:")
        print(f"   - Processed files: {resume_info['processed_files_count']}")
        print(f"   - Completed batches: {resume_info['completed_batches_count']}")
        print(f"   - Last batch number: {resume_info['last_batch_num']}")
        
        existing_batch_files = list(intermediate_dir.glob("batch_*.xlsx"))
        print(f"   - Batch files on disk: {len(existing_batch_files)}")
        
        # Second run: resume processing
        print("\nSecond run - checkpoint resumption...")
        
        # Create new manager instance (simulating program restart)
        manager2 = CheckpointManager(str(checkpoint_path))
        
        # Clean up incomplete batches
        cleaned_files = manager2.cleanup_incomplete_batches(intermediate_dir)
        if cleaned_files:
            print(f"  Cleaned incomplete batches: {len(cleaned_files)} files")
        
        # Show state after resumption
        resume_info2 = manager2.get_resume_info()
        print(f"\nState after resumption:")
        print(f"   - Processed files: {resume_info2['processed_files_count']}")
        print(f"   - Completed batches: {resume_info2['completed_batches_count']}")
        
        # Continue processing remaining files
        unprocessed_files = [
            f for f in audio_files 
            if not manager2.is_processed(str(f))
        ]
        print(f"   - Files to process: {len(unprocessed_files)}")
        
        # Simulate continuing to process remaining files
        print("\nContinuing to process remaining files...")
        remaining_batches = (len(unprocessed_files) + batch_size - 1) // batch_size
        
        for i in range(remaining_batches):
            start_idx = i * batch_size
            end_idx = min(start_idx + batch_size, len(unprocessed_files))
            batch_files = unprocessed_files[start_idx:end_idx]
            
            next_batch_num = manager2.get_next_batch_num(intermediate_dir)
            print(f"  Processing batch {next_batch_num}: {len(batch_files)} files")
            
            manager2.start_batch(next_batch_num, batch_files)
            
            # Simulate batch file creation
            batch_file = intermediate_dir / f"batch_{next_batch_num}_results.xlsx"
            batch_file.touch()
            
            # Complete batch
            manager2.complete_batch(next_batch_num)
            for file_path in batch_files:
                manager2.add(str(file_path))
            
            print(f"    Batch {next_batch_num} completed")
        
        # Final state
        final_resume_info = manager2.get_resume_info()
        print(f"\nProcessing completed! Final state:")
        print(f"   - Total processed files: {final_resume_info['processed_files_count']}")
        print(f"   - Total completed batches: {final_resume_info['completed_batches_count']}")
        print(f"   - Successfully resumed and completed all file processing")
        
        final_batch_files = list(intermediate_dir.glob("batch_*.xlsx"))
        print(f"   - Final batch file count: {len(final_batch_files)}")


def demonstrate_batch_collision_prevention():
    """Demonstrate batch numbering collision prevention functionality"""
    print("\n=== Demonstrating Batch Numbering Collision Prevention ===")
    
    with tempfile.TemporaryDirectory() as temp_dir:
        temp_path = Path(temp_dir)
        output_dir = temp_path / "output"
        intermediate_dir = output_dir / "intermediate"
        intermediate_dir.mkdir(parents=True, exist_ok=True)
        
        # Create some "existing" batch files (simulating previous processing)
        existing_batches = [0, 2, 5, 10]
        for batch_num in existing_batches:
            batch_file = intermediate_dir / f"batch_{batch_num}_results.xlsx"
            batch_file.touch()
        
        print(f"Existing batch files: {existing_batches}")
        
        # Initialize checkpoint manager
        checkpoint_path = output_dir / "checkpoint.json"
        manager = CheckpointManager(str(checkpoint_path))
        
        # Set internal state record's last batch number
        manager._batch_state["last_batch_num"] = 7
        
        # Get next batch number
        next_batch = manager.get_next_batch_num(intermediate_dir)
        
        print(f"Last batch in state record: 7")
        print(f"System automatically selected next batch number: {next_batch}")
        print(f"Successfully avoided conflicts with existing files")
        
        # Verify numbering logic
        expected = max(max(existing_batches), 7) + 1
        assert next_batch == expected, f"Expected {expected}, got {next_batch}"
        print(f"Numbering logic verification passed: max({max(existing_batches)}, 7) + 1 = {next_batch}")


if __name__ == "__main__":
    print("Tethys Checkpoint Functionality Demonstration")
    print("=" * 50)
    
    # Demonstrate interruption resumption
    simulate_processing_interruption()
    
    # Demonstrate batch numbering collision prevention
    demonstrate_batch_collision_prevention()
    
    print("\nDemonstration completed!")
    print("\nKey improvements:")
    print("   1. True checkpoint resumption - continue from interruption point, not restart")
    print("   2. Batch state tracking - record completion state of each batch")
    print("   3. Intelligent batch numbering - avoid filename conflicts")
    print("   4. Incomplete batch cleanup - automatically clean interrupted batches")
    print("   5. Detailed resumption info - clear understanding of processing progress") 