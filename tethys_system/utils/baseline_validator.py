"""
Baseline Parameter Validator

Validates that harmonic topology parameters conform to the established
baseline configuration. Prevents accidental use of dangerous parameter
combinations that can cause extreme metric drift.

References:
    - Sensitivity Analysis Report (2026-01-22): norm=max causes +326% drift
    - Review Document (2026-01-23): strict_baseline mode required

Usage:
    validator = BaselineValidator(strict=True)
    warnings = validator.validate_harmonic_topology_params(params)
    if warnings:
        for w in warnings:
            logger.warning(w)
"""
from __future__ import annotations

import logging
from dataclasses import dataclass
from typing import Any, Dict, List, Optional

logger = logging.getLogger(__name__)


@dataclass
class ParameterConstraint:
    """Constraint definition for a locked parameter."""
    name: str
    description: str
    # For enum-like parameters
    allowed_values: Optional[List[Any]] = None
    dangerous_values: Optional[List[Any]] = None
    # For numeric parameters
    min_value: Optional[float] = None
    max_value: Optional[float] = None
    default_value: Optional[Any] = None
    # Severity
    severity: str = "error"  # "error" or "warning"


# Baseline parameter constraints based on sensitivity analysis
HARMONIC_TOPOLOGY_CONSTRAINTS = [
    ParameterConstraint(
        name="norm",
        description="Normalization method for pitch-class vector",
        allowed_values=["l2", "l1"],
        dangerous_values=["max"],
        default_value="l2",
        severity="error",
    ),
    ParameterConstraint(
        name="chroma.power",
        description="Chroma power exponent",
        min_value=1.0,
        max_value=2.5,
        default_value=2.0,
        severity="error",
    ),
    ParameterConstraint(
        name="aggregation",
        description="Aggregation method for frame-level forces",
        allowed_values=["frame_robust", "frame_mean"],
        dangerous_values=["global_sum"],
        default_value="frame_robust",
        severity="warning",
    ),
    ParameterConstraint(
        name="pcset.f_ref",
        description="Reference frequency for pitch class mapping",
        min_value=430.0,
        max_value=450.0,
        default_value=440.0,
        severity="warning",
    ),
]


class BaselineValidationError(Exception):
    """Raised when strict baseline validation fails."""
    pass


class BaselineValidator:
    """
    Validates harmonic topology parameters against baseline constraints.
    
    In strict mode, dangerous parameter values will raise errors unless
    explicitly overridden. In non-strict mode, only warnings are logged.
    
    Parameters
    ----------
    strict : bool
        If True, raise errors for dangerous parameters.
        If False, only log warnings.
    override_locked_params : bool
        If True, allow dangerous parameters (with warnings).
    """
    
    def __init__(self, strict: bool = True, override_locked_params: bool = False):
        self.strict = strict
        self.override_locked_params = override_locked_params
        self.constraints = HARMONIC_TOPOLOGY_CONSTRAINTS
    
    def _get_nested_value(self, params: Dict[str, Any], path: str) -> Optional[Any]:
        """Get value from nested dict using dot notation."""
        parts = path.split(".")
        current = params
        for part in parts:
            if isinstance(current, dict) and part in current:
                current = current[part]
            else:
                return None
        return current
    
    def validate_harmonic_topology_params(
        self, 
        params: Dict[str, Any]
    ) -> List[str]:
        """
        Validate harmonic topology parameters against baseline constraints.
        
        Parameters
        ----------
        params : dict
            The harmonic_topology configuration dict.
        
        Returns
        -------
        List[str]
            List of warning/error messages.
        
        Raises
        ------
        BaselineValidationError
            If strict=True and dangerous parameters are used without override.
        """
        messages = []
        errors = []
        
        for constraint in self.constraints:
            value = self._get_nested_value(params, constraint.name)
            
            if value is None:
                # Parameter not specified, will use default (safe)
                continue
            
            violation = None
            
            # Check enum constraints
            if constraint.dangerous_values and value in constraint.dangerous_values:
                violation = (
                    f"[DANGEROUS] {constraint.name}={value} is known to cause "
                    f"extreme metric drift. Allowed: {constraint.allowed_values}. "
                    f"Reason: {constraint.description}"
                )
            elif constraint.allowed_values and value not in constraint.allowed_values:
                violation = (
                    f"[INVALID] {constraint.name}={value} is not in allowed values "
                    f"{constraint.allowed_values}. Reason: {constraint.description}"
                )
            
            # Check numeric constraints
            if constraint.min_value is not None and isinstance(value, (int, float)):
                if value < constraint.min_value:
                    violation = (
                        f"[OUT_OF_RANGE] {constraint.name}={value} is below minimum "
                        f"{constraint.min_value}. Reason: {constraint.description}"
                    )
            if constraint.max_value is not None and isinstance(value, (int, float)):
                if value > constraint.max_value:
                    violation = (
                        f"[OUT_OF_RANGE] {constraint.name}={value} exceeds maximum "
                        f"{constraint.max_value}. Reason: {constraint.description}"
                    )
            
            if violation:
                if constraint.severity == "error":
                    errors.append(violation)
                else:
                    messages.append(violation)
        
        # Handle errors based on mode
        if errors:
            if self.strict and not self.override_locked_params:
                error_msg = (
                    "Baseline validation failed. The following dangerous parameters "
                    "were detected:\n" + "\n".join(f"  - {e}" for e in errors) +
                    "\n\nTo override, set 'override_locked_params: true' in config, "
                    "or use BaselineValidator(strict=False)."
                )
                raise BaselineValidationError(error_msg)
            else:
                # Convert to warnings if override is allowed
                for e in errors:
                    warning_msg = f"[OVERRIDE] {e}"
                    messages.append(warning_msg)
                    logger.warning(warning_msg)
        
        # Log all warnings
        for msg in messages:
            if not msg.startswith("[OVERRIDE]"):
                logger.warning(msg)
        
        return messages
    
    def get_baseline_summary(self) -> Dict[str, Any]:
        """
        Get a summary of baseline parameter constraints.
        
        Returns
        -------
        Dict[str, Any]
            Summary suitable for inclusion in run metadata.
        """
        return {
            "baseline_version": "current",
            "strict_mode": self.strict,
            "override_locked": self.override_locked_params,
            "locked_parameters": {
                c.name: {
                    "default": c.default_value,
                    "allowed": c.allowed_values,
                    "dangerous": c.dangerous_values,
                } for c in self.constraints if c.severity == "error"
            },
            "recommended_parameters": {
                c.name: c.default_value for c in self.constraints
            },
        }


def validate_config(config: Dict[str, Any], strict: bool = True) -> List[str]:
    """
    Convenience function to validate full config.
    
    Parameters
    ----------
    config : dict
        Full configuration dict.
    strict : bool
        Whether to enforce strict baseline mode.
    
    Returns
    -------
    List[str]
        List of warning messages.
    """
    validator = BaselineValidator(
        strict=strict,
        override_locked_params=config.get("override_locked_params", False)
    )
    
    ht_params = config.get("analyzer", {}).get("harmonic_topology", {})
    return validator.validate_harmonic_topology_params(ht_params)
