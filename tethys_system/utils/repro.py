# tethys_system/utils/repro.py
"""
Reproducibility utilities for Tethys.

Ensures consistent RNG states across Python, NumPy, and optionally PyTorch.
"""
from __future__ import annotations

import os
import random
from typing import Optional

import numpy as np


def set_global_seed(seed: Optional[int]) -> int:
    """
    Set global RNG seeds for reproducibility across python/random/numpy.
    If torch is installed, also sets torch seeds and deterministic flags.

    Args:
        seed: Integer seed value. If None, defaults to 0.

    Returns:
        The normalized seed actually used (int).
    """
    if seed is None:
        seed = 0
    seed = int(seed) & 0xFFFFFFFF

    os.environ["PYTHONHASHSEED"] = str(seed)

    random.seed(seed)
    np.random.seed(seed)

    # Optional: torch reproducibility if torch exists
    try:
        import torch
        torch.manual_seed(seed)
        if torch.cuda.is_available():
            torch.cuda.manual_seed_all(seed)
        # Deterministic behavior (may reduce performance)
        torch.backends.cudnn.deterministic = True
        torch.backends.cudnn.benchmark = False
    except ImportError:
        pass
    except Exception:
        pass

    return seed


def get_file_seed(global_seed: int, file_path: str) -> int:
    """
    Derive a stable per-file seed from global seed and file path.

    This ensures each file gets a unique but reproducible seed,
    avoiding identical sampling across different files.

    Args:
        global_seed: The global experiment seed.
        file_path: Path to the audio file.

    Returns:
        A deterministic seed unique to this file.
    """
    import hashlib
    h = hashlib.sha256(file_path.encode("utf-8")).hexdigest()
    file_seed = (global_seed ^ int(h[:8], 16)) & 0xFFFFFFFF
    return file_seed
