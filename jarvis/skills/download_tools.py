"""
Download tools — download files, check progress, manage transfers.

All free — uses Python stdlib + requests/httpx.
"""

import os
import subprocess
import time
from pathlib import Path
from typing import Optional
from urllib.parse import urlparse, unquote


def download_file(
    url: str,
    output_path: Optional[str] = None,
    filename: Optional[str] = None,
) -> str:
    """Download a file from a URL. Use for datasets, models, documents, images, etc.

    Args:
        url: The download URL
        output_path: Directory to save to (default: ~/Downloads)
        filename: Custom filename (default: derived from URL)

    Returns:
        Confirmation with path and size.
    """
    if not url:
        return "Error: No URL provided."

    try:
        import requests
    except ImportError:
        # Fallback to urllib
        try:
            from urllib.request import urlretrieve
            dest = _resolve_dest(url, output_path, filename)
            dest.parent.mkdir(parents=True, exist_ok=True)
            urlretrieve(url, str(dest))
            size = dest.stat().st_size
            return f"Downloaded: {dest} ({_format_size(size)})"
        except Exception as e:
            return f"Error downloading: {e}"

    try:
        dest = _resolve_dest(url, output_path, filename)
        dest.parent.mkdir(parents=True, exist_ok=True)

        response = requests.get(url, stream=True, timeout=300)
        response.raise_for_status()

        total = int(response.headers.get("content-length", 0))
        downloaded = 0
        start = time.time()

        with open(dest, "wb") as f:
            for chunk in response.iter_content(chunk_size=8192):
                f.write(chunk)
                downloaded += len(chunk)

        elapsed = time.time() - start
        speed = (downloaded / (1024 * 1024)) / elapsed if elapsed > 0 else 0

        return (
            f"Downloaded: {dest}\n"
            f"Size: {_format_size(downloaded)}\n"
            f"Time: {elapsed:.1f}s ({speed:.1f} MB/s)"
        )

    except requests.HTTPError as e:
        return f"HTTP error: {e}"
    except requests.ConnectionError:
        return f"Connection failed: could not reach {url}"
    except Exception as e:
        return f"Error downloading: {e}"


def _resolve_dest(url: str, output_path: Optional[str], filename: Optional[str]) -> Path:
    """Resolve download destination path."""
    if filename:
        name = filename
    else:
        parsed = urlparse(url)
        name = unquote(Path(parsed.path).name) or "download"

    if output_path:
        dest = Path(output_path).expanduser().resolve()
        if dest.is_dir() or dest.suffix == "":
            dest = dest / name
    else:
        dest = Path.home() / "Downloads" / name

    return dest


def _format_size(size_bytes: int) -> str:
    """Format bytes into human-readable size."""
    if size_bytes < 1024:
        return f"{size_bytes} B"
    elif size_bytes < 1024 * 1024:
        return f"{size_bytes / 1024:.1f} KB"
    elif size_bytes < 1024 * 1024 * 1024:
        return f"{size_bytes / (1024*1024):.1f} MB"
    else:
        return f"{size_bytes / (1024*1024*1024):.1f} GB"


# =============================================================================
# YOUTUBE / VIDEO DOWNLOAD
# =============================================================================

def download_video(
    url: str,
    output_path: Optional[str] = None,
    quality: str = "best",
) -> str:
    """Download a video from YouTube or other supported sites via yt-dlp.

    Requires yt-dlp: pip install yt-dlp

    Args:
        url: Video URL (YouTube, Vimeo, etc.)
        output_path: Directory to save to (default: ~/Downloads)
        quality: 'best', '1080p', '720p', '480p', or 'audio' (audio only)

    Returns:
        Confirmation with path.
    """
    if not url:
        return "Error: No URL provided."

    try:
        import yt_dlp
    except ImportError:
        return "Error: yt-dlp not installed. Run: pip install yt-dlp"

    dest_dir = Path(output_path).expanduser().resolve() if output_path else Path.home() / "Downloads"
    dest_dir.mkdir(parents=True, exist_ok=True)

    out_template = str(dest_dir / "%(title)s.%(ext)s")

    ydl_opts = {
        "outtmpl": out_template,
        "quiet": True,
        "no_warnings": True,
    }

    if quality == "audio":
        ydl_opts["format"] = "bestaudio/best"
        ydl_opts["postprocessors"] = [{
            "key": "FFmpegExtractAudio",
            "preferredcodec": "mp3",
        }]
    elif quality == "best":
        ydl_opts["format"] = "bestvideo+bestaudio/best"
    else:
        # Specific resolution
        ydl_opts["format"] = f"bestvideo[height<={quality.rstrip('p')}]+bestaudio/best[height<={quality.rstrip('p')}]"

    try:
        with yt_dlp.YoutubeDL(ydl_opts) as ydl:
            info = ydl.extract_info(url, download=True)
            title = info.get("title", "video")
            return f"Downloaded: {title} to {dest_dir}"
    except Exception as e:
        return f"Error downloading video: {e}"


# =============================================================================
# APP LAUNCHER
# =============================================================================

def launch_app(app_name: str, file_path: Optional[str] = None) -> str:
    """Launch a desktop application.

    Use this to open Blender, Photoshop, VS Code, or any installed app.
    On Windows, uses 'start' command. On Mac, uses 'open -a'.

    Args:
        app_name: App name or path (e.g., 'blender', 'photoshop', 'chrome')
        file_path: Optional file to open with the app

    Returns:
        Confirmation or error with suggestions.
    """
    if not app_name:
        return "Error: No app name provided."

    import platform
    is_win = platform.system() == "Windows"

    # Common app name mappings for Windows
    win_app_map = {
        "blender": "blender",
        "photoshop": "photoshop",
        "illustrator": "illustrator",
        "premiere": "premiere pro",
        "after effects": "afterfx",
        "vs code": "code",
        "vscode": "code",
        "code": "code",
        "cursor": "cursor",
        "windsurf": "windsurf",
        "terminal": "wt",
        "cmd": "cmd",
        "powershell": "powershell",
        "notepad": "notepad",
        "calculator": "calc",
        "paint": "mspaint",
        "explorer": "explorer",
        "chrome": "chrome",
        "firefox": "firefox",
        "edge": "msedge",
        "spotify": "spotify",
        "discord": "discord",
        "slack": "slack",
        "obsidian": "obsidian",
        "notion": "notion",
        "figma": "figma",
        "postman": "postman",
        "docker": "docker desktop",
    }

    try:
        if is_win:
            cmd_app = win_app_map.get(app_name.lower(), app_name)
            if file_path:
                target = Path(file_path).expanduser().resolve()
                if target.exists():
                    subprocess.Popen(["start", "", str(target)], shell=True)
                    return f"Opening {target} with default app..."
                else:
                    return f"Error: File not found: {target}"
            else:
                subprocess.Popen(["start", "", cmd_app], shell=True)
                return f"Launching {app_name}..."
        else:
            if file_path:
                subprocess.Popen(["open", file_path])
                return f"Opening {file_path}..."
            else:
                subprocess.Popen(["open", "-a", app_name])
                return f"Launching {app_name}..."

    except FileNotFoundError:
        return (
            f"App '{app_name}' not found.\n"
            f"Known apps: {', '.join(sorted(win_app_map.keys())[:15])}...\n"
            f"Try the full path or check if it's installed."
        )
    except Exception as e:
        return f"Error launching {app_name}: {e}"
