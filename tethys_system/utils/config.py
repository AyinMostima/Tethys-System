import json
import copy
from pathlib import Path
from types import SimpleNamespace

# --- New: Project Root Discovery ---
try:
    # This will work when the package is installed
    import tethys_system
    PROJECT_ROOT = Path(tethys_system.__file__).parent.parent
except (ImportError, AttributeError):
    # This is a fallback for when running scripts directly
    PROJECT_ROOT = Path(__file__).parent.parent.parent

class ConfigNode:
    """A parsed configuration section.

    Defined at module level, not inside _parse_config(), because a locally
    defined class cannot be pickled: every node would fail with
    "Can't pickle local object", which blocks joblib's process backends and any
    other cross-process use of a config.
    """

    def __init__(self, **kwargs):
        self.__dict__.update(kwargs)

    def get(self, key, default=None):
        return getattr(self, key, default)

    def __repr__(self):
        return f"Config({self.__dict__})"

    def __contains__(self, key):
        return hasattr(self, key)

    def items(self):
        return self.__dict__.items()

    def keys(self):
        return self.__dict__.keys()

    def values(self):
        return self.__dict__.values()


class ConfigManager:
    _instance = None
    _initialized = False

    def __new__(cls, *args, **kwargs):
        if not cls._instance:
            cls._instance = super(ConfigManager, cls).__new__(cls)
        return cls._instance

    def __init__(self, config_path=None):
        # An explicit config_path always wins. The singleton used to return
        # early whenever it was already initialized, which silently discarded
        # the caller's config and handed back the previously loaded one --
        # callers believed they were analysing config B while every value came
        # from config A.
        if config_path is not None:
            self.config_path = Path(config_path)
            self.load_config()
            self._initialized = True
        elif not self._initialized:
            # Defer initialization until config_path is explicitly set
            self.config_path = None
            self._config = None

    def set_config_path(self, config_path):
        """Set the configuration file path and load the configuration."""
        self.config_path = Path(config_path)
        self.load_config()
        self._initialized = True

    def load_config(self):
        if not self.config_path or not self.config_path.exists():
            raise FileNotFoundError(f"Configuration file not found at {self.config_path}")
        
        with open(self.config_path, 'r') as f:
            config_data = json.load(f)
        
        # Validate and migrate config
        from tethys_system.utils.config_validate import migrate_and_validate_config
        config_data = migrate_and_validate_config(config_data)
        
        self._config = self._parse_config(config_data)

    def _parse_config(self, data):
        """Parse the config dict into a nested object"""
        # First, handle renaming of the 'global' keyword
        if 'global' in data:
            data['global_'] = data.pop('global')
        
        for key, value in data.items():
            if isinstance(value, dict):
                data[key] = self._parse_config(value)

        return ConfigNode(**data)

    def get_config(self):
        if not self._initialized or self._config is None:
            raise RuntimeError("Config not initialized. Call set_config_path() first.")
        return self._config
    
    def save_config(self, output_path=None):
        """
        Save current configuration to file.
        
        Args:
            output_path: Path to save config. If None, uses current config_path.
        """
        if not self._initialized or self._config is None:
            raise RuntimeError("Config not initialized. Cannot save.")
        
        if output_path is None:
            if self.config_path is None:
                raise ValueError("No config path specified for saving.")
            output_path = self.config_path
        else:
            output_path = Path(output_path)
        
        # Convert config object back to dict
        config_dict = self._config_to_dict(self._config)
        
        # Rename global_ back to global for JSON
        if 'global_' in config_dict:
            config_dict['global'] = config_dict.pop('global_')
        
        # Create directory if it doesn't exist
        output_path.parent.mkdir(parents=True, exist_ok=True)
        
        # Save to file with pretty formatting
        with open(output_path, 'w', encoding='utf-8') as f:
            json.dump(config_dict, f, indent=2, ensure_ascii=False)
        
        print(f"Configuration saved to: {output_path}")

    def _config_to_dict(self, config_obj):
        """Convert config object back to dictionary."""
        if hasattr(config_obj, '__dict__'):
            result = {}
            for key, value in config_obj.__dict__.items():
                if hasattr(value, '__dict__'):
                    result[key] = self._config_to_dict(value)
                else:
                    result[key] = value
            return result
        else:
            return config_obj

    def __reduce__(self):
        """Unpickle into an independent shell, never the live singleton.

        The default pickle path reconstructs through ConfigManager.__new__,
        which hands back the singleton and then overwrites its __dict__ -- so
        merely unpickling a config would replace the running process's global
        configuration. Rebuilding into a detached instance also makes configs
        safe to ship to joblib/multiprocessing workers, where the singleton is
        uninitialized.
        """
        return (_rebuild_config_manager, (dict(self.__dict__),))

    def __copy__(self):
        """Return an independent shell instead of the singleton.

        ConfigManager.__new__ always hands back the one instance, and
        copy.copy() routes through __new__. Without this hook, copying a
        config to modify it returns the global config itself, so the caller
        silently mutates every later read. VariantConfigBuilder._deep_copy_config
        does exactly that: it copies the config, then setattr()s the parameter
        overrides onto the copy. Before this hook the first sensitivity variant
        permanently rewrote the global config, and every subsequent variant --
        including the baseline -- inherited the previous variant's overrides.

        The shell shares nothing that callers mutate: _deep_copy_config
        recursively replaces _config with a private copy right after.
        """
        clone = object.__new__(ConfigManager)
        clone.__dict__.update(self.__dict__)
        return clone

    def __deepcopy__(self, memo):
        clone = object.__new__(ConfigManager)
        memo[id(self)] = clone
        for key, value in self.__dict__.items():
            clone.__dict__[key] = copy.deepcopy(value, memo)
        return clone

    def __getattr__(self, name):
        # Dunder probes must raise AttributeError. copy and pickle look for
        # __copy__ / __deepcopy__ / __reduce_ex__ / __setstate__ and treat any
        # other exception as a hard failure, so answering RuntimeError here
        # breaks both protocols (and with them every worker process).
        if name.startswith("__") and name.endswith("__"):
            raise AttributeError(name)

        # Read through __dict__ so a detached instance without a _config entry
        # cannot recurse back into __getattr__.
        config = self.__dict__.get("_config")
        if not self.__dict__.get("_initialized", False) or config is None:
            raise RuntimeError("Config not initialized. Call set_config_path() first.")

        try:
            return getattr(config, name)
        except AttributeError:
            raise AttributeError(f"'ConfigManager' object has no attribute '{name}'")

