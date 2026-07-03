"""
Vision tools for Jarvis Voice — webcam capture + Ollama vision model analysis.

Enables voice commands like:
  - "How do I look?" → capture webcam → describe appearance
  - "What am I holding?" → capture → identify object
  - "Analyze my face symmetry" → capture → facial analysis
  - "Look at this" → capture → general vision description
  - "Read this document" → capture → OCR-like reading
"""

import base64
import tempfile
import logging
from pathlib import Path

logger = logging.getLogger(__name__)


def capture_webcam(save_path: str | None = None) -> str | None:
    """Capture a single frame from the default webcam.

    Uses PowerShell on Windows for reliable camera access without extra dependencies.
    Returns the path to the captured image, or None if capture failed.
    """
    import subprocess

    if save_path is None:
        save_path = str(Path(tempfile.gettempdir()) / "jarvis_webcam_capture.jpg")

    try:
        # Use PowerShell to capture from webcam via Windows.Media.Capture
        ps_script = f'''
        Add-Type -AssemblyName System.Windows.Forms
        Add-Type -AssemblyName System.Drawing

        # Try using Windows built-in camera capture via command line
        $captureTool = "$env:LOCALAPPDATA\\Microsoft\\Windows\\Camera"
        if (-not (Test-Path $captureTool)) {{
            $captureTool = "WindowsCamera.exe"
        }}

        # Use FFmpeg if available (most reliable)
        $ffmpeg = Get-Command ffmpeg -ErrorAction SilentlyContinue
        if ($ffmpeg) {{
            & ffmpeg -f dshow -i video="Integrated Camera" -vframes 1 -y "{save_path}" 2>$null
            if ($LASTEXITCODE -eq 0) {{ exit 0 }}
            # Try alternative camera name
            & ffmpeg -f dshow -i video="USB Camera" -vframes 1 -y "{save_path}" 2>$null
            if ($LASTEXITCODE -eq 0) {{ exit 0 }}
            & ffmpeg -f dshow -i video="HD Camera" -vframes 1 -y "{save_path}" 2>$null
            if ($LASTEXITCODE -eq 0) {{ exit 0 }}
        }}

        # Fallback: use PowerShell to take a screenshot (not camera but gives user something)
        exit 1
        '''
        result = subprocess.run(
            ["powershell", "-NoProfile", "-Command", ps_script],
            capture_output=True, text=True, timeout=15
        )

        if result.returncode == 0 and Path(save_path).exists():
            return save_path
        return None
    except Exception as e:
        logger.warning(f"Webcam capture failed: {e}")
        return None


def analyze_image_with_ollama(image_path: str, prompt: str = "Describe what you see in detail.") -> str:
    """Analyze an image using Ollama's vision model.

    Args:
        image_path: Path to the image file.
        prompt: What to ask about the image.

    Returns:
        The vision model's response.
    """
    import subprocess
    import json

    try:
        # Read image and encode as base64
        with open(image_path, "rb") as f:
            image_data = base64.b64encode(f.read()).decode("utf-8")

        # Find the best available vision model
        vision_models = ["llama3.2-vision", "llava", "minicpm-v", "granite3.2-vision", "llava-llama3"]
        available_model = None

        result = subprocess.run(["ollama", "list"], capture_output=True, text=True, timeout=10)
        for model in vision_models:
            if model in result.stdout:
                available_model = model
                break

        if not available_model:
            return "I don't have a vision model installed. Please run: ollama pull llama3.2-vision"

        # Call Ollama vision API
        payload = {
            "model": available_model,
            "prompt": prompt,
            "images": [image_data],
            "stream": False,
        }
        result = subprocess.run(
            ["ollama", "run", available_model, "--format", "json"],
            input=json.dumps(payload),
            capture_output=True, text=True, timeout=60,
        )

        if result.returncode == 0:
            try:
                data = json.loads(result.stdout)
                return data.get("response", result.stdout)
            except json.JSONDecodeError:
                return result.stdout
        else:
            # Fallback: try the ollama Python client
            import ollama
            response = ollama.chat(
                model=available_model,
                messages=[{"role": "user", "content": prompt, "images": [image_data]}],
            )
            return response.get("message", {}).get("content", str(response))

    except Exception as e:
        logger.exception("Vision analysis failed")
        return f"I couldn't analyze the image: {str(e)}"


