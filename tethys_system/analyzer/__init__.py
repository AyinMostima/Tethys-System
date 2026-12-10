"""
Analyzer modules for Tethys Audio Processing System
"""

from importlib import import_module as _import_module

__author__ = "AyinMostima"
__version__ = "0.1.0"

__all__ = [
    'AcousticAnalyzer',
    'BirdNetAnalyzer', 
    'ChordAnalyzer',
    'DissonanceAnalyzer',
    'FourierBalanceAnalyzer',
    'MusicalAnalyzer',
    'TempoAnalyzer',
    'TonnetzAnalyzer',
    'YamnetAnalyzer',
    'HarmonicTopologyAnalyzer',
    'EventfulnessAnalyzer'
]

_ANALYZER_MODULES = {
    'AcousticAnalyzer': '.acoustic',
    'BirdNetAnalyzer': '.birdnet',
    'ChordAnalyzer': '.chord',
    'DissonanceAnalyzer': '.dissonance',
    'FourierBalanceAnalyzer': '.fourier_balance',
    'MusicalAnalyzer': '.musical',
    'TempoAnalyzer': '.tempo',
    'TonnetzAnalyzer': '.tonnetz',
    'YamnetAnalyzer': '.yamnet',
    'HarmonicTopologyAnalyzer': '.harmonic_topology_analyzer',
    'EventfulnessAnalyzer': '.eventfulness_analyzer',
}


def __getattr__(name: str):
    module_name = _ANALYZER_MODULES.get(name)
    if module_name is None:
        raise AttributeError(f"module {__name__!r} has no attribute {name!r}")
    analyzer = getattr(_import_module(module_name, __name__), name)
    globals()[name] = analyzer
    return analyzer


def __dir__() -> list[str]:
    return sorted(globals().keys() | _ANALYZER_MODULES.keys())