# Global instance, but not initialized immediately
def _rebuild_config_manager(state):
    """Reconstruct a pickled ConfigManager without touching the singleton."""
    clone = object.__new__(ConfigManager)
    clone.__dict__.update(state)
    return clone


_config_manager = ConfigManager()

def get_config():
    """Get the config instance."""
    return _config_manager

def set_config_path(config_path):
    """Set the configuration file path."""
    _config_manager.set_config_path(config_path)

class ConfigBuilder:
    """
    Dynamic configuration builder for creating and modifying configurations in Python code.
    
    Example usage:
        # Create a new config from scratch
        config = ConfigBuilder()
        config.set_global_param('device', 'cpu')
        config.set_acoustic_param('include_per_bin_indices', True)
        config.set_chord_hmm_param('transition_probability', 0.7)
        config.save('my_config.json')
        
        # Modify existing config
        config = ConfigBuilder.from_file('examples/config.json')
        config.set_tempo_param('n_fft', 2048)
        config.save('modified_config.json')
    """
    
    def __init__(self, base_config=None):
        """
        Initialize ConfigBuilder.
        
        Args:
            base_config: Dictionary of base configuration or None for default
        """
        if base_config is None:
            self._config = self._create_default_config()
        else:
            self._config = copy.deepcopy(base_config)
    
    @classmethod
    def from_file(cls, config_path):
        """
        Create ConfigBuilder from existing config file.
        
        Args:
            config_path: Path to existing configuration file
            
        Returns:
            ConfigBuilder instance loaded with the file's configuration
        """
        config_path = Path(config_path)
        if not config_path.exists():
            raise FileNotFoundError(f"Configuration file not found: {config_path}")
        
        with open(config_path, 'r', encoding='utf-8') as f:
            config_data = json.load(f)
        
        return cls(base_config=config_data)
    
    def _create_default_config(self):
        """Create a default configuration structure.

        Kept in sync with tethys_desktop/app/src/stores/config.ts defaultConfig.
        Any changes here MUST be mirrored there and vice-versa.
        """
        return {
            "input": {
                "audio_dir": "data",
                "file_extension": ".wav"
            },
            "global": {
                "device": "cpu",
                "seed": 42,
                "gain": 1.0,
                "vadc": 5.0,
                "sensitivity": -35.0,
                "lat": 31.0,
                "lon": 121.0,
                "denoising": {
                    "enabled": False
                },
                "checkpoint_path": "tethys_checkpoint.json",
                "failed_files_checkpoint": "tethys_failed_files.json",
                "batch_size": 2,
                "batch_output_format": "pkl",
                "processing": {
                    "num_workers": 1
                },
                "checkpoint_guard": {
                    "enabled": True
                }
            },
            "analyzer": {
                "acoustic": {
                    "enabled": True,
                    "include_per_bin_indices": True,
                    "temporal": {
                        "db_threshold": 3,
                        "reject_duration": 0.01
                    },
                    "spectrogram": {
                        "window": "hann",
                        "nperseg": 1024,
                        "noverlap_ratio": 0.5
                    },
                    "frequency_limits": {
                        "low": [0, 1500],
                        "mid": [1500, 8000],
                        "high": [8000, 20000]
                    },
                    "mask": {
                        "param1": 6,
                        "param2": 0.5
                    },
                    "r_compatible": "soundecology",
                    "verbose": False
                },
                "yamnet": {
                    "enabled": True,
                    "include_top_classes": True,
                    "include_all_scores": False,
                    "include_embeddings": False,
                    "parameters": {
                        "top_k": 5,
                        "confidence_threshold": 0.1,
                        "max_segments": 30
                    }
                },
                "chord": {
                    "enabled": True,
                    "use_raw_for_hmm": True,
                    "outputs": {
                        "include_matrices": False,
                        "include_details": True,
                        "include_summary": True
                    },
                    "smoothing": {
                        "enabled": True,
                        "method": "median",
                        "window": 5,
                        "post_argmax_window": 21,
                        "enable_gap_bridging": True
                    },
                    "pitch_tracking": {
                        "enabled": True,
                        "threshold_method": "otsu",
                        "threshold_value": 1.0
                    },
                    "filtering": {
                        "enabled": False,
                        "highpass_cutoff": 100,
                        "lowpass_cutoff": 10000,
                        "filter_order": 4
                    },
                    "stft": {
                        "n_fft": 4096,
                        "hop_length": 512,
                        "win_length": 2048,
                        "window": "hann",
                        "center": True
                    },
                    "template": {
                        "harmonic_decay": 0.6,
                        "include_nonchord": False
                    },
                    "hmm": {
                        "enabled": True,
                        "target_chord_duration_sec": 2.0,
                        "self_transition_prob": None,
                        "observation_method": "softmax",
                        "observation_temperature": 2.0,
                        "initial_distribution": "uniform",
                        "enable_diagnostics": False
                    },
                    "tuning": {
                        "reference_frequency": 440.0
                    },
                    "pcset": {
                         "f_min": 55.0,
                         "f_max": 1760.0,
                         "rounding": "nearest"
                    },
                    "chroma_backend": "librosa_chroma_stft",
                    "compute_fourier_balance": True
                },
                "birdnet": {
                    "enabled": True,
                    "parameters": {
                        "min_confidence": 0.1,
                        "max_detections": 5,
                        "overlap": 0
                    },
                    "include_time_info": False,
                    "include_all_detections": False,
                    "aggregate_method": "confidence"
                },
                "musical": {
                    "enabled": True,
                    "include_key": True,
                    "include_tempo": True,
                    "include_onsets": True,
                    "parameters": {
                        "fps_tempo": 100,
                        "fps_onset": 100,
                        "onset_peak_threshold": 0.5,
                        "onset_pre_avg": 0.1,
                        "onset_post_avg": 0.1
                    }
                },
                "dissonance": {
                    "enabled": True,
                    "fft": {
                        "hop_length": 2048,
                        "n_fft": 4096
                    },
                    "dissonance_function": {
                        "sigma": 15,
                        "peak_frequency": 33
                    },
                    "peak_detection": {
                        "threshold_ratio": 0.1,
                        "delta_ratio": 0.5,
                        "pre_max": 10,
                        "post_max": 10,
                        "pre_avg": 10,
                        "post_avg": 10,
                        "wait": 5
                    },
                    "analysis": {
                        "include_time_series": False,
                        "include_statistics": True,
                        "normalize_output": True
                    }
                },
                "tempo": {
                    "enabled": True,
                    "n_fft": 1024,
                    "hop_length": 256,
                    "gamma_spectral": 100.0,
                    "gamma_complex": 10.0,
                    "local_average_frames_spectral": 10,
                    "local_average_frames_complex": 40,
                    "normalize": True,
                    "tempogram_window_length": 500,
                    "tempogram_hop_length": 10,
                    "tempo_min": 30,
                    "tempo_max": 600,
                    "tempogram_autocorr_norm": False,
                    "plp_peak_prominence": 0.02,
                    "plp_peak_distance": None,
                    "plp_tempo_constrained": False,
                    "plp_tempo_constrained_min": 60,
                    "plp_tempo_constrained_max": 200
                },
                "harmonic_topology": {
                    "enabled": True,
                    "stft": {"n_fft": 4096, "hop_length": 2048, "window": "hann", "center": False},
                    "pcset": {"f_ref": 440.0, "f_min": 55.0, "f_max": None, "rounding": "nearest"},
                    "chroma": {"power": 2.0, "log_gamma": None},
                    "aggregation": "frame_robust",
                    "norm": "l2",
                    "semitone_shift": 0,
                    "h_delta_zscore": False,
                    "trim_ratio": 0.1,
                    "n_pitch_classes": 12,
                    "balances": [1, 2, 3, 4, 5, 6],
                    "quality_gating": {
                        "enabled": True,
                        "spectral_flatness_threshold": 0.8,
                        "topK_mass_threshold": 0.4,
                        "topK": 3
                    },
                    "output": {
                        "include_raw": True,
                        "include_normalized": True,
                        "include_h_metrics": True,
                        "include_thp_tmi": True,
                        "include_reliability_flag": True,
                        "include_qc_metrics": True,
                        "include_stability_metrics": True
                    }
                },
                "eventfulness": {
                    "enabled": True,
                    "novelty": {
                        "frontend": "pcen",
                        "stft": {"n_fft": 2048, "hop_length": 256, "window": "hann", "center": False},
                        "pcen": {
                            "gain": 0.98,
                            "bias": 2.0,
                            "power": 0.5,
                            "time_constant": 0.4,
                            "eps": 1e-6
                        },
                        "power": 2.0,
                        "log_gamma": 10.0,
                        "smooth_frames": 3,
                        "normalize": True,
                        "coverage_eps": 0.001
                    },
                    "peaks": {
                        "height_method": "mean",
                        "height_fixed": None,
                        "height_scale": 1.0,
                        "min_distance_sec": 0.1,
                        "prominence": None
                    }
                },
                "chroma": {
                    "enabled": False,
                    "backend": "librosa_chroma_stft",
                    "n_fft": 4096,
                    "hop_length": 2048,
                    "window": "hann",
                    "center": True,
                    "f_ref": 440.0,
                    "norm": None
                },
                "tonnetz": {
                    "enabled": True,
                    "enable_semantic_analysis": True,
                    "enable_signal_analysis": True,
                    "stft": {
                        "n_fft": 4096,
                        "hop_length": 1024,
                        "n_chroma": 12
                    },
                    "semantic": {
                        "frame_rate": 10,
                        "centroid_window": 50,
                        "path_smoothing": 3,
                        "hmm_transition_probability": 0.5,
                        "post_argmax_window": 21
                    },
                    "output": {
                        "include_triads": True,
                        "include_similarities": False,
                        "include_transformations": True,
                        "include_weighted_metrics": True,
                        "include_signal_raw": False,
                        "include_dual_track_diagnostics": False
                    }
                }
            },
            "analysis": {
                "sensitivity": {
                    "enabled": False,
                    "method": "grid",
                    "compute_ci": True,
                    "output_dir": "output/sensitivity_results",
                    "update_interval": 10,
                    "checkpoint_enabled": True,
                    "checkpoint_file": "sensitivity_checkpoint.json",
                    "max_variants": 200,
                    "key_metrics": ["ACI", "ADI", "NDSI", "T_event_density", "chord_entropy"],
                    "subset": {"n_files": 200, "seed": 42, "strategy": "random"},
                    "bayesian": {
                        "n_calls": 50,
                        "n_initial_points": 10,
                        "objective": "stability",
                        "acq_func": "gp_hedge"
                    },
                    "sobol": {
                        "enabled": True,
                        "n_samples": 64,
                        "target_metrics": ["T_event_density", "ACI"]
                    },
                    "morris": {
                        "enabled": True,
                        "n_trajectories": 20
                    },
                    "use_unified": True,
                    "ts_statistics": "basic",
                    "include_duration": False,
                    "validate": False,
                    "desktop_safe_mode": {
                        "enabled": True,
                        "max_tasks": 100,
                        "disable_ml_analyzers": True
                    },
                    "indices": {
                        "include_all": False,
                        "include": ["NDSI", "ACI", "ADI", "AEI", "BI", "Hf", "Ht", "LEQf", "SNRf", "NBPEAKS"],
                        "categories": {
                            "soundscape_core": ["NDSI", "BI", "AnthroEnergy", "BioEnergy", "rBA"],
                            "entropy": ["Hf", "Ht", "H_Havrda", "H_Renyi", "H_pairedShannon", "H_gamma", "H_GiniSimpson"],
                            "complexity": ["ACI", "TFSD", "RAOQ", "AGI"],
                            "diversity": ["ADI", "AEI"],
                            "temporal": ["ZCR", "MEANt", "VARt", "SKEWt", "KURTt", "ACTtFraction", "ACTtCount", "EVNtFraction"],
                            "spectral": ["MEANf", "VARf", "SKEWf", "KURTf", "LEQf", "SNRf", "BGNf", "ENRf"],
                            "activity": ["ACTspFract", "ACTspCount", "EVNspFract", "EVNspCount", "nROI", "aROI"]
                        },
                        "use_categories": []
                    },
                    "noise_robustness": {
                        "enabled": True,
                        "snr_levels_db": [40, 30, 20, 10, 5],
                        "noise_types": ["white", "pink", "brown"],
                        "n_trials": 3,
                        "seed": 42
                    },
                    "t_threshold_scan": {
                        "enabled": False,
                        "height_methods": ["mean", "median", "p75", "mad"],
                        "min_distances_sec": [0.05, 0.1, 0.2]
                    },
                    "stability_rating": {
                        "enabled": False,
                        "primary_metrics": ["T_event_density", "F12_5_raw"]
                    },
                    "parameter_grid": {
                        "acoustic": {
                            "spectrogram.nperseg": [512, 1024, 2048, 4096],
                            "spectrogram.noverlap_ratio": [0.25, 0.5, 0.75],
                            "spectrogram.window": ["hann", "hamming", "blackman"],
                            "temporal.db_threshold": [-30, -20, -10, -3]
                        },
                        "chroma": {
                            "n_fft": [2048, 4096, 8192],
                            "f_ref": [430.54, 440.0, 466.16]
                        },
                        "dissonance": {
                            "dissonance_function.sigma": [8, 15, 25],
                            "dissonance_function.peak_frequency": [25, 33, 50]
                        },
                        "harmonic_topology": {
                            "stft.n_fft": [2048, 4096, 8192],
                            "stft.hop_length": [1024, 2048, 4096],
                            "chroma.power": [1.0, 2.0, 3.0],
                            "norm": ["max", "sum"],
                            "aggregation": ["global_sum", "frame_mean"]
                        },
                        "eventfulness": {
                            "peaks.height_method": ["mean", "median", "p75", "mad"],
                            "peaks.height_scale": [0.5, 1.0, 1.5, 2.0],
                            "peaks.min_distance_sec": [0.05, 0.1, 0.15, 0.2],
                            "novelty.log_gamma": [5.0, 10.0, 20.0, 50.0],
                            "novelty.smooth_frames": [1, 3, 5, 7]
                        },
                        "chord": {
                            "template.harmonic_decay": [0.4, 0.5, 0.6, 0.7, 0.8],
                            "hmm.self_transition_prob": [0.85, 0.90, 0.95, 0.99],
                            "hmm.observation_temperature": [1.0, 2.0, 4.0],
                            "smoothing.method": ["median", "gaussian", "mean", "exponential"],
                            "smoothing.window": [3, 5, 7, 11],
                            "filtering.highpass_cutoff": [80, 150, 300],
                            "filtering.lowpass_cutoff": [8000, 11000, 14000]
                        },
                        "tempo": {
                            "n_fft": [512, 1024, 2048],
                            "hop_length": [128, 256, 512],
                            "gamma_spectral": [50.0, 100.0, 200.0],
                            "gamma_complex": [5.0, 10.0, 20.0],
                            "local_average_frames_spectral": [5, 10, 20],
                            "tempo_min": [20, 30, 60],
                            "tempo_max": [300, 600, 900],
                            "plp_peak_prominence": [0.01, 0.02, 0.05]
                        },
                        "tonnetz": {
                            "stft.n_fft": [2048, 4096, 8192],
                            "stft.hop_length": [512, 1024, 2048],
                            "stft.n_chroma": [12, 24, 36],
                            "semantic.frame_rate": [5, 10, 20],
                            "semantic.hmm_transition_probability": [0.3, 0.5, 0.7]
                        },
                        "musical": {
                            "parameters.fps_tempo": [50, 100, 200],
                            "parameters.fps_onset": [50, 100, 200],
                            "parameters.onset_peak_threshold": [0.3, 0.5, 0.7],
                            "parameters.onset_pre_avg": [0.05, 0.1, 0.2],
                            "parameters.onset_post_avg": [0.05, 0.1, 0.2]
                        },
                        "birdnet": {
                            "parameters.min_confidence": [0.05, 0.1, 0.2, 0.3],
                            "parameters.max_detections": [3, 5, 10],
                            "parameters.overlap": [0, 0.25, 0.5]
                        },
                        "yamnet": {
                            "parameters.top_k": [3, 5, 10],
                            "parameters.confidence_threshold": [0.05, 0.1, 0.2, 0.3],
                            "parameters.max_segments": [10, 20, 30]
                        }
                    }
                },
                "collinearity": {
                    "enabled": False,
                    "h_col": "F12_5_raw",
                    "t_col": "T_event_density",
                    "control_cols": ["duration_s"],
                    "extended_controls": {
                        "enabled": False,
                        "cols": ["LEQf", "spectral_centroid", "spectral_flatness"]
                    },
                    "n_cv_folds": 5
                }
            }
        }
    
    def set_global_param(self, param_name, value):
        """Set a global parameter (uses 'global' key for JSON compatibility)."""
        # Note: JSON uses 'global', ConfigManager converts to 'global_' on load
        if 'global' not in self._config:
            self._config['global'] = {}
        self._config['global'][param_name] = value
        return self
    
    def set_analyzer_enabled(self, analyzer_name, enabled=True):
        """Enable or disable an analyzer."""
        if 'analyzer' not in self._config:
            self._config['analyzer'] = {}
        if analyzer_name not in self._config['analyzer']:
            self._config['analyzer'][analyzer_name] = {}
        self._config['analyzer'][analyzer_name]['enabled'] = enabled
        return self
    
    def set_acoustic_param(self, param_name, value, section=''):
        """
        Set acoustic analyzer parameters.
        
        Args:
            param_name: Parameter name
            value: Parameter value
            section: Optional subsection ('temporal', 'spectrogram', 'frequency_limits', 'mask')
        """
        analyzer_config = self._ensure_analyzer_config('acoustic')
        
        if section:
            if section not in analyzer_config:
                analyzer_config[section] = {}
            analyzer_config[section][param_name] = value
        else:
            analyzer_config[param_name] = value
        return self
    
    def set_chord_param(self, param_name, value, section=''):
        """
        Set chord analyzer parameters.
        
        Args:
            param_name: Parameter name
            value: Parameter value  
            section: Optional subsection ('template', 'hmm', 'filtering', 'tuning')
        """
        analyzer_config = self._ensure_analyzer_config('chord')
        
        if section:
            if section not in analyzer_config:
                analyzer_config[section] = {}
            analyzer_config[section][param_name] = value
        else:
            analyzer_config[param_name] = value
        return self
    
    def set_chord_hmm_param(self, param_name, value):
        """Set chord HMM parameters (convenience method)."""
        return self.set_chord_param(param_name, value, 'hmm')
    
    def set_chord_template_param(self, param_name, value):
        """Set chord template parameters (convenience method)."""
        return self.set_chord_param(param_name, value, 'template')
    
    def set_chord_outputs(self, matrices=False, details=False, summary=True):
        """
        Set chord output content control.
        
        Args:
            matrices: Include large matrices (chroma, chordhmm)
            details: Include detail lists (dominant_pitches)
            summary: Include statistics (change_rate, entropy)
        """
        chord_cfg = self._ensure_analyzer_config('chord')
        chord_cfg['outputs'] = {
            "include_matrices": matrices,
            "include_details": details,
            "include_summary": summary
        }
        return self
    
    def set_chord_strategy(self, use_raw_for_hmm=False):
        """
        Set HMM input strategy.
        
        Args:
            use_raw_for_hmm: True=raw chroma (sensitive), False=smoothed (stable)
        """
        chord_cfg = self._ensure_analyzer_config('chord')
        chord_cfg['use_raw_for_hmm'] = use_raw_for_hmm
        return self
    
    def set_tempo_param(self, param_name, value):
        """Set tempo analyzer parameters."""
        analyzer_config = self._ensure_analyzer_config('tempo')
        analyzer_config[param_name] = value
        return self
    
    def set_musical_param(self, param_name, value, section=''):
        """
        Set musical analyzer parameters.
        
        Args:
            param_name: Parameter name
            value: Parameter value
            section: Optional subsection ('parameters')
        """
        analyzer_config = self._ensure_analyzer_config('musical')
        
        if section:
            if section not in analyzer_config:
                analyzer_config[section] = {}
            analyzer_config[section][param_name] = value
        else:
            analyzer_config[param_name] = value
        return self
    
    def set_dissonance_param(self, param_name, value, section=''):
        """
        Set dissonance analyzer parameters.
        
        Args:
            param_name: Parameter name
            value: Parameter value
            section: Optional subsection ('fft', 'dissonance_function', 'peak_detection', 'analysis')
        """
        analyzer_config = self._ensure_analyzer_config('dissonance')
        
        if section:
            if section not in analyzer_config:
                analyzer_config[section] = {}
            analyzer_config[section][param_name] = value
        else:
            analyzer_config[param_name] = value
        return self
    
    def set_birdnet_param(self, param_name, value, section=''):
        """
        Set birdnet analyzer parameters.
        
        Args:
            param_name: Parameter name
            value: Parameter value
            section: Optional subsection ('parameters')
        """
        analyzer_config = self._ensure_analyzer_config('birdnet')
        
        if section:
            if section not in analyzer_config:
                analyzer_config[section] = {}
            analyzer_config[section][param_name] = value
        else:
            analyzer_config[param_name] = value
        return self
    
    def set_yamnet_param(self, param_name, value, section=''):
        """
        Set yamnet analyzer parameters.
        
        Args:
            param_name: Parameter name
            value: Parameter value
            section: Optional subsection ('parameters')
        """
        analyzer_config = self._ensure_analyzer_config('yamnet')
        
        if section:
            if section not in analyzer_config:
                analyzer_config[section] = {}
            analyzer_config[section][param_name] = value
        else:
            analyzer_config[param_name] = value
        return self
    
    def set_eventfulness_param(self, param_name, value, section=''):
        """
        Set eventfulness analyzer parameters.
        
        Args:
            param_name: Parameter name
            value: Parameter value
            section: Optional subsection ('novelty', 'peaks', 'novelty.pcen')
        """
        analyzer_config = self._ensure_analyzer_config('eventfulness')
        
        if section:
            # Handle nested keys with dots (e.g. novelty.pcen)
            parts = section.split('.')
            curr = analyzer_config
            for part in parts:
                if part not in curr:
                    curr[part] = {}
                curr = curr[part]
            curr[param_name] = value
        else:
            analyzer_config[param_name] = value
        return self

    def get_config(self):
        """Get the configuration object."""
        return self._config

    def set_pcen_param(self, param_name, value):
        """
        Set PCEN parameters.
        
        Args:
            param_name: Parameter name (enabled, gain, bias, power, time_constant, eps)
            value: Parameter value
        """
        analyzer_config = self._ensure_analyzer_config('pcen')
        analyzer_config[param_name] = value
        return self
    
    def _ensure_analyzer_config(self, analyzer_name):
        """Ensure analyzer config section exists and return it."""
        if 'analyzer' not in self._config:
            self._config['analyzer'] = {}
        if analyzer_name not in self._config['analyzer']:
            self._config['analyzer'][analyzer_name] = {'enabled': True}
        return self._config['analyzer'][analyzer_name]
    
    def get_config_dict(self):
        """Get the configuration as a dictionary."""
        return copy.deepcopy(self._config)
    
    def save(self, output_path):
        """
        Save configuration to file.
        
        Args:
            output_path: Path to save the configuration file
        """
        output_path = Path(output_path)
        output_path.parent.mkdir(parents=True, exist_ok=True)
        
        with open(output_path, 'w', encoding='utf-8') as f:
            json.dump(self._config, f, indent=2, ensure_ascii=False)
        
        print(f"Configuration saved to: {output_path}")
        return self

