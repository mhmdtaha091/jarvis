"""
Claude Code delegation — spawn Claude Code sessions in target directories.

Requires the Claude Code CLI to be installed and authenticated.
Uses existing auth from jarvis.auth.claude for credential management.
"""

import subprocess
import os
from pathlib import Path
from typing import Optional


def check_claude_available() -> str:
    """Check if Claude Code CLI is installed and authenticated.

    Use this to verify Claude Code is ready before delegating tasks.

    Returns:
        Status string with version info or error.
    """
    try:
        result = subprocess.run(
            ["claude", "--version"],
            capture_output=True, text=True, timeout=10
        )
        if result.returncode == 0:
            version = result.stdout.strip()
            return f"Claude Code available: {version}"
        return f"Claude CLI found but exited with code {result.returncode}."
    except FileNotFoundError:
        return "Error: Claude Code CLI not found. Install it from https://claude.ai/code"
    except Exception as e:
        return f"Error checking Claude: {e}"


def delegate_to_claude(
    task: str,
    project_path: Optional[str] = None,
    model: str = "sonnet",
    extra_args: Optional[str] = None,
) -> str:
    """Delegate a complex coding task to Claude Code in a target directory.

    Spawns `claude --model <model> -p "<task>"` and returns the output.
    This is fire-and-forget — it waits for Claude Code to finish (up to 10 minutes).

    Use this for complex multi-file refactors, code reviews, or any task
    that would benefit from Claude Code's full capabilities.

    Args:
        task: The task/prompt to give Claude Code
        project_path: Target project directory (default: current working dir)
        model: Claude model — 'sonnet', 'opus', or 'haiku' (default: sonnet)
        extra_args: Additional CLI flags (e.g., "--allowedTools Bash,Read")

    Returns:
        Claude Code output (truncated to 5000 chars) or error.
    """
    if not task or not task.strip():
        return "Error: No task provided."

    if project_path:
        target = Path(project_path).resolve()
        if not target.exists():
            return f"Error: Project path does not exist: {target}"
    else:
        target = Path.cwd()

    cmd = ["claude"]
    if model:
        cmd.extend(["--model", model])
    if extra_args:
        cmd.extend(extra_args.split())
    cmd.extend(["-p", task.strip()])

    try:
        result = subprocess.run(
            cmd,
            cwd=str(target),
            capture_output=True,
            text=True,
            timeout=600,  # 10 minutes max
        )

        output = result.stdout.strip()
        if result.returncode != 0:
            error_preview = (result.stderr or "")[:500]
            return f"Claude Code exited with code {result.returncode}.\n{error_preview or output[:500]}"

        if len(output) > 5000:
            output = output[:5000] + f"\n\n... [TRUNCATED — {len(output)} chars total]"

        return output

    except subprocess.TimeoutExpired:
        return "Error: Claude Code timed out after 10 minutes."
    except FileNotFoundError:
        return "Error: Claude Code CLI not found. Install it: https://claude.ai/code"
    except Exception as e:
        return f"Error delegating to Claude Code: {e}"
