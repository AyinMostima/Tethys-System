# tethys_system/analysis/sensitivity_validator.py
"""
Configuration Validator for Sensitivity Analysis

Validates sensitivity analysis configuration before execution to catch
errors early and provide helpful error messages.
"""
from __future__ import annotations

import warnings
from typing import Any, Dict, List, Tuple

from tethys_system.analysis.parameter_registry import (
    PARAMETER_REGISTRY, get_parameter_spec
)
from tethys_system.analysis.index_registry import (
    INDEX_CATEGORIES, get_all_indices
)


def validate_sensitivity_config(
    scfg: Any, 
    available_analyzers: List[str] = None
) -> Tuple[List[str], List[str]]:
    """
    Validate sensitivity analysis configuration.
    
    Args:
        scfg: Sensitivity configuration object
        available_analyzers: List of enabled analyzer names
    
    Returns:
        (errors, warnings) - Lists of error and warning messages
    """
    errors = []
    warn_list = []
    
    if available_analyzers is None:
        available_analyzers = list(PARAMETER_REGISTRY.keys())
    
    # 1. Check parameter_grid
    param_grid = _get_attr(scfg, 'parameter_grid', None)
    if param_grid is not None:
        if hasattr(param_grid, '__dict__'):
            param_grid = param_grid.__dict__
        
        for analyzer, params in param_grid.items():
            if analyzer.startswith("_"):
                continue
            
            if analyzer not in PARAMETER_REGISTRY:
                warn_list.append(f"Unknown analyzer in parameter_grid: '{analyzer}'")
                continue
            
            if analyzer not in available_analyzers:
                warn_list.append(f"Analyzer '{analyzer}' in parameter_grid but not enabled")
            
            if hasattr(params, '__dict__'):
                params = params.__dict__
            
            if isinstance(params, dict):
                for param_path, values in params.items():
                    if param_path.startswith("_"):
                        continue
                    
                    spec = get_parameter_spec(analyzer, param_path)
                    if not spec:
                        warn_list.append(
                            f"Parameter not in registry: {analyzer}.{param_path}"
                        )
    
    # 2. Check indices
    indices_cfg = _get_attr(scfg, 'indices', None)
    if indices_cfg is not None:
        # Check include list
        include_list = _get_attr(indices_cfg, 'include', [])
        if include_list:
            known_indices = set(get_all_indices())
            for idx in include_list:
                if idx not in known_indices:
                    warn_list.append(f"Unknown index in indices.include: '{idx}'")
        
        # Check use_categories
        use_categories = _get_attr(indices_cfg, 'use_categories', [])
        if use_categories:
            for cat in use_categories:
                if cat not in INDEX_CATEGORIES:
                    errors.append(f"Unknown category in indices.use_categories: '{cat}'")
    
    # 3. Check method
    method = _get_attr(scfg, 'method', 'grid')
    valid_methods = ['grid', 'bayesian', 'sobol', 'morris']
    if method not in valid_methods:
        errors.append(f"Invalid sensitivity method: '{method}'. Valid: {valid_methods}")
    
    # 4. Check subset config
    subset = _get_attr(scfg, 'subset', None)
    if subset is not None:
        n_files = _get_attr(subset, 'n_files', None)
        if n_files is not None:
            if not isinstance(n_files, int) or n_files < 1:
                errors.append(f"subset.n_files must be a positive integer, got: {n_files}")
    
    return errors, warn_list


def _get_attr(obj: Any, key: str, default: Any = None) -> Any:
    """Get attribute from object or dict."""
    if hasattr(obj, key):
        return getattr(obj, key)
    elif isinstance(obj, dict):
        return obj.get(key, default)
    return default


def emit_warnings(warn_list: List[str]) -> None:
    """Emit warnings for each item in the list."""
    for msg in warn_list:
        warnings.warn(f"[sensitivity] {msg}", UserWarning)


def check_and_warn(scfg: Any, available_analyzers: List[str] = None) -> bool:
    """
    Validate config and emit warnings/errors.
    
    Returns:
        True if no errors, False if there are errors
    """
    errors, warn_list = validate_sensitivity_config(scfg, available_analyzers)
    
    # Emit warnings
    emit_warnings(warn_list)
    
    # Print errors
    for err in errors:
        print(f"[sensitivity] ERROR: {err}")
    
    return len(errors) == 0
