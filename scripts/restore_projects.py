"""
Project Recovery Script

Restores project registry by scanning for tethys_project.json files
and re-registering them to the central index (~/.tethys/projects/).

Usage:
    python scripts/restore_projects.py
"""
import json
import shutil
from pathlib import Path
import sys

# Central index location
PROJECTS_DIR = Path.home() / ".tethys" / "projects"


def find_project_manifests(search_path: Path = Path("C:\\")) -> list[Path]:
    """Find all tethys_project.json files."""
    print(f"[INFO] Searching for project manifests in {search_path}...")
    manifests = []

    # Search common project locations
    search_paths = [
        Path("C:/TethysProjects"),
        Path.home() / "TethysProjects",
        Path.home() / "Documents" / "TethysProjects",
        Path.home() / "Projects",
    ]

    for base_path in search_paths:
        if base_path.exists():
            print(f"[INFO] Scanning {base_path}...")
            for manifest_file in base_path.rglob("tethys_project.json"):
                manifests.append(manifest_file)
                print(f"  Found: {manifest_file.parent}")

    return manifests


def register_project(manifest_path: Path) -> bool:
    """Register a project to the central index."""
    try:
        # Read manifest
        with open(manifest_path, "r", encoding="utf-8") as f:
            project_data = json.load(f)

        project_id = project_data.get("id")
        project_name = project_data.get("name", "Unknown")

        if not project_id:
            print(f"[WARN] Skipping {manifest_path}: missing project ID")
            return False

        # Create central index directory
        PROJECTS_DIR.mkdir(parents=True, exist_ok=True)

        # Copy project file to central index
        project_file = PROJECTS_DIR / f"{project_id}.json"
        with open(project_file, "w", encoding="utf-8") as f:
            json.dump(project_data, f, indent=2, ensure_ascii=False)

        print(f"[OK] Registered project: {project_name} ({project_id})")
        return True

    except Exception as e:
        print(f"[ERROR] Failed to register {manifest_path}: {e}")
        return False


def main():
    print("=" * 70)
    print("TETHYS PROJECT RECOVERY")
    print("=" * 70)
    print()

    # Find all project manifests
    manifests = find_project_manifests()

    if not manifests:
        print("[WARN] No project manifests found!")
        print()
        print("You can manually specify a project directory to scan:")
        path_input = input("Enter path (or press Enter to exit): ").strip()
        if path_input:
            scan_path = Path(path_input)
            if scan_path.exists():
                manifests = list(scan_path.rglob("tethys_project.json"))

    if not manifests:
        print("[INFO] No projects to restore.")
        return 0

    print()
    print(f"[INFO] Found {len(manifests)} project(s)")
    print()

    # Register each project
    success_count = 0
    for manifest in manifests:
        if register_project(manifest):
            success_count += 1

    print()
    print("=" * 70)
    print(f"[DONE] Restored {success_count}/{len(manifests)} project(s)")
    print(f"[INFO] Central index: {PROJECTS_DIR}")
    print("=" * 70)

    # List registered projects
    print()
    print("[INFO] Registered projects:")
    for project_file in PROJECTS_DIR.glob("*.json"):
        with open(project_file, "r", encoding="utf-8") as f:
            data = json.load(f)
        print(f"  - {data.get('name', 'Unknown')} ({data.get('id')})")

    return 0


if __name__ == "__main__":
    sys.exit(main())
