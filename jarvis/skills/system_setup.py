"""
System integration — auto-start on boot, wake word config, Antigravity IDE orchestration.

All free — Windows Task Scheduler / Startup folder for auto-start.
"""

import os
import subprocess
import platform
import sys
from pathlib import Path
from typing import Optional

IS_WINDOWS = platform.system() == "Windows"


# =============================================================================
# AUTO-START ON BOOT
# =============================================================================

def setup_autostart(enable: bool = True) -> str:
    """Configure Jarvis to start automatically when you turn on your machine.

    On Windows: creates a startup batch script in the Startup folder.
    On Mac: creates a LaunchAgent plist.
    On Linux: creates a systemd user service.

    Args:
        enable: True to enable auto-start, False to disable

    Returns:
        Confirmation with what was configured.
    """
    if IS_WINDOWS:
        return _setup_autostart_windows(enable)
    elif platform.system() == "Darwin":
        return _setup_autostart_mac(enable)
    else:
        return _setup_autostart_linux(enable)


def _setup_autostart_windows(enable: bool) -> str:
    """Windows auto-start via Startup folder."""
    import winreg
    startup_folder = Path(os.getenv("APPDATA", "")) / "Microsoft" / "Windows" / "Start Menu" / "Programs" / "Startup"
    bat_file = startup_folder / "JarvisAssistant.bat"

    if not enable:
        if bat_file.exists():
            bat_file.unlink()
            return "Auto-start disabled. Jarvis will not start on boot."
        return "Auto-start was not enabled."

    startup_folder.mkdir(parents=True, exist_ok=True)

    # Find jarvis executable
    jarvis_cmd = "jarvis"
    try:
        result = subprocess.run(["where", "jarvis"], capture_output=True, text=True, timeout=5)
        if result.stdout.strip():
            jarvis_cmd = result.stdout.strip().split("\n")[0]
    except Exception:
        pass

    bat_content = f'''@echo off
cd /d "{Path.home() / 'Projects'}"
echo Starting Jarvis Assistant...
{jarvis_cmd} --dev
'''
    bat_file.write_text(bat_content)

    return (
        f"Auto-start enabled.\n\n"
        f"Jarvis will now start when you log in to Windows.\n"
        f"Startup script: {bat_file}\n\n"
        f"To disable: 'disable auto-start' or manually delete the .bat file."
    )


def _setup_autostart_mac(enable: bool) -> str:
    """Mac auto-start via LaunchAgent."""
    plist_dir = Path.home() / "Library" / "LaunchAgents"
    plist_file = plist_dir / "com.jarvis.assistant.plist"

    if not enable:
        if plist_file.exists():
            plist_file.unlink()
            subprocess.run(["launchctl", "unload", str(plist_file)], capture_output=True)
            return "Auto-start disabled."
        return "Auto-start was not enabled."

    plist_dir.mkdir(parents=True, exist_ok=True)
    plist_content = f'''<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0">
<dict>
    <key>Label</key><string>com.jarvis.assistant</string>
    <key>ProgramArguments</key>
    <array><string>{sys.executable}</string><string>-m</string><string>jarvis</string><string>--dev</string></array>
    <key>RunAtLoad</key><true/>
    <key>KeepAlive</key><true/>
    <key>WorkingDirectory</key><string>{Path.home() / 'Projects'}</string>
</dict>
</plist>'''
    plist_file.write_text(plist_content)
    subprocess.run(["launchctl", "load", str(plist_file)], capture_output=True)
    return f"Auto-start enabled via LaunchAgent: {plist_file}"


def _setup_autostart_linux(enable: bool) -> str:
    """Linux auto-start via systemd user service."""
    systemd_dir = Path.home() / ".config" / "systemd" / "user"
    service_file = systemd_dir / "jarvis-assistant.service"

    if not enable:
        if service_file.exists():
            subprocess.run(["systemctl", "--user", "disable", "jarvis-assistant"], capture_output=True)
            service_file.unlink()
            return "Auto-start disabled."
        return "Auto-start was not enabled."

    systemd_dir.mkdir(parents=True, exist_ok=True)
    service_content = f'''[Unit]
Description=Jarvis AI Assistant
After=network.target

[Service]
ExecStart={sys.executable} -m jarvis --dev
WorkingDirectory={Path.home() / 'Projects'}
Restart=always
RestartSec=5

[Install]
WantedBy=default.target
'''
    service_file.write_text(service_content)
    subprocess.run(["systemctl", "--user", "daemon-reload"], capture_output=True)
    subprocess.run(["systemctl", "--user", "enable", "jarvis-assistant"], capture_output=True)
    subprocess.run(["systemctl", "--user", "start", "jarvis-assistant"], capture_output=True)
    return f"Auto-start enabled via systemd: {service_file}"


