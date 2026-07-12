"""
Configuration service for managing Tethys system configuration.
Handles schema generation, validation, presets, and config operations.
"""
import json
from pathlib import Path
from typing import Dict, Any, Optional, List
from copy import deepcopy
import logging

logger = logging.getLogger(__name__)

# Path to default configs
DEFAULT_CONFIG_DIR = Path(__file__).parent.parent.parent / "defaultconfig"
EXAMPLES_CONFIG = Path(__file__).parent.parent.parent / "examples" / "config.json"


class ConfigService:
    """
    Service for configuration management.
    
    Features:
    - JSON Schema generation from example config
    - Preset loading from defaultconfig/
    - Config validation
    - Config diff and merge operations
    """
    
    def __init__(self):
        self._schema_cache: Optional[Dict[str, Any]] = None
        self._presets_cache: Optional[Dict[str, Dict[str, Any]]] = None
        self._example_config: Optional[Dict[str, Any]] = None
    
    def _load_example_config(self) -> Dict[str, Any]:
        """Load the example configuration file."""
        if self._example_config is None:
            if EXAMPLES_CONFIG.exists():
                with open(EXAMPLES_CONFIG, 'r', encoding='utf-8') as f:
                    self._example_config = json.load(f)
            else:
                self._example_config = {}
        return deepcopy(self._example_config)
    
    def _infer_type(self, value: Any) -> Dict[str, Any]:
        """Infer JSON Schema type from Python value."""
        if value is None:
            return {"type": "null"}
        elif isinstance(value, bool):
            return {"type": "boolean", "default": value}
        elif isinstance(value, int):
            return {"type": "integer", "default": value}
        elif isinstance(value, float):
            return {"type": "number", "default": value}
        elif isinstance(value, str):
            return {"type": "string", "default": value}
        elif isinstance(value, list):
            if len(value) == 0:
                return {"type": "array", "items": {}}
            elif all(isinstance(x, (int, float)) for x in value):
                return {
                    "type": "array",
                    "items": {"type": "number"},
                    "default": value
                }
            else:
                return {
                    "type": "array",
                    "items": self._infer_type(value[0]) if value else {},
                    "default": value
                }
        elif isinstance(value, dict):
            properties = {}
            for k, v in value.items():
                if not k.startswith("_"):  # Skip comment fields
                    properties[k] = self._infer_type(v)
            return {
                "type": "object",
                "properties": properties
            }
        return {}
    
    def get_schema(self) -> Dict[str, Any]:
        """
        Generate JSON Schema from example configuration.
        Schema includes types, defaults, and structure.
        """
        if self._schema_cache is not None:
            return self._schema_cache
        
        example = self._load_example_config()
        
        schema = {
            "$schema": "http://json-schema.org/draft-07/schema#",
            "title": "Tethys Configuration",
            "description": "Configuration schema for Tethys Soundscape Analysis System",
            "type": "object",
            "properties": {}
        }
        
        for key, value in example.items():
            schema["properties"][key] = self._infer_type(value)
        
        self._schema_cache = schema
        return schema
    
    def get_presets(self) -> Dict[str, Dict[str, Any]]:
        """
        Load all preset configurations from defaultconfig/ directory.
        Returns a dict mapping preset name to config.
        """
        if self._presets_cache is not None:
            return self._presets_cache
        
        presets = {}
        
        if DEFAULT_CONFIG_DIR.exists():
            for config_file in DEFAULT_CONFIG_DIR.glob("*.json"):
                preset_name = config_file.stem
                try:
                    with open(config_file, 'r', encoding='utf-8') as f:
                        presets[preset_name] = json.load(f)
                except Exception as e:
                    logger.warning(f"Failed to load preset {preset_name}: {e}")
        
        self._presets_cache = presets
        return presets
    
    def get_preset(self, name: str) -> Optional[Dict[str, Any]]:
        """Get a specific preset by name."""
        presets = self.get_presets()
        return deepcopy(presets.get(name))
    
    def list_presets(self) -> List[Dict[str, str]]:
        """List available presets with metadata."""
        presets = self.get_presets()
        result = []
        for name, config in presets.items():
            result.append({
                "name": name,
                "description": config.get("_description", ""),
                "analyzer_count": len(config.get("analyzer", {}))
            })
        return result
    
    def validate(self, config: Dict[str, Any]) -> Dict[str, Any]:
        """
        Validate a configuration.
        Returns validation result with any errors/warnings.
        """
        errors = []
        warnings = []
        
        # Check required top-level sections
        required_sections = ["input", "global", "analyzer"]
        for section in required_sections:
            if section not in config:
                errors.append(f"Missing required section: {section}")
        
        # Validate input section
        if "input" in config:
            if "audio_dir" not in config["input"]:
                warnings.append("input.audio_dir not specified")
        
        # Validate global section
        if "global" in config:
            device = config["global"].get("device", "cpu")
            if device not in ["cpu", "cuda"]:
                errors.append(f"Invalid device: {device}. Must be 'cpu' or 'cuda'")
        
        # Validate analysis section (if present)
        if "analysis" in config:
            analysis = config["analysis"]
            if "sensitivity" in analysis:
                sens = analysis["sensitivity"]
                if not isinstance(sens, dict):
                    errors.append("analysis.sensitivity must be a dict")
                elif "enabled" not in sens:
                    warnings.append("analysis.sensitivity.enabled not specified, defaulting to False")
        
        # Validate analyzers
        if "analyzer" in config:
            known_analyzers = [
                "acoustic", "yamnet", "birdnet", "chord", "dissonance",
                "tempo", "musical", "eventfulness", "harmonic_topology", "chroma",
                "tonnetz", "segmented"
            ]
            for analyzer in config["analyzer"]:
                if analyzer not in known_analyzers and not analyzer.startswith("_"):
                    warnings.append(f"Unknown analyzer: {analyzer}")
        
        return {
            "valid": len(errors) == 0,
            "errors": errors,
            "warnings": warnings
        }
    
    def diff(self, config_a: Dict[str, Any], config_b: Dict[str, Any], path: str = "") -> List[Dict[str, Any]]:
        """
        Compare two configurations and return differences.
        """
        differences = []
        
        all_keys = set(config_a.keys()) | set(config_b.keys())
        
        for key in all_keys:
            if key.startswith("_"):
                continue
                
            current_path = f"{path}.{key}" if path else key
            
            if key not in config_a:
                differences.append({
                    "path": current_path,
                    "type": "added",
                    "value": config_b[key]
                })
            elif key not in config_b:
                differences.append({
                    "path": current_path,
                    "type": "removed",
                    "value": config_a[key]
                })
            elif config_a[key] != config_b[key]:
                if isinstance(config_a[key], dict) and isinstance(config_b[key], dict):
                    differences.extend(self.diff(config_a[key], config_b[key], current_path))
                else:
                    differences.append({
                        "path": current_path,
                        "type": "changed",
                        "old_value": config_a[key],
                        "new_value": config_b[key]
                    })
        
        return differences
    
    def merge(self, base: Dict[str, Any], overlay: Dict[str, Any]) -> Dict[str, Any]:
        """
        Deep merge overlay onto base configuration.
        """
        result = deepcopy(base)
        
        for key, value in overlay.items():
            if key in result and isinstance(result[key], dict) and isinstance(value, dict):
                result[key] = self.merge(result[key], value)
            else:
                result[key] = deepcopy(value)
        
        return result
    
    def clear_cache(self) -> None:
        """Clear all cached data."""
        self._schema_cache = None
        self._presets_cache = None
        self._example_config = None


# Global config service instance
config_service = ConfigService()