# ============================================================================
# Voice-command vision tools
# ============================================================================

def look_at_me() -> dict:
    """Capture webcam and describe what Jarvis sees. Use for 'how do I look', 'look at me'."""
    try:
        image_path = capture_webcam()
        if image_path is None:
            return {
                "success": False,
                "message": "I couldn't access the webcam. Make sure a camera is connected and try again.",
            }

        description = analyze_image_with_ollama(
            image_path,
            "Describe what you see in this webcam photo. If you see a person, describe them in a friendly, "
            "conversational way — their appearance, what they're wearing, their expression. "
            "Be warm and personable, like a friend. Keep it to 2-3 sentences.",
        )

        # Clean up temp file
        try:
            Path(image_path).unlink()
        except OSError:
            pass

        return {
            "success": True,
            "action": "look_at_me",
            "description": description,
            "message": description,
        }
    except Exception as e:
        return {"success": False, "error": str(e), "message": f"I had trouble looking: {str(e)}"}


def analyze_what_i_see(question: str = "What do you see?") -> dict:
    """Capture webcam and answer a specific question about what's visible."""
    try:
        image_path = capture_webcam()
        if image_path is None:
            return {
                "success": False,
                "message": "I couldn't access the webcam. Is a camera connected?",
            }

        description = analyze_image_with_ollama(
            image_path,
            f"Look at this webcam photo and answer this question: {question}. "
            "Be specific and conversational. Keep it brief — 2-3 sentences.",
        )

        try:
            Path(image_path).unlink()
        except OSError:
            pass

        return {
            "success": True,
            "action": "analyze_view",
            "question": question,
            "description": description,
            "message": description,
        }
    except Exception as e:
        return {"success": False, "error": str(e), "message": f"I couldn't analyze that: {str(e)}"}


def analyze_face_symmetry() -> dict:
    """Analyze face symmetry from webcam. Fun vanity/health check."""
    try:
        image_path = capture_webcam()
        if image_path is None:
            return {"success": False, "message": "Couldn't access webcam for face analysis."}

        description = analyze_image_with_ollama(
            image_path,
            "Look at the person in this photo and give a lighthearted, fun facial analysis. "
            "Comment on: overall symmetry, their best features, their expression, and general vibe. "
            "Be charming and fun — this is meant to be an enjoyable interaction, not medical advice. "
            "Mention that this is just for fun and not a real medical analysis. Keep it 3-4 sentences.",
        )

        try:
            Path(image_path).unlink()
        except OSError:
            pass

        return {
            "success": True,
            "action": "face_analysis",
            "description": description,
            "message": description,
        }
    except Exception as e:
        return {"success": False, "error": str(e), "message": f"Face analysis failed: {str(e)}"}


# ============================================================================
# Vision tool registry
# ============================================================================

VISION_TOOLS = {
    "look_at_me": look_at_me,
    "analyze_what_i_see": analyze_what_i_see,
    "analyze_face_symmetry": analyze_face_symmetry,
}

VISION_TOOL_DEFINITIONS = [
    {
        "name": "look_at_me",
        "description": "Take a photo with the webcam and describe what Jarvis sees. Use when the user asks 'how do I look', 'look at me', 'describe me', 'what do you see'.",
        "parameters": {},
    },
    {
        "name": "analyze_what_i_see",
        "description": "Take a webcam photo and answer a specific question about what's visible. Use for 'what am I holding', 'what color is this', 'read this'.",
        "parameters": {
            "question": {"type": "string", "description": "What to ask about the image (e.g. 'what am I holding?')"}
        },
    },
    {
        "name": "analyze_face_symmetry",
        "description": "Take a photo and do a fun, lighthearted facial symmetry/features analysis. Use for 'analyze my face', 'check my symmetry', 'how symmetrical is my face'.",
        "parameters": {},
    },
]
