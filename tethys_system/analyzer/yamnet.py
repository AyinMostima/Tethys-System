import pandas as pd
import torch
import numpy as np
import random
import pkg_resources
import soundfile as sf
import resampy
import torchaudio
from tethys_system.analyzer.base import BaseAnalyzer
from torch_vggish_yamnet import yamnet

def _load_class_names():
    """Loads the YAMNet class names from the CSV file."""
    class_map_path = pkg_resources.resource_filename(__name__, 'yamnet_class_map.csv')
    class_names = []
    with open(class_map_path, 'r', encoding='utf-8') as f:
        next(f) # Skip header
        for row in f:
            class_names.append(row.strip().split(',')[2])
    return class_names


class YamnetAnalyzer(BaseAnalyzer):
    def __init__(self, audio_path: str, config: dict, model=None, **kwargs):
        super().__init__(audio_path, config, **kwargs)
        self.device = torch.device('cuda' if torch.cuda.is_available() and config.global_.device == 'cuda' else 'cpu')
        
        if model:
            self.model = model
        else:
            self.model = yamnet.yamnet(pretrained=True).to(self.device)
        
        self.model.eval()
        self.class_names = _load_class_names()

    def _create_mel_spectrogram(self, waveform, sample_rate=16000):
        """Create mel-spectrogram using torchaudio, matching YAMNet's expected format."""
        # YAMNet parameters (from the original paper and implementation)
        n_fft = 512
        win_length = 400  # 25ms at 16kHz
        hop_length = 160  # 10ms at 16kHz
        n_mels = 64
        fmin = 125.0
        fmax = 7500.0
        
        # Create mel spectrogram transform
        mel_spectrogram = torchaudio.transforms.MelSpectrogram(
            sample_rate=sample_rate,
            n_fft=n_fft,
            win_length=win_length,
            hop_length=hop_length,
            n_mels=n_mels,
            f_min=fmin,
            f_max=fmax,
            power=2.0  # Power spectrogram
        )
        
        # Convert waveform to tensor if needed
        if isinstance(waveform, np.ndarray):
            waveform = torch.from_numpy(waveform).float()
        
        # Ensure waveform is 2D [1, samples]
        if waveform.dim() == 1:
            waveform = waveform.unsqueeze(0)
        
        # Compute mel spectrogram
        mel_spec = mel_spectrogram(waveform)

        # YAMNet's frontend takes the magnitude mel spectrogram, but
        # torchaudio's MelSpectrogram defaults to power=2.0. Take the square
        # root to get back to magnitude before the log, matching the reference
        # implementation in torch_vggish_yamnet.input_proc (`specgram ** 0.5`).
        # Feeding log(mel(|STFT|^2)) instead put the network off-distribution
        # and shifted its class predictions.
        mel_spec = torch.sqrt(mel_spec)

        # Convert to log scale (matching YAMNet preprocessing)
        log_offset = 0.001
        log_mel_spec = torch.log(mel_spec + log_offset)
        
        # Transpose to [time, freq] and remove batch dimension
        log_mel_spec = log_mel_spec.squeeze(0).transpose(0, 1)
        
        return log_mel_spec

    def run(self) -> pd.DataFrame:
        """
        Run the YAMNet analysis using manual mel-spectrogram creation.
        Enhanced with configurable outputs while preserving original logic.
        """
        print("Running YAMNet Analyzer...")
        
        # Get yamnet analyzer configuration (optional)
        yamnet_config = getattr(self.config.analyzer, 'yamnet', None)
        
        # Configuration parameters (with defaults from original implementation)
        params = getattr(yamnet_config, 'parameters', None) if yamnet_config else None
        max_segments = getattr(params, 'max_segments', 10) if params else 10
        expected_frames = getattr(params, 'expected_frames', 96) if params else 96
        
        try:
            # Read audio file (original logic)
            wav_data, sr = sf.read(self.audio_path, dtype='float32')
        except Exception as e:
            print(f"Error loading audio file {self.audio_path}: {e}")
            return self._create_empty_result()

        # Convert to mono (original logic)
        if len(wav_data.shape) > 1:
            waveform = np.mean(wav_data, axis=1)
        else:
            waveform = wav_data
        
        # Resample to 16kHz (original logic)
        if sr != 16000:
            waveform = resampy.resample(waveform, sr, 16000)

        # Create mel spectrogram (original logic)
        try:
            mel_features = self._create_mel_spectrogram(waveform, 16000)
        except Exception as e:
            print(f"Error creating mel spectrogram: {e}")
            return self._create_empty_result()
        
        # YAMNet expects each segment to have 96 frames (original logic)
        num_frames = mel_features.size(0)
        
        if num_frames < expected_frames:
            # If feature frames are less than expected, return empty result
            print(f"Audio too short: {num_frames} frames < {expected_frames} required")
            return self._create_empty_result()
        
        # Segment the features (original logic)
        num_segments = num_frames // expected_frames
        segments = []
        for i in range(num_segments):
            segment = mel_features[i*expected_frames:(i+1)*expected_frames, :]
            segments.append(segment)
        
        # Deterministic segment sampling using file-specific seed
        # This ensures reproducibility across runs with the same global seed
        num_samples = min(max_segments, len(segments))
        if num_samples > 0:
            from tethys_system.utils.repro import get_file_seed
            global_seed = getattr(self.config.global_, 'seed', 42) if hasattr(self.config, 'global_') else 42
            file_seed = get_file_seed(global_seed, self.audio_path)
            rng = random.Random(file_seed)
            sampled_segments = rng.sample(segments, num_samples)
        else:
            return self._create_empty_result()
        
        # Run model inference (original logic)
        all_predictions = []
        with torch.no_grad():
            for segment in sampled_segments:
                # YAMNet expects shape [batch_size, channels, height, width]
                # Our segment is [frames=96, features=64], need to convert to [1, 1, 96, 64]
                segment = segment.unsqueeze(0).unsqueeze(0).to(self.device)
                
                try:
                    # YAMNet returns (embeddings, predictions)
                    _, predictions = self.model(segment)
                    # predictions shape: [1, num_classes]
                    all_predictions.append(predictions.squeeze(0))
                except Exception as e:
                    print(f"Error during model inference: {e}")
                    print(f"Segment shape: {segment.shape}")
                    continue
        
        if not all_predictions:
            print("No valid predictions obtained")
            return self._create_empty_result()

        # Aggregate prediction results (original logic)
        stacked_predictions = torch.stack(all_predictions)
        # Take the max confidence for each class
        final_scores, _ = torch.max(stacked_predictions, dim=0)
        
        # Convert logits to probabilities (apply sigmoid)
        final_probabilities = torch.sigmoid(final_scores)
        
        # Get top 10 classes (original logic)
        top10_scores, top10_indices = torch.topk(final_probabilities, min(10, len(final_probabilities)))
        
        # Build result DataFrame - matching the format of the yamclass function in process_calculate.py (original logic)
        results = {}
        for i in range(min(10, len(top10_indices))):
            # Clean up quotes from class name
            class_name = self.class_names[top10_indices[i].item()]
            if isinstance(class_name, str):
                class_name = class_name.strip('"').strip()
            
            results[f"class_{i+1}"] = [class_name]
            results[f"confidence_voice_{i+1}"] = [top10_scores[i].item()]
        
        # If there are fewer than 10 results, fill the rest (original logic)
        for i in range(len(top10_indices), 10):
            results[f"class_{i+1}"] = [None]
            results[f"confidence_voice_{i+1}"] = [None]
        
        return pd.DataFrame(results)

    def _create_empty_result(self):
        """Create empty result DataFrame following original format."""
        results = {}
        for i in range(1, 11):
            results[f"class_{i}"] = [None]
            results[f"confidence_voice_{i}"] = [None]
        return pd.DataFrame(results)
