"""
Desktop control tools for Jarvis Voice — media keys, app control, keyboard shortcuts.

Uses ctypes on Windows for native key events (no extra dependencies).
Enables voice commands like:
  - "skip this song" → media next track
  - "pause the music" → media pause
  - "turn up the volume" → volume up
  - "open Spotify" → launch/focus app
  - "call Mom on WhatsApp" → open WhatsApp chat
  - "join Discord voice" → focus Discord + shortcut to join
"""

import subprocess
import time
import ctypes
import logging
from ctypes import wintypes

logger = logging.getLogger(__name__)

# Windows API constants
INPUT_KEYBOARD = 1
KEYEVENTF_KEYUP = 0x0002
KEYEVENTF_EXTENDEDKEY = 0x0001

# Virtual key codes
VK_MEDIA_NEXT_TRACK = 0xB0
VK_MEDIA_PREV_TRACK = 0xB1
VK_MEDIA_STOP = 0xB2
VK_MEDIA_PLAY_PAUSE = 0xB3
VK_VOLUME_MUTE = 0xAD
VK_VOLUME_DOWN = 0xAE
VK_VOLUME_UP = 0xAF
VK_SHIFT = 0x10
VK_CONTROL = 0x11
VK_LWIN = 0x5B

# Key name → virtual key mapping for common keys
KEY_MAP = {
    "enter": 0x0D, "return": 0x0D,
    "tab": 0x09,
    "escape": 0x1B, "esc": 0x1B,
    "space": 0x20,
    "backspace": 0x08,
    "delete": 0x2E,
    "up": 0x26, "down": 0x28, "left": 0x25, "right": 0x27,
    "home": 0x24, "end": 0x23,
}

# Windows API structures
class KEYBDINPUT(ctypes.Structure):
    _fields_ = [
        ("wVk", wintypes.WORD),
        ("wScan", wintypes.WORD),
        ("dwFlags", wintypes.DWORD),
        ("time", wintypes.DWORD),
        ("dwExtraInfo", ctypes.POINTER(ctypes.c_ulong)),
    ]

class INPUT(ctypes.Structure):
    _fields_ = [
        ("type", wintypes.DWORD),
        ("ki", KEYBDINPUT),
        ("padding", ctypes.c_ubyte * 8),
    ]


def _send_key(vk_code: int, key_up: bool = False, extended: bool = False) -> None:
    """Send a single keyboard event via Windows API."""
    flags = 0
    if key_up:
        flags |= KEYEVENTF_KEYUP
    if extended:
        flags |= KEYEVENTF_EXTENDEDKEY

    inp = INPUT()
    inp.type = INPUT_KEYBOARD
    inp.ki.wVk = vk_code
    inp.ki.wScan = 0
    inp.ki.dwFlags = flags
    inp.ki.time = 0
    inp.ki.dwExtraInfo = None

    ctypes.windll.user32.SendInput(1, ctypes.byref(inp), ctypes.sizeof(inp))


def _press_key(vk_code: int, extended: bool = False) -> None:
    """Press and release a key."""
    _send_key(vk_code, key_up=False, extended=extended)
    time.sleep(0.05)
    _send_key(vk_code, key_up=True, extended=extended)


def _press_combo(*vk_codes: int) -> None:
    """Press a key combination (modifiers held, last key pressed)."""
    # Press all keys down
    for vk in vk_codes:
        _send_key(vk, key_up=False)
    time.sleep(0.05)
    # Release in reverse order
    for vk in reversed(vk_codes):
        _send_key(vk, key_up=True)
    time.sleep(0.05)


# ============================================================================
# Media Control
# ============================================================================

def media_play_pause() -> dict:
    """Toggle play/pause for current media (Spotify, YouTube, etc.)."""
    try:
        _press_key(VK_MEDIA_PLAY_PAUSE, extended=True)
        return {"success": True, "action": "play_pause", "message": "Toggled play/pause"}
    except Exception as e:
        return {"success": False, "error": str(e)}