def create_config_preset(preset_name='default', **kwargs):
    """
    Create a configuration preset with common settings.
    
    Args:
        preset_name: Name of the preset ('default', 'minimal', 'comprehensive', 'research')
        **kwargs: Additional parameters to override defaults
        
    Returns:
        ConfigBuilder instance with preset configuration
    """
    config = ConfigBuilder()
    
    if preset_name == 'minimal':
        # Only essential analyzers enabled
        config.set_analyzer_enabled('acoustic', True)
        config.set_analyzer_enabled('yamnet', False)
        config.set_analyzer_enabled('chord', False)
        config.set_analyzer_enabled('birdnet', False)
        config.set_analyzer_enabled('musical', False)
        config.set_analyzer_enabled('dissonance', False)
        config.set_analyzer_enabled('tempo', False)
        
    elif preset_name == 'comprehensive':
        # All analyzers enabled with enhanced settings
        for analyzer in ['acoustic', 'yamnet', 'chord', 'birdnet', 'musical', 'dissonance', 'tempo']:
            config.set_analyzer_enabled(analyzer, True)
        
        # Enhanced acoustic settings
        config.set_acoustic_param('include_per_bin_indices', True)
        config.set_acoustic_param('verbose', True)
        
        # Enhanced chord settings
        config.set_chord_hmm_param('enabled', True)
        config.set_chord_hmm_param('observation_method', 'softmax')
        config.set_chord_template_param('include_nonchord', True)
        
        # Enhanced dissonance settings
        config.set_dissonance_param('include_time_series', True, 'analysis')
        config.set_dissonance_param('include_statistics', True, 'analysis')
        
    elif preset_name == 'research':
        # Research-oriented settings with maximum detail
        for analyzer in ['acoustic', 'yamnet', 'chord', 'birdnet', 'musical', 'dissonance', 'tempo']:
            config.set_analyzer_enabled(analyzer, True)
        
        # Maximum detail settings
        config.set_acoustic_param('include_per_bin_indices', True)
        config.set_chord_hmm_param('observation_temperature', 0.5)
        config.set_musical_param('include_key', True)
        config.set_musical_param('include_tempo', True)
        config.set_musical_param('include_onsets', True)
        config.set_birdnet_param('include_all_detections', True)
        config.set_birdnet_param('include_time_info', True)
        config.set_yamnet_param('include_all_scores', True)
        config.set_yamnet_param('include_embeddings', True)
    
    # Apply any custom overrides
    for key, value in kwargs.items():
        if '.' in key:
            # Handle nested parameters like 'global.device'
            parts = key.split('.')
            section = parts[0]
            param = '.'.join(parts[1:])
            if section == 'global':
                config.set_global_param(param, value)
            # Add more section handlers as needed
        else:
            # Handle top-level parameters
            config.set_global_param(key, value)
    
    return config
