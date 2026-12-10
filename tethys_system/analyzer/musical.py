import pandas as pd
import warnings
from tethys_system.analyzer.base import BaseAnalyzer
from madmom.features.key import CNNKeyRecognitionProcessor
from madmom.features.tempo import TempoEstimationProcessor
from madmom.features.beats import RNNBeatProcessor
from madmom.features.onsets import RNNOnsetProcessor, OnsetPeakPickingProcessor
from madmom.io.audio import LoadAudioFileError

# Suppress madmom's WavFileWarning
warnings.filterwarnings("ignore", category=UserWarning, module="madmom")

class MusicalAnalyzer(BaseAnalyzer):
    def run(self) -> pd.DataFrame:
        """
        Run the Musical Feature Analysis to extract key, tempo, and onsets.
        """
        print("Running Musical Analyzer...")

        # Get musical analyzer configuration
        musical_config = getattr(self.config.analyzer, 'musical', None)
        
        # Output control
        include_key = getattr(musical_config, 'include_key', True) if musical_config else True
        include_tempo = getattr(musical_config, 'include_tempo', True) if musical_config else True
        include_onsets = getattr(musical_config, 'include_onsets', True) if musical_config else True
        
        # Processing parameters
        params = getattr(musical_config, 'parameters', None) if musical_config else None
        fps_tempo = getattr(params, 'fps_tempo', 100) if params else 100
        fps_onset = getattr(params, 'fps_onset', 100) if params else 100
        peak_threshold = getattr(params, 'onset_peak_threshold', 0.5) if params else 0.5
        pre_avg = getattr(params, 'onset_pre_avg', 0.1) if params else 0.1
        post_avg = getattr(params, 'onset_post_avg', 0.1) if params else 0.1
        
        try:
            results = {}
            
            # Key recognition
            if include_key:
                key_proc = CNNKeyRecognitionProcessor()
                key = key_proc(self.audio_path)
                results['Key'] = [key.tolist() if hasattr(key, 'tolist') else key]
            
            # Tempo and beat analysis
            if include_tempo:
                tempo_proc = TempoEstimationProcessor(fps=fps_tempo)
                beat_proc = RNNBeatProcessor()
                beat_act = beat_proc(self.audio_path)
                tempo = tempo_proc(beat_act)
                results['Tempo_Estimates'] = [tempo.tolist() if hasattr(tempo, 'tolist') else tempo]
            
            # Onset detection
            if include_onsets:
                onset_proc = RNNOnsetProcessor()
                onset_peak_proc = OnsetPeakPickingProcessor(
                    fps=fps_onset,
                    threshold=peak_threshold,
                    pre_avg=pre_avg,
                    post_avg=post_avg
                )
                onset_act = onset_proc(self.audio_path)
                onsets = onset_peak_proc(onset_act)
                results['Onsets'] = [onsets.tolist() if hasattr(onsets, 'tolist') else onsets]
            
            return pd.DataFrame(results)
            
        except LoadAudioFileError as e:
            print(f"Failed to load audio file for musical analysis: {e}")
            print("This may be due to missing ffmpeg. Returning empty results.")
            # Return empty results based on what was requested
            empty_results = {}
            if include_key:
                empty_results['Key'] = [None]
            if include_tempo:
                empty_results['Tempo_Estimates'] = [None]
            if include_onsets:
                empty_results['Onsets'] = [None]
            return pd.DataFrame(empty_results)
            
        except Exception as e:
            # Returning an all-None frame here made the failure indistinguishable
            # from a successful analysis that found nothing: the orchestrator saw
            # a non-empty result, recorded the file as processed, and never
            # retried it. Propagate so the file lands in the failed checkpoint.
            raise RuntimeError(
                f"Musical analysis failed for {self.audio_path}: {e}"
            ) from e
