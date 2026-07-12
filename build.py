"""
Tethys Desktop Build Script

One-click build script for creating a distributable Tethys Desktop package.
This script:
1. Builds the Vue frontend (npm run build)
2. Verifies required resources (icon, dist folder)
3. Reports build status

Usage:
    python build.py              # Build frontend
    python build.py --clean      # Clean dist before building
    python build.py --run        # Build and run launcher immediately
"""
import subprocess
import sys
import shutil
from pathlib import Path

# --- Paths ---
PROJECT_ROOT = Path(__file__).parent
APP_PATH = PROJECT_ROOT / "tethys_desktop" / "app"
DIST_PATH = APP_PATH / "dist"
RESOURCES_PATH = PROJECT_ROOT / "tethys_desktop" / "resources"
ICON_PATH = RESOURCES_PATH / "tethys_icon.ico"


def print_header(text: str):
    """Print a formatted header."""
    print(f"\n{'='*60}")
    print(f"  {text}")
    print(f"{'='*60}\n")


def check_prerequisites() -> bool:
    """Check that required tools and files exist."""
    print("[Check] Verifying prerequisites...")
    
    errors = []
    
    # Check npm
    try:
        result = subprocess.run(["npm", "--version"], capture_output=True, text=True, shell=True)
        if result.returncode != 0:
            errors.append("npm is not installed or not in PATH")
        else:
            print(f"  [OK] npm version: {result.stdout.strip()}")
    except FileNotFoundError:
        errors.append("npm is not installed or not in PATH")
    
    # Check app directory
    if not APP_PATH.exists():
        errors.append(f"App directory not found: {APP_PATH}")
    else:
        print(f"  [OK] App directory: {APP_PATH}")
    
    # Check package.json
    package_json = APP_PATH / "package.json"
    if not package_json.exists():
        errors.append(f"package.json not found: {package_json}")
    else:
        print(f"  [OK] package.json found")
    
    # Check icon
    if not ICON_PATH.exists():
        print(f"  [WARN] Icon not found: {ICON_PATH}")
        print(f"         Window icon will use default")
    else:
        print(f"  [OK] Icon file: {ICON_PATH}")
    
    if errors:
        print("\n[ERROR] Prerequisites check failed:")
        for err in errors:
            print(f"  - {err}")
        return False
    
    print("\n[OK] All prerequisites satisfied")
    return True


def clean_dist():
    """Remove existing dist folder."""
    if DIST_PATH.exists():
        print(f"[Clean] Removing {DIST_PATH}...")
        shutil.rmtree(DIST_PATH)
        print("[Clean] Done")
    else:
        print("[Clean] No existing dist folder to remove")


def build_frontend() -> bool:
    """Build the Vue frontend using npm."""
    print_header("Building Frontend")
    
    print(f"[Build] Running npm run build in {APP_PATH}...")
    print("[Build] This may take a moment...\n")
    
    result = subprocess.run(
        ["npm", "run", "build"],
        cwd=str(APP_PATH),
        shell=True,
        capture_output=False  # Show build output
    )
    
    if result.returncode != 0:
        print("\n[ERROR] Frontend build failed!")
        return False
    
    # Verify dist was created
    if not DIST_PATH.exists():
        print(f"\n[ERROR] Build completed but dist folder not found: {DIST_PATH}")
        return False
    
    # Count output files
    html_files = list(DIST_PATH.glob("*.html"))
    js_files = list(DIST_PATH.glob("assets/*.js"))
    css_files = list(DIST_PATH.glob("assets/*.css"))
    
    print(f"\n[Build] Output summary:")
    print(f"  - HTML files: {len(html_files)}")
    print(f"  - JS assets: {len(js_files)}")
    print(f"  - CSS assets: {len(css_files)}")
    print(f"  - Total size: {sum(f.stat().st_size for f in DIST_PATH.rglob('*') if f.is_file()) / 1024:.1f} KB")
    
    print("\n[OK] Frontend build successful!")
    return True


def print_summary():
    """Print final summary and next steps."""
    print_header("Build Complete")
    
    print("Your Tethys Desktop is ready to run!")
    print()
    print("To launch the application:")
    print(f"  python launcher.py")
    print()
    print("To rebuild after code changes:")
    print(f"  python build.py")
    print()
    print("For development mode (live reload):")
    print(f"  python launcher.py --dev")


def main():
    import argparse
    
    parser = argparse.ArgumentParser(description="Tethys Desktop Build Script")
    parser.add_argument("--clean", action="store_true", help="Clean dist folder before building")
    parser.add_argument("--run", action="store_true", help="Run launcher after successful build")
    args = parser.parse_args()
    
    print_header("Tethys Desktop Build Script")
    
    # 1. Check prerequisites
    if not check_prerequisites():
        sys.exit(1)
    
    # 2. Clean if requested
    if args.clean:
        clean_dist()
    
    # 3. Build frontend
    if not build_frontend():
        sys.exit(1)
    
    # 4. Print summary
    print_summary()
    
    # 5. Run launcher if requested
    if args.run:
        print_header("Launching Application")
        subprocess.run([sys.executable, str(PROJECT_ROOT / "launcher.py")])


if __name__ == "__main__":
    main()