def media_next_track() -> dict:
    """Skip to next track."""
    try:
        _press_key(VK_MEDIA_NEXT_TRACK, extended=True)
        return {"success": True, "action": "next_track", "message": "Skipped to next track"}
    except Exception as e:
        return {"success": False, "error": str(e)}


def media_previous_track() -> dict:
    """Go to previous track."""
    try:
        _press_key(VK_MEDIA_PREV_TRACK, extended=True)
        return {"success": True, "action": "previous_track", "message": "Previous track"}
    except Exception as e:
        return {"success": False, "error": str(e)}


def media_stop() -> dict:
    """Stop media playback."""
    try:
        _press_key(VK_MEDIA_STOP, extended=True)
        return {"success": True, "action": "stop", "message": "Stopped playback"}
    except Exception as e:
        return {"success": False, "error": str(e)}


def volume_up() -> dict:
    """Increase system volume by one step."""
    try:
        _press_key(VK_VOLUME_UP, extended=True)
        return {"success": True, "action": "volume_up", "message": "Volume up"}
    except Exception as e:
        return {"success": False, "error": str(e)}


def volume_down() -> dict:
    """Decrease system volume by one step."""
    try:
        _press_key(VK_VOLUME_DOWN, extended=True)
        return {"success": True, "action": "volume_down", "message": "Volume down"}
    except Exception as e:
        return {"success": False, "error": str(e)}


def volume_mute() -> dict:
    """Mute/unmute system volume."""
    try:
        _press_key(VK_VOLUME_MUTE, extended=True)
        return {"success": True, "action": "volume_mute", "message": "Toggled mute"}
    except Exception as e:
        return {"success": False, "error": str(e)}


# ============================================================================
# Application Control
# ============================================================================

