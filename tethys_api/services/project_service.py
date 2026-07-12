"""
Project Service

Handles project CRUD operations, config persistence, and file system validation.
Projects are stored as JSON files in the user's home directory.
"""
from __future__ import annotations

import json
import uuid
import os
import time
from datetime import datetime
from pathlib import Path
from typing import Dict, List, Optional, Any
from threading import Lock
import logging

from ..models.project import Project, ProjectCreate, ProjectUpdate, ProjectSummary

logger = logging.getLogger(__name__)

# Default storage location for projects
# On Windows: C:\Users\<user>\.tethys\projects\
# On Linux/Mac: ~/.tethys/projects/
DEFAULT_PROJECTS_DIR = Path.home() / ".tethys" / "projects"


# Lightweight index structure for C drive registry
# Only contains project location metadata, NOT full project data
ProjectIndex = Dict[str, Any]


class ProjectService:
    """
    Service for managing Tethys projects.
    
    Features:
    - Create/Read/Update/Delete projects
    - Persist project configs to JSON files
    - Validate audio and output directories
    - Count audio files in project directory
    - Auto-refresh cache with TTL
    """
    
    def __init__(self, projects_dir: Optional[Path] = None):
        self.projects_dir = projects_dir or DEFAULT_PROJECTS_DIR
        self.projects_dir.mkdir(parents=True, exist_ok=True)
        self._cache: Dict[str, Project] = {}
        self._cache_lock = Lock()
        self._last_refresh = 0.0
        self._cache_ttl = 5.0  # Cache TTL in seconds
        self._load_all_projects()
    
    def _should_refresh_cache(self) -> bool:
        """Check if cache should be refreshed based on TTL."""
        return time.time() - self._last_refresh > self._cache_ttl

    def _refresh_cache_if_needed(self) -> None:
        """Refresh cache if TTL expired."""
        if self._should_refresh_cache():
            with self._cache_lock:
                # Double-check after acquiring lock
                if self._should_refresh_cache():
                    self._load_all_projects()
                    self._last_refresh = time.time()
    
    def _load_all_projects(self) -> None:
        """
        Load all existing projects from disk into cache.

        Strategy:
        1. Read lightweight index files from C drive (~/.tethys/projects/)
        2. Load full project data from project folder manifest (tethys_project.json)
        3. If manifest is missing, use index data as fallback
        """
        self._cache.clear()
        for index_file in self.projects_dir.glob("*.json"):
            try:
                with open(index_file, "r", encoding="utf-8") as f:
                    index_data: ProjectIndex = json.load(f)

                # Index should only contain: id, name, project_dir, created_at, updated_at
                project_id = index_data.get("id")
                project_dir = index_data.get("project_dir")

                if not project_id or not project_dir:
                    logger.warning(f"Invalid index file {index_file}: missing id or project_dir")
                    continue

                # Try to load full project data from manifest
                manifest_path = Path(project_dir) / "tethys_project.json"
                if manifest_path.exists():
                    try:
                        with open(manifest_path, "r", encoding="utf-8") as mf:
                            manifest_data = json.load(mf)
                        project = Project(**manifest_data)
                    except Exception as e:
                        logger.warning(f"Failed to load manifest {manifest_path}: {e}, using index data")
                        # Fallback: create Project from index data
                        project = Project(
                            id=project_id,
                            name=index_data.get("name", "Unknown"),
                            project_dir=project_dir,
                            audio_dir=index_data.get("audio_dir"),
                            output_dir=index_data.get("output_dir", ""),
                            audio_sources=index_data.get("audio_sources", []),
                            config=index_data.get("config", {}),
                            preset_base=index_data.get("preset_base"),
                            created_at=index_data.get("created_at", ""),
                            updated_at=index_data.get("updated_at", "")
                        )
                else:
                    # No manifest found, use index data only
                    logger.info(f"No manifest found for {project_id}, using index data")
                    project = Project(
                        id=project_id,
                        name=index_data.get("name", "Unknown"),
                        project_dir=project_dir,
                        audio_dir=index_data.get("audio_dir"),
                        output_dir=index_data.get("output_dir", ""),
                        audio_sources=index_data.get("audio_sources", []),
                        config=index_data.get("config", {}),
                        preset_base=index_data.get("preset_base"),
                        created_at=index_data.get("created_at", ""),
                        updated_at=index_data.get("updated_at", "")
                    )

                self._cache[project.id] = project
            except Exception as e:
                logger.warning(f"Failed to load project from {index_file}: {e}")
    
    def _save_project(self, project: Project) -> None:
        """
        Save a project to disk (central index and local manifest).

        Design Principle:
        - C drive index (~/.tethys/projects/): ONLY location metadata
        - Project folder (tethys_project.json): FULL project data (config, sites, presets)
        """
        # 1. Save lightweight index to C drive (~/.tethys/projects/)
        # Only contains: id, name, project_dir, created_at, updated_at
        # This is the MINIMAL data needed to find and list projects
        index_data: ProjectIndex = {
            "id": project.id,
            "name": project.name,
            "project_dir": project.project_dir,
            "created_at": project.created_at,
            "updated_at": project.updated_at
        }

        index_file = self.projects_dir / f"{project.id}.json"
        with open(index_file, "w", encoding="utf-8") as f:
            json.dump(index_data, f, indent=2, ensure_ascii=False)

        # 2. Save FULL project manifest to project folder
        # Contains: config, audio_sources, preset_base, and all other project data
        if project.project_dir:
            self._save_manifest(project)

    def _save_manifest(self, project: Project) -> None:
        """
        Save a tethys_project.json manifest inside the project root.

        This manifest contains the FULL project data including:
        - config (all analysis settings)
        - audio_sources (all audio directories)
        - preset_base (which preset was used)
        - All other project metadata

        This is the "source of truth" for the project data.
        The C drive index only points to this file.
        """
        try:
            root_path = Path(project.project_dir)
            if root_path.exists():
                manifest_file = root_path / "tethys_project.json"
                with open(manifest_file, "w", encoding="utf-8") as f:
                    json.dump(project.model_dump(), f, indent=2, ensure_ascii=False)
                logger.info(f"Manifest saved to {manifest_file}")
        except Exception as e:
            logger.warning(f"Failed to save manifest to project root: {e}")
    
    def _delete_project_file(self, project_id: str) -> None:
        """Delete a project file from disk."""
        project_file = self.projects_dir / f"{project_id}.json"
        if project_file.exists():
            project_file.unlink()
    
    def _generate_id(self) -> str:
        """Generate a unique project ID."""
        return f"proj_{uuid.uuid4().hex[:12]}"
    
    def _count_audio_files(self, audio_dir: str, extensions: tuple = (".wav", ".mp3", ".flac", ".ogg")) -> int:
        """Count audio files in a directory."""
        try:
            path = Path(audio_dir)
            if not path.exists():
                return 0
            count = 0
            for ext in extensions:
                count += len(list(path.glob(f"**/*{ext}")))  # Recursive includes top-level
            return count
        except Exception:
            return 0
    
    def _check_has_results(self, output_dir: str) -> bool:
        """Check if results exist in output directory."""
        try:
            path = Path(output_dir)
            return (path / "master_analysis_results.xlsx").exists() or (path / "master_analysis_results.pkl").exists()
        except Exception:
            return False
    
    def _enrich_project(self, project: Project) -> Project:
        """Add computed fields to project.
        
        Computes:
        - audio_file_count: Sum of file_count from all sites
        - has_results: Whether master results file exists
        - site_count: Number of sampling sites for this project
        """
        # Get site statistics (count and total files)
        site_count, total_files = self._get_sites_stats(project.project_dir)
        
        project.site_count = site_count
        project.audio_file_count = total_files
        project.has_results = self._check_has_results(project.output_dir)
        
        return project
    
    def _get_sites_stats(self, project_dir: str) -> tuple:
        """Get site statistics: (site_count, total_file_count).
        
        Reads sites.json and sums up file_count from all sites.
        """
        try:
            sites_file = Path(project_dir) / "sites.json"
            if sites_file.exists():
                import json
                data = json.loads(sites_file.read_text(encoding='utf-8'))
                if isinstance(data, dict):
                    site_count = len(data)
                    total_files = sum(
                        site.get('file_count', 0) 
                        for site in data.values() 
                        if isinstance(site, dict)
                    )
                    return site_count, total_files
            return 0, 0
        except Exception as e:
            logger.debug(f"Could not get sites stats for {project_dir}: {e}")
            return 0, 0
    
    # =========================================================================
    # Public CRUD Methods
    # =========================================================================
    
    def create(self, data: ProjectCreate) -> Project:
        """
        Create a new project.
        """
        # Check for duplicate projects by name or path
        for existing in self._cache.values():
            if existing.name == data.name:
                raise ValueError(f"Project with name '{data.name}' already exists")
            if existing.project_dir == data.project_dir:
                raise ValueError(f"Project already exists at path: {data.project_dir}")
        
        now = datetime.now().isoformat()
        
        # Resolve output_dir: default to project_dir/outputs if not provided
        output_dir = data.output_dir or str(Path(data.project_dir) / "outputs")
        
        # Initialize config with site-locked paths
        # If no audio_dir, use None in config as well
        config = data.config or self._get_initial_default_config(data.audio_dir, output_dir, data.project_dir)
        
        project = Project(
            id=self._generate_id(),
            name=data.name,
            project_dir=data.project_dir,
            audio_dir=data.audio_dir,
            output_dir=output_dir,
            audio_sources=[data.audio_dir] if data.audio_dir else [],
            config=config,
            preset_base=data.preset_base,
            created_at=now,
            updated_at=now
        )
        
        # Create Project Root Directory
        root_path = Path(project.project_dir)
        root_path.mkdir(parents=True, exist_ok=True)
        
        # Create Output (Results) Directory
        output_path = Path(project.output_dir)
        output_path.mkdir(parents=True, exist_ok=True)
        
        # Checkpoints should ONLY be created at site level when analysis runs
        # NOT at project creation time
        
        # Copy presets to PROJECT ROOT
        self._copy_presets_to_project(root_path)
        
        # Save to disk and cache (this also saves the manifest via _save_project)
        self._save_project(project)
        self._cache[project.id] = project
        
        return self._enrich_project(project)

    def _get_initial_default_config(self, audio_dir: Optional[str], output_dir: str, project_dir: str) -> Dict[str, Any]:
        """Generate a default config locked to the project's paths."""
        try:
            from tethys_system.utils.config import ConfigBuilder
            builder = ConfigBuilder()
            config = builder.get_config_dict()
        except ImportError:
            config = {
                "input": {"audio_dir": audio_dir or "", "file_extension": ".wav"},
                "global": {
                    "device": "cpu", 
                    "batch_size": 2, 
                    "batch_output_format": "pkl",
                    "denoising": {"enabled": False}
                },
                "analyzer": {"acoustic": {"enabled": True}}
            }
        
        # Force site-locked paths
        config["input"]["audio_dir"] = audio_dir or ""
        
        # Checkpoints are managed at SITE level, not project level
        # Each site will have its own checkpoint in its output directory
        # These paths will be set when running analysis on specific sites
        out_path = Path(output_dir)
        # Set default placeholders (will be overridden by site-specific paths)
        config["global"]["checkpoint_path"] = ""
        config["global"]["failed_files_checkpoint"] = ""
        
        return config

    def add_audio_source(self, project_id: str, path: str) -> Optional[Project]:
        """Add a new audio source to the project."""
        project = self.get(project_id)
        if not project:
            return None
            
        if path not in project.audio_sources:
            project.audio_sources.append(path)
            project.updated_at = datetime.now().isoformat()
            self._save_project(project)
            
        return self._enrich_project(project)

    def remove_audio_source(self, project_id: str, path: str) -> Optional[Project]:
        """Remove an audio source from the project."""
        project = self.get(project_id)
        if not project:
            return None
            
        if path in project.audio_sources:
            project.audio_sources.remove(path)
            project.updated_at = datetime.now().isoformat()
            self._save_project(project)
            
        return self._enrich_project(project)

    def _initialize_checkpoints(self, output_path: Path) -> None:
        """Create empty checkpoint files in the output directory."""
        try:
            from tethys_system.utils.checkpoint import CheckpointManager
            
            checkpoint_file = output_path / "tethys_checkpoint.json"
            failed_file = output_path / "tethys_failed_files.json"
            
            if not checkpoint_file.exists():
                CheckpointManager(checkpoint_file=checkpoint_file)
            if not failed_file.exists():
                CheckpointManager(checkpoint_file=failed_file)
        except Exception as e:
            logger.warning(f"Failed to initialize checkpoints: {e}")
    
    def _copy_presets_to_project(self, project_path: Path) -> None:
        """Copy all preset config files to project's presets folder."""
        import shutil
        
        # Source: repo's defaultconfig
        repo_root = Path(__file__).parent.parent.parent
        presets_source = repo_root / "defaultconfig"
        
        if not presets_source.exists():
            presets_source = repo_root / "tethys_system" / "defaultconfig"
        
        if not presets_source.exists():
            logger.warning(f"Preset source not found")
            return
        
        # Destination: project's presets folder
        presets_dest = project_path / "presets"
        presets_dest.mkdir(parents=True, exist_ok=True)
        
        try:
            for config_file in presets_source.glob("*"):
                if config_file.is_file() and config_file.suffix in (".yaml", ".yml", ".json"):
                    dest_file = presets_dest / config_file.name
                    shutil.copy2(config_file, dest_file)
                elif config_file.is_dir():
                    dest_dir = presets_dest / config_file.name
                    if dest_dir.exists():
                        shutil.rmtree(dest_dir)
                    shutil.copytree(config_file, dest_dir)
            
            logger.info(f"Presets copied to: {presets_dest}")
        except Exception as e:
            logger.warning(f"Failed to copy presets: {e}")
    
    def get(self, project_id: str) -> Optional[Project]:
        """Get a project by ID."""
        self._refresh_cache_if_needed()
        project = self._cache.get(project_id)
        if project:
            logger.debug(f"[ProjectService] Found project {project_id}: {project.project_dir}")
            return self._enrich_project(project)
        logger.debug(f"[ProjectService] Project {project_id} not found in cache. Available: {list(self._cache.keys())}")
        return None
    
    def list_all(self) -> List[ProjectSummary]:
        """List all projects as summaries."""
        summaries = []
        for project in self._cache.values():
            enriched = self._enrich_project(project)
            summaries.append(ProjectSummary(
                id=enriched.id,
                name=enriched.name,
                project_dir=enriched.project_dir,
                audio_dir=enriched.audio_dir,
                output_dir=enriched.output_dir,
                audio_sources=enriched.audio_sources,
                preset_base=enriched.preset_base,
                created_at=enriched.created_at,
                updated_at=enriched.updated_at,
                audio_file_count=enriched.audio_file_count,
                has_results=enriched.has_results,
                site_count=enriched.site_count
            ))
        summaries.sort(key=lambda p: p.updated_at, reverse=True)
        return summaries
    
    def update(self, project_id: str, data: ProjectUpdate) -> Optional[Project]:
        """Update a project."""
        project = self._cache.get(project_id)
        if not project:
            return None
        
        # Apply updates
        update_data = data.model_dump(exclude_unset=True)
        for key, value in update_data.items():
            if value is not None:
                setattr(project, key, value)
        
        project.updated_at = datetime.now().isoformat()
        
        # If output_dir changed, update the checkpoint paths in config
        if "output_dir" in update_data and project.config:
            new_output_dir = Path(project.output_dir)
            if "global" in project.config:
                project.config["global"]["checkpoint_path"] = str(new_output_dir / "tethys_checkpoint.json")
                project.config["global"]["failed_files_checkpoint"] = str(new_output_dir / "tethys_failed_files.json")
                # Also ensure checkpoints exist in the new location
                new_output_dir.mkdir(parents=True, exist_ok=True)
                self._initialize_checkpoints(new_output_dir)

        # Save to disk
        self._save_project(project)
        
        return self._enrich_project(project)
    
    def delete(self, project_id: str, delete_files: bool = False) -> bool:
        """
        Delete a project.
        
        Args:
            project_id: The project ID to delete
            delete_files: If True, delete the entire project folder and all its contents.
                         If False, only remove the project from the registry (index file).
        
        Returns:
            True if deletion was successful, False otherwise.
        """
        if project_id not in self._cache:
            return False
        
        project = self._cache[project_id]
        
        # If user wants to delete all project files
        if delete_files and project.project_dir:
            import shutil
            try:
                project_path = Path(project.project_dir)
                if project_path.exists() and project_path.is_dir():
                    # Safety check: make sure it's not a system directory
                    project_path_str = str(project_path.resolve()).lower()
                    protected_paths = ['c:\\', 'c:\\windows', 'c:\\users', 'c:\\program files', 
                                       '/', '/home', '/usr', '/etc', '/var', '/root']
                    
                    is_protected = any(project_path_str == p or project_path_str.rstrip('\\') == p 
                                      for p in protected_paths)
                    
                    if is_protected:
                        logger.error(f"Refusing to delete protected system path: {project_path}")
                    else:
                        shutil.rmtree(project_path)
                        logger.info(f"Deleted project folder: {project_path}")
            except Exception as e:
                logger.warning(f"Failed to delete project folder: {e}")

        # Always delete the index file from registry
        self._delete_project_file(project_id)
        del self._cache[project_id]
        return True

    def import_project(self, project_dir: str) -> Project:
        """
        Import an existing project from a directory containing a manifest.
        """
        dir_path = Path(project_dir)
        manifest_path = dir_path / "tethys_project.json"
        
        if not manifest_path.exists():
            raise FileNotFoundError(f"No tethys_project.json found in {project_dir}")
        
        with open(manifest_path, "r", encoding="utf-8") as f:
            data = json.load(f)
            
        # Check if project already exists by name or path to avoid duplicates
        for existing in self._cache.values():
            if existing.project_dir == project_dir:
                return self._enrich_project(existing)
        
        # Create a new registration (central index) for this project
        # We might want to keep the old ID or generate a new one if it's a conflict
        project = Project(**data)
        
        # Ensure the paths in the manifest are updated to the current import location if they were relative or moved
        # (For now we assume absolute paths or same location)
        project.project_dir = str(dir_path)
        
        # Update timestamp
        project.updated_at = datetime.now().isoformat()
        
        self._save_project(project)
        self._cache[project.id] = project
        return self._enrich_project(project)
    
    # =========================================================================
    # Config Management
    # =========================================================================
    
    def save_config(self, project_id: str, config: Dict[str, Any]) -> Optional[Project]:
        """Save config to project and optionally to project folder."""
        project = self._cache.get(project_id)
        if not project:
            return None
        
        project.config = config
        project.updated_at = datetime.now().isoformat()
        self._save_project(project)
        
        # Also save config to output directory for reproducibility
        try:
            # Resolve output_dir (may be relative to project_dir)
            output_dir = project.output_dir
            if not Path(output_dir).is_absolute() and project.project_dir:
                output_dir = str(Path(project.project_dir) / output_dir)
            
            output_path = Path(output_dir)
            output_path.mkdir(parents=True, exist_ok=True)
            config_file = output_path / "tethys_config.json"
            with open(config_file, "w", encoding="utf-8") as f:
                json.dump(config, f, indent=2, ensure_ascii=False)
            logger.info(f"Saved config to {config_file}")
        except Exception as e:
            logger.warning(f"Failed to save config to output dir: {e}")
        
        return self._enrich_project(project)
    
    def export_config(self, project_id: str, export_path: str) -> bool:
        """Export project config to a custom path."""
        project = self._cache.get(project_id)
        if not project:
            return False
        
        try:
            with open(export_path, "w", encoding="utf-8") as f:
                json.dump(project.config, f, indent=2, ensure_ascii=False)
            return True
        except Exception as e:
            logger.error(f"Failed to export config: {e}")
            return False
    
    # =========================================================================
    # Validation Helpers
    # =========================================================================
    
    def validate_paths(self, audio_dir: str, output_dir: str) -> Dict[str, Any]:
        """Validate audio and output directories."""
        result = {
            "audio_dir_valid": False,
            "audio_dir_exists": False,
            "audio_dir_readable": False,
            "audio_file_count": 0,
            "output_dir_valid": False,
            "output_dir_writable": False,
            "errors": []
        }
        
        # Check audio directory
        audio_path = Path(audio_dir)
        if audio_path.exists():
            result["audio_dir_exists"] = True
            if audio_path.is_dir():
                try:
                    list(audio_path.iterdir())
                    result["audio_dir_readable"] = True
                    result["audio_file_count"] = self._count_audio_files(audio_dir)
                    result["audio_dir_valid"] = result["audio_file_count"] > 0
                    if not result["audio_dir_valid"]:
                        result["errors"].append("No audio files found in directory")
                except PermissionError:
                    result["errors"].append("Cannot read audio directory (permission denied)")
            else:
                result["errors"].append("Audio path is not a directory")
        else:
            result["errors"].append("Audio directory does not exist")
        
        # Check output directory
        output_path = Path(output_dir)
        try:
            output_path.mkdir(parents=True, exist_ok=True)
            # Test write access
            test_file = output_path / ".tethys_write_test"
            test_file.write_text("test")
            test_file.unlink()
            result["output_dir_valid"] = True
            result["output_dir_writable"] = True
        except PermissionError:
            result["errors"].append("Cannot write to output directory (permission denied)")
        except Exception as e:
            result["errors"].append(f"Output directory error: {str(e)}")
        
        return result


# Global service instance
project_service = ProjectService()
