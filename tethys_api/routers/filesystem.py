"""
Filesystem API Router

Provides file system utilities for development mode.
In production with Tauri, these would be handled by native APIs.
"""
from __future__ import annotations

from pathlib import Path
from typing import Dict, Any, List, Optional
import threading

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel

router = APIRouter()


class BrowseFolderRequest(BaseModel):
    """Request to open native folder picker."""
    initial_path: Optional[str] = None
    title: str = "Select Folder"


@router.post("/browse-folder")
async def browse_folder(request: BrowseFolderRequest) -> Dict[str, Any]:
    """
    Open a native folder picker dialog.
    
    Uses tkinter for Windows folder selection dialog.
    Returns the selected folder path or None if cancelled.
    """
    import tkinter as tk
    from tkinter import filedialog
    
    selected_path = [None]  # Use list to allow modification in thread
    
    def show_dialog():
        # Create hidden root window
        root = tk.Tk()
        root.withdraw()
        root.attributes('-topmost', True)  # Bring dialog to front
        
        initial_dir = None
        if request.initial_path:
            path = Path(request.initial_path)
            if path.exists() and path.is_dir():
                initial_dir = str(path)
            elif path.parent.exists():
                initial_dir = str(path.parent)
        
        # Open folder dialog
        folder_path = filedialog.askdirectory(
            title=request.title,
            initialdir=initial_dir
        )
        
        root.destroy()
        if folder_path:
            selected_path[0] = folder_path
    
    # Run dialog in thread to avoid blocking
    dialog_thread = threading.Thread(target=show_dialog)
    dialog_thread.start()
    dialog_thread.join(timeout=120)  # 2 minute timeout
    
    if selected_path[0]:
        return {
            "selected": True,
            "path": selected_path[0]
        }
    else:
        return {
            "selected": False,
            "path": None
        }


class PathValidationRequest(BaseModel):
    """Request to validate a file system path."""
    path: str


class DirectoryListRequest(BaseModel):
    """Request to list directory contents."""
    path: str
    extensions: List[str] = []  # Filter by extensions (e.g., [".wav", ".mp3"])
    recursive: bool = False


class DirectoryListResponse(BaseModel):
    """Response containing directory contents."""
    path: str
    exists: bool
    is_directory: bool
    items: List[Dict[str, Any]]
    total_count: int


@router.post("/validate-path")
async def validate_path(request: PathValidationRequest) -> Dict[str, Any]:
    """
    Validate a file system path.
    
    Returns information about whether the path exists, is accessible,
    and what type it is (file/directory).
    """
    path = Path(request.path)
    
    result = {
        "path": request.path,
        "exists": path.exists(),
        "is_file": False,
        "is_directory": False,
        "is_readable": False,
        "is_writable": False,
        "parent_exists": path.parent.exists() if not path.exists() else True
    }
    
    if path.exists():
        result["is_file"] = path.is_file()
        result["is_directory"] = path.is_dir()
        
        # Check read access
        try:
            if path.is_dir():
                list(path.iterdir())
            else:
                path.read_bytes()[:1]
            result["is_readable"] = True
        except (PermissionError, OSError):
            pass
        
        # Check write access
        try:
            if path.is_dir():
                test_file = path / ".tethys_access_test"
                test_file.write_text("test")
                test_file.unlink()
                result["is_writable"] = True
            else:
                # For files, check parent directory
                test_file = path.parent / ".tethys_access_test"
                test_file.write_text("test")
                test_file.unlink()
                result["is_writable"] = True
        except (PermissionError, OSError):
            pass
    
    return result


