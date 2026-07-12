"""
Tethys Site Migration Script

Migrates existing sites to project subfolder structure:
- Old: sites stored globally in ~/.tethys/tethys_sites.json
- New: sites stored in {project_dir}/sites/{site_name}/

Usage:
    python -m tethys_api.scripts.migrate_sites --project-id <id> --dry-run
    python -m tethys_api.scripts.migrate_sites --project-id <id> --execute
"""
import argparse
import json
import shutil
import sys
from datetime import datetime
from pathlib import Path
from typing import Dict, List, Optional, Any

# Paths
TETHYS_DIR = Path.home() / ".tethys"
SITES_FILE = TETHYS_DIR / "tethys_sites.json"
PROJECTS_DIR = TETHYS_DIR / "projects"


def load_sites() -> Dict[str, Any]:
    """Load existing sites from global storage."""
    if not SITES_FILE.exists():
        print(f"[INFO] No sites file found at {SITES_FILE}")
        return {}
    
    with open(SITES_FILE, 'r', encoding='utf-8') as f:
        return json.load(f)


def load_project(project_id: str) -> Optional[Dict[str, Any]]:
    """Load project data from index file."""
    project_file = PROJECTS_DIR / f"{project_id}.json"
    if not project_file.exists():
        return None
    
    with open(project_file, 'r', encoding='utf-8') as f:
        index_data = json.load(f)
    
    # Try to load manifest for full data
    project_dir = index_data.get('project_dir')
    if project_dir:
        manifest_path = Path(project_dir) / "tethys_project.json"
        if manifest_path.exists():
            with open(manifest_path, 'r', encoding='utf-8') as f:
                return json.load(f)
    
    return index_data


def migrate_site_to_project(
    site_data: Dict[str, Any],
    project_dir: str,
    dry_run: bool = True
) -> Dict[str, Any]:
    """
    Migrate a single site to project subfolder structure.
    
    Creates:
    - {project_dir}/sites/{site_name}/
    - {project_dir}/sites/{site_name}/outputs/
    - {project_dir}/sites/{site_name}/outputs/tethys_checkpoint.json (v2)
    
    Returns updated site data with new paths.
    """
    site_name = site_data.get('name', 'unknown')
    site_id = site_data.get('id', 'unknown')
    
    # Create safe directory name
    safe_name = site_name.replace(' ', '_').replace('/', '_').replace('\\', '_')
    
    # New paths
    project_path = Path(project_dir)
    site_path = project_path / "sites" / safe_name
    outputs_path = site_path / "outputs"
    
    # Relative paths for storage
    site_dir_rel = f"sites/{safe_name}"
    output_dir_rel = f"sites/{safe_name}/outputs"
    
    print(f"\n[SITE] {site_name} (id: {site_id})")
    print(f"  New site_dir: {site_dir_rel}")
    print(f"  New output_dir: {output_dir_rel}")
    
    if not dry_run:
        # Create directories
        site_path.mkdir(parents=True, exist_ok=True)
        outputs_path.mkdir(parents=True, exist_ok=True)
        print(f"  [OK] Created directories")
        
        # Migrate existing output files if they exist
        old_output_dir = site_data.get('output_dir')
        if old_output_dir and Path(old_output_dir).exists():
            old_path = Path(old_output_dir)
            files_migrated = 0
            for item in old_path.iterdir():
                dest = outputs_path / item.name
                if item.is_file():
                    shutil.copy2(item, dest)
                    files_migrated += 1
                elif item.is_dir():
                    shutil.copytree(item, dest, dirs_exist_ok=True)
                    files_migrated += 1
            print(f"  [OK] Migrated {files_migrated} items from old output dir")
        
        # Create v2 checkpoint if not exists
        checkpoint_file = outputs_path / "tethys_checkpoint.json"
        if not checkpoint_file.exists():
            checkpoint_data = {
                "version": 2,
                "site_name": site_name,
                "site_id": site_id,
                "project_id": None,  # Will be set when saved
                "migrated_at": datetime.now().isoformat(),
                "processed_files": [],
                "batch_state": {
                    "last_batch_num": -1,
                    "batch_files": {},
                    "completed_batches": []
                }
            }
            with open(checkpoint_file, 'w', encoding='utf-8') as f:
                json.dump(checkpoint_data, f, indent=2)
            print(f"  [OK] Created v2 checkpoint")
    else:
        print(f"  [DRY-RUN] Would create directories and migrate files")
    
    # Return updated site data
    updated = dict(site_data)
    updated['site_dir'] = site_dir_rel
    updated['output_dir'] = output_dir_rel
    updated['updated_at'] = datetime.now().isoformat()
    
    return updated


