from abc import ABC, abstractmethod
import pandas as pd

class BaseAnalyzer(ABC):
    """
    Abstract base class for all analysis modules.
    Ensures a consistent API and structure across Tethys.
    """
    def __init__(self, audio_path: str, config: dict, preloaded_audio=None, **kwargs):
        self.audio_path = audio_path
        self.config = config
        # Optional pre-loaded audio tuple (waveform, sample_rate).
        # When provided by the orchestrator, analyzers can skip redundant I/O.
        self._preloaded_audio = preloaded_audio

    def get_audio(self, **load_kwargs):
        """Return cached (waveform, sr) if available, otherwise load from disk.

        Subclasses that call load_audio() should prefer this helper to avoid
        redundant disk reads when the orchestrator pre-loads audio once per file.

        Args:
            **load_kwargs: Forwarded to ``load_audio()`` when loading from disk.

        Returns:
            tuple: (waveform: np.ndarray, sample_rate: int)
        """
        if self._preloaded_audio is not None:
            return self._preloaded_audio
        from tethys_system.utils.audio import load_audio
        return load_audio(self.audio_path, self.config, **load_kwargs)

    @abstractmethod
    def run(self) -> pd.DataFrame:
        """
        Run the analysis.
        This method must be implemented by all subclasses.
        """
        pass