@router.post("/list-dir", response_model=DirectoryListResponse)
async def list_directory(request: DirectoryListRequest) -> DirectoryListResponse:
    """
    List contents of a directory.
    
    Optionally filter by file extensions and search recursively.
    """
    path = Path(request.path)
    
    if not path.exists():
        return DirectoryListResponse(
            path=request.path,
            exists=False,
            is_directory=False,
            items=[],
            total_count=0
        )
    
    if not path.is_dir():
        return DirectoryListResponse(
            path=request.path,
            exists=True,
            is_directory=False,
            items=[],
            total_count=0
        )
    
    items = []
    try:
        if request.recursive:
            file_iter = path.rglob("*")
        else:
            file_iter = path.iterdir()
        
        for item in file_iter:
            # Filter by extension if specified
            if request.extensions and item.is_file():
                if item.suffix.lower() not in [e.lower() for e in request.extensions]:
                    continue
            
            try:
                stat = item.stat()
                items.append({
                    "name": item.name,
                    "path": str(item),
                    "is_file": item.is_file(),
                    "is_directory": item.is_dir(),
                    "size": stat.st_size if item.is_file() else None,
                    "modified": stat.st_mtime
                })
            except (PermissionError, OSError):
                continue
            
            # Limit to avoid overwhelming response
            if len(items) >= 1000:
                break
        
        # Sort: directories first, then by name
        items.sort(key=lambda x: (not x["is_directory"], x["name"].lower()))
        
    except PermissionError:
        raise HTTPException(status_code=403, detail="Permission denied")
    
    return DirectoryListResponse(
        path=request.path,
        exists=True,
        is_directory=True,
        items=items,
        total_count=len(items)
    )


@router.post("/list-audio-files")
async def list_audio_files(request: DirectoryListRequest) -> Dict[str, Any]:
    """
    List audio files in a directory.
    
    Convenience endpoint that pre-filters for common audio extensions.
    """
    audio_extensions = [".wav", ".mp3", ".flac", ".ogg", ".m4a", ".aac", ".wma"]
    
    # Override extensions
    request.extensions = audio_extensions
    request.recursive = True
    
    result = await list_directory(request)
    
    # Filter to only files
    audio_files = [item for item in result.items if item["is_file"]]
    
    # Calculate total size
    total_size = sum(f["size"] or 0 for f in audio_files)
    
    return {
        "path": request.path,
        "audio_files": audio_files,
        "count": len(audio_files),
        "total_size_bytes": total_size,
        "total_size_mb": round(total_size / (1024 * 1024), 2)
    }


@router.post("/create-dir")
async def create_directory(request: PathValidationRequest) -> Dict[str, Any]:
    """
    Create a directory (including parent directories).
    """
    path = Path(request.path)
    
    try:
        path.mkdir(parents=True, exist_ok=True)
        return {
            "path": str(path),
            "created": True,
            "message": f"Directory created: {path}"
        }
    except PermissionError:
        raise HTTPException(status_code=403, detail="Permission denied")
    except Exception as e:
        raise HTTPException(status_code=400, detail=str(e))


@router.post("/open-folder")
async def open_folder_in_explorer(request: PathValidationRequest) -> Dict[str, Any]:
    """
    Open a folder in the system file explorer.
    
    Works on Windows (explorer.exe), macOS (open), and Linux (xdg-open).
    If the path points to a file, opens the parent directory.
    """
    import os
    import subprocess
    import sys

    raw_path = (request.path or "").strip()
    if not raw_path:
        raise HTTPException(status_code=400, detail="Path is empty")

    target_path = Path(raw_path).expanduser()

    # If path exists and is a file, open its parent directory.
    if target_path.exists() and target_path.is_file():
        target_path = target_path.parent

    # Ensure directory exists for output-path workflows.
    if not target_path.exists():
        try:
            target_path.mkdir(parents=True, exist_ok=True)
        except Exception:
            parent_dir = target_path.parent
            if parent_dir.exists() and parent_dir.is_dir():
                target_path = parent_dir
            else:
                raise HTTPException(
                    status_code=404,
                    detail=f"Path does not exist and cannot be created: {request.path}",
                )

    if not target_path.is_dir():
        target_path = target_path.parent
    
    try:
        if sys.platform == 'win32':
            # Windows: os.startfile is the most reliable in desktop runtime.
            try:
                os.startfile(str(target_path))  # type: ignore[attr-defined]
            except Exception:
                explorer_exe = Path(os.environ.get("WINDIR", r"C:\Windows")) / "explorer.exe"
                if explorer_exe.exists():
                    subprocess.Popen([str(explorer_exe), str(target_path)])
                else:
                    subprocess.Popen(['explorer', str(target_path)])
        elif sys.platform == 'darwin':
            # macOS: use open command
            subprocess.Popen(['open', str(target_path)])
        else:
            # Linux: use xdg-open
            subprocess.Popen(['xdg-open', str(target_path)])
        
        return {
            "success": True,
            "path": str(target_path),
            "message": f"Opened folder: {target_path}"
        }
    except FileNotFoundError as e:
        raise HTTPException(status_code=500, detail=f"File explorer not found: {str(e)}")
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Failed to open folder: {str(e)}")