# =============================================================================
# ANTIGRAVITY IDE ORCHESTRATION
# =============================================================================

def open_antigravity(
    project_path: Optional[str] = None,
    with_terminal: bool = True,
    with_claude: bool = False,
) -> str:
    """Open Antigravity IDE and optionally launch a terminal with Claude Code inside.

    Antigravity is a next-gen IDE. This orchestrates: open IDE → optional terminal → Claude Code.

    Args:
        project_path: Project directory to open (default: current)
        with_terminal: Open an integrated terminal (default: True)
        with_claude: Also launch Claude Code in the terminal (default: False)

    Returns:
        Status of what was launched.
    """
    if not project_path:
        project_path = str(Path.cwd())

    target = Path(project_path).expanduser().resolve()
    if not target.exists():
        return f"Error: Path not found: {target}"

    steps = []

    # Step 1: Open Antigravity IDE
    try:
        # Antigravity is typically launched as 'antigravity' or 'ag'
        for cmd in ["antigravity", "ag"]:
            try:
                if IS_WINDOWS:
                    subprocess.Popen([cmd, str(target)], shell=True)
                else:
                    subprocess.Popen([cmd, str(target)])
                steps.append(f"Opened Antigravity IDE at {target}")
                break
            except FileNotFoundError:
                continue
        else:
            # Fallback: try common install paths
            antigravity_paths = [
                Path(os.getenv("LOCALAPPDATA", "")) / "Programs" / "Antigravity" / "Antigravity.exe",
                Path(os.getenv("APPDATA", "")) / "Local" / "Programs" / "Antigravity" / "Antigravity.exe",
                Path.home() / "AppData" / "Local" / "Programs" / "Antigravity" / "Antigravity.exe",
            ]
            found = False
            for ag_path in antigravity_paths:
                if ag_path.exists():
                    subprocess.Popen([str(ag_path), str(target)], shell=IS_WINDOWS)
                    steps.append(f"Opened Antigravity IDE at {target}")
                    found = True
                    break
            if not found:
                steps.append("Antigravity IDE not found. Install it first or use open_in_editor instead.")
    except Exception as e:
        steps.append(f"Error opening Antigravity: {e}")

    # Step 2: Open a terminal inside Antigravity project
    if with_terminal:
        # On Windows, open a separate terminal in the project dir
        if IS_WINDOWS:
            try:
                subprocess.Popen(["wt", "-d", str(target)], shell=True)
                steps.append("Opened Windows Terminal in project directory")
            except FileNotFoundError:
                try:
                    subprocess.Popen(["start", "cmd", "/k", f"cd /d {target}"], shell=True)
                    steps.append("Opened command prompt in project directory")
                except Exception:
                    pass
        steps.append("Terminal ready in Antigravity — use Ctrl+` to open integrated terminal")

    # Step 3: Launch Claude Code
    if with_claude:
        try:
            subprocess.Popen(
                ["claude"],
                cwd=str(target),
                shell=IS_WINDOWS,
            )
            steps.append("Claude Code launched in project directory")
        except FileNotFoundError:
            steps.append("Claude Code CLI not found. Install: https://claude.ai/code")

    return "\n".join(f"• {s}" for s in steps)


# =============================================================================
# WAKE WORD STATUS
# =============================================================================

def get_wake_word_status() -> str:
    """Check if wake word detection ('Hey Jarvis') is configured.

    Returns:
        Status of wake word, voice, and auto-start configuration.
    """
    lines = ["System Integration Status", "=" * 40, ""]

    # Check auto-start
    if IS_WINDOWS:
        startup = Path(os.getenv("APPDATA", "")) / "Microsoft" / "Windows" / "Start Menu" / "Programs" / "Startup" / "JarvisAssistant.bat"
        lines.append(f"Auto-start: {'Enabled' if startup.exists() else 'Disabled'} ({startup})")
    else:
        lines.append("Auto-start: Check platform-specific setup")

    # Wake word status (frontend feature)
    lines.append("Wake word: Available in Web UI (microphone required)")
    lines.append("Wake phrase: 'Hey Jarvis'")
    lines.append("")

    # Voice status
    try:
        import whisper
        lines.append("Whisper STT: Installed (local speech-to-text)")
    except ImportError:
        lines.append("Whisper STT: Not installed (pip install openai-whisper)")

    # Jarvis Web UI
    lines.append("")
    lines.append("Web UI: http://localhost:7777")
    lines.append("Start with: jarvis --dev")

    # Claude Code
    try:
        result = subprocess.run(["claude", "--version"], capture_output=True, text=True, timeout=5)
        if result.returncode == 0:
            lines.append(f"Claude Code: {result.stdout.strip()}")
        else:
            lines.append("Claude Code: Not available")
    except Exception:
        lines.append("Claude Code: Not installed (https://claude.ai/code)")

    return "\n".join(lines)
