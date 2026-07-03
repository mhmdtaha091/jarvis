"""
Desktop control tools — open browsers, launch editors, manage system interactions.

Windows-first with cross-platform fallbacks.
"""

import os
import subprocess
import platform
import shutil
from pathlib import Path
from typing import Optional

IS_WINDOWS = platform.system() == "Windows"


def open_browser(url: str, browser: Optional[str] = None) -> str:
    """Open a URL in the system web browser.

    Use this to open web apps, dashboards, or any URL the user wants to see.
    Examples: ComfyUI UI (http://127.0.0.1:8188), localhost servers, documentation.

    Args:
        url: The URL to open (e.g., http://127.0.0.1:8188 or github.com)
        browser: Specific browser name (optional): 'chrome', 'firefox', 'edge', 'brave'

    Returns:
        Confirmation string or error.
    """
    if not url:
        return "Error: No URL provided."

    # Normalize URL — add http:// if no scheme
    if not url.startswith(("http://", "https://", "file://")):
        url = "http://" + url

    try:
        if IS_WINDOWS:
            if browser:
                browser_map = {
                    "chrome": "chrome",
                    "firefox": "firefox",
                    "edge": "msedge",
                    "brave": "brave",
                }
                exe = browser_map.get(browser.lower(), browser)
                subprocess.Popen([exe, url], shell=True)
            else:
                os.startfile(url)
        else:
            import webbrowser
            if browser:
                browser_obj = webbrowser.get(browser)
                browser_obj.open(url)
            else:
                webbrowser.open(url)

        return f"Opened {url} in {'default browser' if not browser else browser}."
    except Exception as e:
        return f"Error opening browser: {e}"


def open_in_editor(path: str, editor: str = "code") -> str:
    """Open a file or directory in a code editor (VS Code by default).

    Use this when the user wants to open a project in their editor.

    Args:
        path: File or directory path to open
        editor: Editor command (default: 'code' for VS Code).
                Other options: 'cursor', 'windsurf', 'subl', 'idea'

    Returns:
        Confirmation or error.
    """
    if not path:
        return "Error: No path provided."

    target = Path(path).expanduser().resolve()
    if not target.exists():
        return f"Error: Path does not exist: {target}"

    try:
        if IS_WINDOWS:
            subprocess.Popen([editor, str(target)], shell=True)
        else:
            subprocess.Popen([editor, str(target)])
        return f"Opened {target} in {editor}."
    except FileNotFoundError:
        return f"Error: Editor '{editor}' not found. Is it installed and in PATH?"
    except Exception as e:
        return f"Error opening editor: {e}"


def get_system_info() -> str:
    """Get current system information: OS, Python version, disk space.

    Use this to check the user's system state.

    Returns:
        Formatted system info string.
    """
    system = platform.system()
    release = platform.release()
    machine = platform.machine()

    lines = [
        f"System: {system} {release} ({machine})",
        f"Python: {platform.python_version()}",
    ]

    # Disk space for current drive
    try:
        cwd = Path.cwd()
        usage = shutil.disk_usage(str(cwd))
        free_gb = usage.free / (1024**3)
        total_gb = usage.total / (1024**3)
        lines.append(f"Disk: {free_gb:.1f} GB free / {total_gb:.1f} GB total")
    except Exception:
        pass

    return "\n".join(lines)