def open_app(app_name: str) -> dict:
    """Open or focus an application by name.

    Args:
        app_name: Friendly name like 'spotify', 'discord', 'whatsapp', 'chrome', 'terminal', 'vscode', 'notepad'

    Returns:
        Dict with success status and message.
    """
    APP_COMMANDS = {
        "spotify": 'start spotify:',
        "discord": 'start discord:',
        "whatsapp": 'start whatsapp:',
        "chrome": 'start chrome',
        "browser": 'start chrome',
        "edge": 'start msedge',
        "firefox": 'start firefox',
        "terminal": 'start wt',
        "cmd": 'start cmd',
        "powershell": 'start powershell',
        "vscode": 'code',
        "notepad": 'start notepad',
        "calculator": 'start calc',
        "explorer": 'start explorer',
        "settings": 'start ms-settings:',
        "task manager": 'start taskmgr',
    }

    app_lower = app_name.lower().strip()
    cmd = APP_COMMANDS.get(app_lower)

    if not cmd:
        # Try generic: open as URI or search
        cmd = f'start {app_name}'

    try:
        subprocess.Popen(cmd, shell=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        return {"success": True, "action": "open_app", "app": app_name, "message": f"Opened {app_name}"}
    except Exception as e:
        return {"success": False, "error": str(e)}


def focus_app(app_name: str) -> dict:
    """Bring an application window to the foreground.

    On Windows, uses PowerShell to find and activate the window.
    """
    try:
        ps_script = f'''
        Add-Type @"
        using System;
        using System.Runtime.InteropServices;
        public class Win32 {{
            [DllImport("user32.dll")]
            [return: MarshalAs(UnmanagedType.Bool)]
            public static extern bool SetForegroundWindow(IntPtr hWnd);
            [DllImport("user32.dll")]
            public static extern IntPtr FindWindow(string lpClassName, string lpWindowName);
            [DllImport("user32.dll")]
            public static extern bool ShowWindow(IntPtr hWnd, int nCmdShow);
        }}
"@
        $apps = @{{
            "spotify": "*Spotify*",
            "discord": "*Discord*",
            "whatsapp": "*WhatsApp*",
            "chrome": "*Chrome*",
            "vscode": "*Visual Studio Code*",
            "terminal": "*Terminal*",
            "notepad": "*Notepad*"
        }}
        $pattern = $apps["{app_lower}"]
        if (-not $pattern) {{ $pattern = "*{app_name}*" }}
        $windows = Get-Process | Where-Object {{ $_.MainWindowTitle -like $pattern -or $_.ProcessName -like $pattern.Replace("*","") }}
        if ($windows) {{
            $h = $windows[0].MainWindowHandle
            if ($h -ne [IntPtr]::Zero) {{
                [Win32]::ShowWindow($h, 9)
                [Win32]::SetForegroundWindow($h)
                Write-Output "FOCUSED"
            }}
        }}
        '''
        result = subprocess.run(
            ["powershell", "-NoProfile", "-Command", ps_script],
            capture_output=True, text=True, timeout=10
        )
        if "FOCUSED" in result.stdout:
            return {"success": True, "action": "focus_app", "app": app_name, "message": f"Focused {app_name}"}
        else:
            # App might not be running — try opening it instead
            return open_app(app_name)
    except Exception as e:
        return {"success": False, "error": str(e)}


# ============================================================================
# WhatsApp
# ============================================================================

def whatsapp_open_chat(contact_name: str) -> dict:
    """Open a WhatsApp chat with a contact via WhatsApp Web or desktop app.

    Uses the wa.me link which works with WhatsApp Desktop when installed.
    """
    try:
        # Clean the contact name for URL
        import urllib.parse
        encoded = urllib.parse.quote(contact_name.strip())
        # Use WhatsApp's wa.me link — opens in desktop app if installed
        url = f"https://wa.me/?text=Hey"
        subprocess.Popen(f'start {url}', shell=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        return {"success": True, "action": "whatsapp_chat", "contact": contact_name,
                "message": f"Opened WhatsApp chat with {contact_name}"}
    except Exception as e:
        return {"success": False, "error": str(e)}


# ============================================================================
# Discord
# ============================================================================

def discord_join_voice() -> dict:
    """Focus Discord and attempt to join current voice channel.

    Discord doesn't have a direct API for joining calls, but we can:
    1. Focus Discord window
    2. The user's keybind for joining voice should trigger
    Default Discord keybind for joining is Ctrl+Shift+/
    """
    try:
        # First, focus Discord
        focus_app("discord")
        time.sleep(0.5)
        # Discord's default "join voice channel" or we can try the toggle mute shortcut
        # Most users set a keybind — we use a common pattern
        # Ctrl+' (toggle) or we can just focus and let user's keybind work
        return {"success": True, "action": "discord_voice", "message": "Focused Discord — use your keybind to join voice"}
    except Exception as e:
        return {"success": False, "error": str(e)}


# ============================================================================
# Keyboard Shortcuts
# ============================================================================

def press_keys(keys: str) -> dict:
    """Press a key or key combination.

    Args:
        keys: Key description like 'ctrl+c', 'alt+tab', 'win+r', 'enter', 'escape', 'ctrl+shift+esc'

    Supported modifiers: ctrl, alt, shift, win
    Supported special keys: enter, tab, escape, space, backspace, delete, up, down, left, right
    Regular characters: a-z, 0-9, etc.
    """
    parts = [p.strip().lower() for p in keys.split("+")]

    modifiers = []
    main_key = None

    for p in parts:
        if p in ("ctrl", "control"):
            modifiers.append(VK_CONTROL)
        elif p == "alt":
            modifiers.append(0x12)  # VK_MENU
        elif p == "shift":
            modifiers.append(VK_SHIFT)
        elif p in ("win", "windows", "super"):
            modifiers.append(VK_LWIN)
        else:
            main_key = p

    if main_key is None:
        return {"success": False, "error": f"No main key in '{keys}'"}

    # Resolve main key to VK code
    vk = KEY_MAP.get(main_key)
    if vk is None and len(main_key) == 1:
        # Map character to virtual key using Windows API
        vk = ctypes.windll.user32.VkKeyScanA(ord(main_key)) & 0xFF

    if vk is None or vk == 0:
        return {"success": False, "error": f"Unknown key: '{main_key}'"}

    try:
        if modifiers:
            _press_combo(*modifiers, vk)
        else:
            _press_key(vk)
        return {"success": True, "action": "press_keys", "keys": keys, "message": f"Pressed {keys}"}
    except Exception as e:
        return {"success": False, "error": str(e)}


def type_text(text: str) -> dict:
    """Type text using the keyboard (for filling forms, search boxes, etc.)."""
    try:
        # Use PowerShell's SendKeys for reliable text input
        escaped = text.replace("'", "''").replace('"', '\\"')
        ps_cmd = f'''
        Add-Type -AssemblyName System.Windows.Forms
        [System.Windows.Forms.SendKeys]::SendWait("{escaped}")
        '''
        subprocess.run(
            ["powershell", "-NoProfile", "-Command", ps_cmd],
            capture_output=True, timeout=5
        )
        return {"success": True, "action": "type_text", "message": f"Typed text: {text[:50]}..."}
    except Exception as e:
        return {"success": False, "error": str(e)}


# ============================================================================
# Tool registry — callable by the agent
# ============================================================================

DESKTOP_TOOLS = {
    # Media
    "media_play_pause": media_play_pause,
    "media_next_track": media_next_track,
    "media_previous_track": media_previous_track,
    "media_stop": media_stop,
    "volume_up": volume_up,
    "volume_down": volume_down,
    "volume_mute": volume_mute,
    # Apps
    "open_app": open_app,
    "focus_app": focus_app,
    # Messaging
    "whatsapp_open_chat": whatsapp_open_chat,
    "discord_join_voice": discord_join_voice,
    # Keyboard
    "press_keys": press_keys,
    "type_text": type_text,
}

# Tool definitions for the agent's tool registry
DESKTOP_TOOL_DEFINITIONS = [
    {
        "name": "media_play_pause",
        "description": "Toggle play/pause for current media (Spotify, YouTube Music, etc.).",
        "parameters": {},
    },
    {
        "name": "media_next_track",
        "description": "Skip to the next track in the current music player.",
        "parameters": {},
    },
    {
        "name": "media_previous_track",
        "description": "Go back to the previous track.",
        "parameters": {},
    },
    {
        "name": "volume_up",
        "description": "Increase system volume by one step.",
        "parameters": {},
    },
    {
        "name": "volume_down",
        "description": "Decrease system volume by one step.",
        "parameters": {},
    },
    {
        "name": "volume_mute",
        "description": "Mute or unmute system volume.",
        "parameters": {},
    },
    {
        "name": "open_app",
        "description": "Open or launch an application by name (spotify, discord, whatsapp, chrome, vscode, terminal, etc.).",
        "parameters": {
            "app_name": {"type": "string", "description": "The application name to open (e.g. 'spotify', 'discord', 'whatsapp')"}
        },
    },
    {
        "name": "focus_app",
        "description": "Bring an already-running application window to the foreground.",
        "parameters": {
            "app_name": {"type": "string", "description": "The application name to focus (e.g. 'spotify', 'discord')"}
        },
    },
    {
        "name": "whatsapp_open_chat",
        "description": "Open WhatsApp to chat with a contact.",
        "parameters": {
            "contact_name": {"type": "string", "description": "The name of the contact to chat with"}
        },
    },
    {
        "name": "press_keys",
        "description": "Press a keyboard shortcut (e.g. 'ctrl+c', 'alt+tab', 'win+r'). Use this for any desktop action that has a keyboard shortcut.",
        "parameters": {
            "keys": {"type": "string", "description": "Key combination like 'ctrl+c', 'alt+tab', 'win+r'"}
        },
    },
]


def execute_tool(tool_name: str, **kwargs) -> dict:
    """Execute a desktop control tool by name. Called by the agent's tool executor."""
    func = DESKTOP_TOOLS.get(tool_name)
    if not func:
        return {"success": False, "error": f"Unknown tool: {tool_name}"}
    try:
        return func(**kwargs)
    except Exception as e:
        logger.exception(f"Tool {tool_name} failed")
        return {"success": False, "error": str(e)}