def migrate_sites_to_project(
    project_id: str,
    site_ids: Optional[List[str]] = None,
    dry_run: bool = True
) -> Dict[str, Any]:
    """
    Migrate sites to a project's subfolder structure.
    
    Args:
        project_id: Target project ID
        site_ids: Specific site IDs to migrate (None = all)
        dry_run: If True, only print what would be done
    
    Returns:
        Migration report
    """
    print(f"\n{'='*60}")
    print(f"Tethys Site Migration Tool")
    print(f"{'='*60}")
    print(f"Mode: {'DRY RUN' if dry_run else 'EXECUTE'}")
    print(f"Target Project: {project_id}")
    
    # Load project
    project = load_project(project_id)
    if not project:
        print(f"\n[ERROR] Project not found: {project_id}")
        return {"error": f"Project not found: {project_id}"}
    
    project_dir = project.get('project_dir')
    project_name = project.get('name', 'Unknown')
    print(f"Project Name: {project_name}")
    print(f"Project Dir: {project_dir}")
    
    if not project_dir or not Path(project_dir).exists():
        print(f"\n[ERROR] Project directory does not exist: {project_dir}")
        return {"error": f"Project directory does not exist: {project_dir}"}
    
    # Load sites
    all_sites = load_sites()
    print(f"\nFound {len(all_sites)} total sites")
    
    # Filter sites to migrate
    if site_ids:
        sites_to_migrate = {k: v for k, v in all_sites.items() if k in site_ids}
    else:
        # Migrate all sites that don't have project_id or match this project
        sites_to_migrate = {
            k: v for k, v in all_sites.items()
            if not v.get('project_id') or v.get('project_id') == project_id
        }
    
    print(f"Sites to migrate: {len(sites_to_migrate)}")
    
    if not sites_to_migrate:
        print("\n[INFO] No sites to migrate")
        return {"migrated": 0, "sites": []}
    
    # Migrate each site
    migrated_sites = []
    for site_id, site_data in sites_to_migrate.items():
        try:
            updated = migrate_site_to_project(site_data, project_dir, dry_run)
            updated['project_id'] = project_id
            migrated_sites.append(updated)
            
            if not dry_run:
                all_sites[site_id] = updated
        except Exception as e:
            print(f"  [ERROR] Failed to migrate: {e}")
    
    # Save updated sites
    if not dry_run and migrated_sites:
        with open(SITES_FILE, 'w', encoding='utf-8') as f:
            # Convert datetime objects for JSON serialization
            for site_id in all_sites:
                for key, value in all_sites[site_id].items():
                    if hasattr(value, 'isoformat'):
                        all_sites[site_id][key] = value.isoformat()
            json.dump(all_sites, f, indent=2, ensure_ascii=False)
        print(f"\n[OK] Saved {len(migrated_sites)} migrated sites to {SITES_FILE}")
    
    print(f"\n{'='*60}")
    print(f"Migration {'would complete' if dry_run else 'completed'}: {len(migrated_sites)} sites")
    print(f"{'='*60}")
    
    return {
        "migrated": len(migrated_sites),
        "sites": [{"id": s.get('id'), "name": s.get('name')} for s in migrated_sites],
        "dry_run": dry_run
    }


def list_projects():
    """List all available projects."""
    print("\nAvailable Projects:")
    print("-" * 40)
    
    if not PROJECTS_DIR.exists():
        print("No projects found")
        return
    
    for project_file in PROJECTS_DIR.glob("*.json"):
        try:
            with open(project_file, 'r', encoding='utf-8') as f:
                data = json.load(f)
            print(f"  {data.get('id', 'unknown')}: {data.get('name', 'Unnamed')}")
        except Exception:
            continue


def main():
    parser = argparse.ArgumentParser(
        description="Migrate Tethys sites to project subfolder structure"
    )
    parser.add_argument(
        "--project-id",
        help="Target project ID for migration"
    )
    parser.add_argument(
        "--site-ids",
        nargs="+",
        help="Specific site IDs to migrate (default: all unassigned)"
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Show what would be done without making changes"
    )
    parser.add_argument(
        "--execute",
        action="store_true",
        help="Actually perform the migration"
    )
    parser.add_argument(
        "--list-projects",
        action="store_true",
        help="List available projects"
    )
    
    args = parser.parse_args()
    
    if args.list_projects:
        list_projects()
        return
    
    if not args.project_id:
        print("Error: --project-id is required")
        print("Use --list-projects to see available projects")
        sys.exit(1)
    
    if not args.dry_run and not args.execute:
        print("Error: Must specify either --dry-run or --execute")
        sys.exit(1)
    
    dry_run = not args.execute
    
    result = migrate_sites_to_project(
        project_id=args.project_id,
        site_ids=args.site_ids,
        dry_run=dry_run
    )
    
    if "error" in result:
        sys.exit(1)


if __name__ == "__main__":
    main()
