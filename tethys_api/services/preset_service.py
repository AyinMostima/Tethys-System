"""
Preset Management Service

Handles preset CRUD operations across three levels:
1. Project presets (project-specific, highest priority)
2. User presets (global user-defined)
3. System presets (default, read-only, lowest priority)
"""
import json
import logging
from pathlib import Path
from typing import Dict, List, Optional, Any, Literal
from datetime import datetime

logger = logging.getLogger(__name__)

# Preset locations
PROJECT_ROOT = Path(__file__).parent.parent.parent
SYSTEM_PRESETS_DIR = PROJECT_ROOT / "defaultconfig"
USER_PRESETS_DIR = Path.home() / ".tethys" / "user_presets"


class PresetService:
    """Service for managing configuration presets with 3-level priority."""

    def __init__(self):
        USER_PRESETS_DIR.mkdir(parents=True, exist_ok=True)

    def list_presets(
        self,
        project_id: Optional[str] = None,
        project_dir: Optional[str] = None
    ) -> List[Dict[str, Any]]:
        """
        List all available presets with priority.

        Priority order:
        1. Project presets (highest)
        2. User presets
        3. System presets (lowest)

        Presets with same name are shadowed by higher priority sources.
        """
        presets = []
        seen_names = set()

        # 1. Project presets (highest priority)
        if project_id and project_dir:
            project_presets_dir = Path(project_dir) / "presets"
            if project_presets_dir.exists():
                for preset_file in project_presets_dir.glob("*.json"):
                    try:
                        preset = self._load_preset_file(preset_file, 'project')
                        if preset['name'] not in seen_names:
                            preset['priority'] = 1
                            presets.append(preset)
                            seen_names.add(preset['name'])
                    except Exception as e:
                        logger.warning(f"Failed to load project preset {preset_file}: {e}")

        # 2. User presets
        if USER_PRESETS_DIR.exists():
            for preset_file in USER_PRESETS_DIR.glob("*.json"):
                try:
                    preset = self._load_preset_file(preset_file, 'user')
                    if preset['name'] not in seen_names:
                        preset['priority'] = 2
                        presets.append(preset)
                        seen_names.add(preset['name'])
                except Exception as e:
                    logger.warning(f"Failed to load user preset {preset_file}: {e}")

        # 3. System presets (lowest priority)
        if SYSTEM_PRESETS_DIR.exists():
            for preset_file in SYSTEM_PRESETS_DIR.glob("*.json"):
                try:
                    preset = self._load_preset_file(preset_file, 'system')
                    if preset['name'] not in seen_names:
                        preset['priority'] = 3
                        presets.append(preset)
                        seen_names.add(preset['name'])
                except Exception as e:
                    logger.warning(f"Failed to load system preset {preset_file}: {e}")

        # Sort by priority, then by name
        presets.sort(key=lambda p: (p['priority'], p['display_name']))
        return presets

    def _load_preset_file(
        self,
        preset_file: Path,
        category: str
    ) -> Dict[str, Any]:
        """Load a preset file and extract metadata."""
        with open(preset_file, 'r', encoding='utf-8') as f:
            config = json.load(f)

        # Count enabled analyzers
        analyzers_enabled = 0
        if 'analyzer' in config:
            for analyzer_cfg in config['analyzer'].values():
                if isinstance(analyzer_cfg, dict) and analyzer_cfg.get('enabled', False):
                    analyzers_enabled += 1

        # Get description
        description = self._get_preset_description(preset_file.stem, config)

        return {
            'name': preset_file.stem,
            'display_name': config.get('preset_name', preset_file.stem),
            'description': description,
            'category': category,
            'config': config,
            'analyzers_enabled': analyzers_enabled,
            'is_readonly': category == 'system',
            'created_at': self._get_file_time(preset_file),
            'updated_at': self._get_file_time(preset_file)
        }

    def get_preset(
        self,
        preset_name: str,
        project_id: Optional[str] = None,
        project_dir: Optional[str] = None
    ) -> Optional[Dict[str, Any]]:
        """Get a specific preset by name, searching with priority."""
        search_paths = []

        # 1. Project presets (highest priority)
        if project_id and project_dir:
            search_paths.append((Path(project_dir) / "presets", 'project'))

        # 2. User presets
        search_paths.append((USER_PRESETS_DIR, 'user'))

        # 3. System presets
        search_paths.append((SYSTEM_PRESETS_DIR, 'system'))

        for search_dir, category in search_paths:
            preset_file = search_dir / f"{preset_name}.json"
            if preset_file.exists():
                try:
                    preset = self._load_preset_file(preset_file, category)
                    preset['source_path'] = str(preset_file)
                    return preset
                except Exception as e:
                    logger.warning(f"Failed to load preset {preset_name} from {category}: {e}")

        return None

    def save_preset(
        self,
        preset_name: str,
        config: Dict[str, Any],
        display_name: str,
        description: str,
        project_id: Optional[str] = None,
        project_dir: Optional[str] = None,
        category: Literal['user', 'project'] = 'project'
    ) -> Dict[str, Any]:
        """
        Save a preset to user or project directory.

        Args:
            preset_name: Preset filename (without .json)
            config: Full configuration dictionary
            display_name: Human-readable name
            description: Preset description
            project_id: Project ID (required for category='project')
            project_dir: Project directory (required for category='project')
            category: 'user' or 'project'
        """
        # Determine save location
        if category == 'project':
            if not project_dir:
                raise ValueError("project_dir is required for project presets")
            save_dir = Path(project_dir) / "presets"
        else:
            save_dir = USER_PRESETS_DIR

        save_dir.mkdir(parents=True, exist_ok=True)

        # Add metadata to config
        config_with_meta = {
            **config,
            'preset_name': display_name,
            'preset_description': description,
            'created_at': datetime.now().isoformat(),
            'updated_at': datetime.now().isoformat()
        }

        # Save preset
        preset_file = save_dir / f"{preset_name}.json"
        with open(preset_file, 'w', encoding='utf-8') as f:
            json.dump(config_with_meta, f, indent=2, ensure_ascii=False)

        logger.info(f"Saved preset '{preset_name}' to {preset_file}")

        return {
            'name': preset_name,
            'path': str(preset_file),
            'category': category
        }

    def delete_preset(
        self,
        preset_name: str,
        category: Literal['user', 'project'],
        project_dir: Optional[str] = None
    ) -> bool:
        """Delete a user or project preset (system presets are read-only)."""
        if category == 'system':
            raise ValueError("Cannot delete system presets")

        if category == 'project':
            if not project_dir:
                raise ValueError("project_dir is required for project presets")
            preset_file = Path(project_dir) / "presets" / f"{preset_name}.json"
        else:
            preset_file = USER_PRESETS_DIR / f"{preset_name}.json"

        if preset_file.exists():
            preset_file.unlink()
            logger.info(f"Deleted preset '{preset_name}' from {preset_file}")
            return True

        return False

    def _get_preset_description(self, preset_name: str, config: Dict) -> str:
        """Get preset description from config or fallback."""
        if 'preset_description' in config:
            return config['preset_description']

        # Predefined descriptions for system presets
        system_descriptions = {
            "soundscape_research": "Optimized for H-T framework publication with balanced settings",
            "bird_diversity": "High-sensitivity bird species identification",
            "publication_ready": "Balanced settings for final manuscript runs",
            "sensitivity_analysis": "Configured for global and scenario-driven sensitivity analysis",
            "ht_validation": "Focused on verifying H-T orthogonality claims",
            "full_feature": "All analyzers enabled with comprehensive output",
            "minimal_fast": "Minimal configuration for quick testing"
        }

        return system_descriptions.get(preset_name, f"Configuration preset: {preset_name}")

    def _get_file_time(self, file_path: Path) -> str:
        """Get file modification time as ISO string."""
        return datetime.fromtimestamp(file_path.stat().st_mtime).isoformat()

    def merge_presets(
        self,
        preset_names: List[str],
        project_id: Optional[str] = None,
        project_dir: Optional[str] = None
    ) -> Dict[str, Any]:
        """
        Merge multiple presets in order (later presets override earlier).
        
        Useful for applying presets in priority order.
        """
        merged_config = {}
        applied = []
        
        for name in preset_names:
            preset = self.get_preset(name, project_id=project_id, project_dir=project_dir)
            if preset and 'config' in preset:
                self._deep_merge(merged_config, preset['config'])
                applied.append(name)
        
        return {
            'config': merged_config,
            'applied_presets': applied
        }
    
    def _deep_merge(self, base: Dict, overlay: Dict) -> None:
        """Deep merge overlay into base (modifies base in-place)."""
        for key, value in overlay.items():
            if key in base and isinstance(base[key], dict) and isinstance(value, dict):
                self._deep_merge(base[key], value)
            else:
                base[key] = value

    def copy_preset(
        self,
        source_name: str,
        target_name: str,
        target_category: Literal['user', 'project'],
        source_project_id: Optional[str] = None,
        source_project_dir: Optional[str] = None,
        target_project_id: Optional[str] = None,
        target_project_dir: Optional[str] = None
    ) -> Dict[str, Any]:
        """
        Copy a preset from one level to another.
        
        Useful for creating project-specific versions of system presets.
        """
        source = self.get_preset(
            source_name, 
            project_id=source_project_id, 
            project_dir=source_project_dir
        )
        if not source:
            raise ValueError(f"Source preset '{source_name}' not found")
        
        return self.save_preset(
            preset_name=target_name,
            config=source['config'],
            display_name=source.get('display_name', target_name),
            description=f"Copy of {source_name} ({source.get('category', 'unknown')})",
            project_id=target_project_id,
            project_dir=target_project_dir,
            category=target_category
        )

    def get_effective_config(
        self,
        preset_order: List[str],
        project_id: Optional[str] = None,
        project_dir: Optional[str] = None
    ) -> Dict[str, Any]:
        """
        Get effective configuration by merging presets in the given order.
        
        This implements the priority manager's merge logic.
        """
        return self.merge_presets(preset_order, project_id, project_dir)


# Global service instance
preset_service = PresetService()
