"""Local image generation via ComfyUI.

Supports:
- Text-to-image
- Face-consistent generation (IP-Adapter)
- Pose-controlled generation (ControlNet OpenPose)
- Combined face + pose control

Requires ComfyUI running at http://127.0.0.1:8188
"""

import uuid
import time
import json
import base64
import shutil
from pathlib import Path
from typing import Optional
from datetime import datetime

import httpx

COMFYUI_URL = "http://127.0.0.1:8188"

# ── model presets ──────────────────────────────────────────────
CHECKPOINTS = {
    "realistic": "Realistic_Vision_V5.1_fp16-no-ema.safetensors",
    "dreamshaper": "DreamShaper_8_pruned.safetensors",
    "deliberate": "Deliberate_v2.safetensors",
    "anime": "AnythingV5.safetensors",
}
DEFAULT_CHECKPOINT = "Realistic_Vision_V5.1_fp16-no-ema.safetensors"

NEGATIVE_PROMPT = (
    "deformed, blurry, low quality, extra fingers, bad anatomy, "
    "watermark, text, logo, ugly, disfigured, jpeg artifacts, "
    "lowres, b&w, grainy, oversaturated, worst quality"
)


def _get_output_dir() -> Path:
    """Output directory for generated images."""
    from jarvis import get_data_dir
    output_dir = get_data_dir() / "generated"
    output_dir.mkdir(parents=True, exist_ok=True)
    return output_dir


def _ensure_comfyui() -> Optional[str]:
    """Check ComfyUI is reachable. Returns None if ok, error string if not."""
    try:
        r = httpx.get(f"{COMFYUI_URL}/system_stats", timeout=5.0)
        if r.status_code == 200:
            return None
        return f"ComfyUI returned status {r.status_code}"
    except httpx.ConnectError:
        return "ComfyUI is not running. Start it with: cd D:/Projects/ComfyUI && python main.py"
    except Exception as e:
        return str(e)


def _build_txt2img_workflow(
    prompt: str,
    negative: str,
    checkpoint: str,
    width: int,
    height: int,
    seed: int,
    steps: int,
    cfg: float,
) -> dict:
    """Build a simple text-to-image workflow."""

    # Seed 0 means random
    actual_seed = seed if seed > 0 else int(time.time() * 1000) % (2**31)
    sampler = "euler_ancestral"
    scheduler = "normal"

    return {
        "1": {
            "inputs": {"ckpt_name": checkpoint},
            "class_type": "CheckpointLoaderSimple",
            "_meta": {"title": "Load Checkpoint"},
        },
        "2": {
            "inputs": {
                "text": prompt,
                "clip": ["1", 1],
            },
            "class_type": "CLIPTextEncode",
            "_meta": {"title": "Positive Prompt"},
        },
        "3": {
            "inputs": {
                "text": negative,
                "clip": ["1", 1],
            },
            "class_type": "CLIPTextEncode",
            "_meta": {"title": "Negative Prompt"},
        },
        "4": {
            "inputs": {
                "width": width,
                "height": height,
                "batch_size": 1,
            },
            "class_type": "EmptyLatentImage",
            "_meta": {"title": "Empty Latent"},
        },
        "5": {
            "inputs": {
                "seed": actual_seed,
                "steps": steps,
                "cfg": cfg,
                "sampler_name": sampler,
                "scheduler": scheduler,
                "denoise": 1.0,
                "model": ["1", 0],
                "positive": ["2", 0],
                "negative": ["3", 0],
                "latent_image": ["4", 0],
            },
            "class_type": "KSampler",
            "_meta": {"title": "KSampler"},
        },
        "6": {
            "inputs": {
                "samples": ["5", 0],
                "vae": ["1", 2],
            },
            "class_type": "VAEDecode",
            "_meta": {"title": "VAE Decode"},
        },
        "7": {
            "inputs": {"filename_prefix": "jarvis_gen", "images": ["6", 0]},
            "class_type": "SaveImage",
            "_meta": {"title": "Save Image"},
        },
    }


def _build_ipadapter_workflow(
    prompt: str,
    negative: str,
    checkpoint: str,
    image_path: str,
    width: int,
    height: int,
    seed: int,
    steps: int,
    cfg: float,
    ipadapter_weight: float,
    preset: str = "PLUS FACE (portraits)",
) -> dict:
    """Build an IP-Adapter workflow for face consistency or style reference."""

    actual_seed = seed if seed > 0 else int(time.time() * 1000) % (2**31)
    image_name = Path(image_path).name
    sampler = "euler_ancestral"
    scheduler = "normal"
    title_label = "Face" if "FACE" in preset else "Style"

    return {
        "1": {
            "inputs": {"ckpt_name": checkpoint},
            "class_type": "CheckpointLoaderSimple",
            "_meta": {"title": "Load Checkpoint"},
        },
        "2": {
            "inputs": {"text": prompt, "clip": ["1", 1]},
            "class_type": "CLIPTextEncode",
            "_meta": {"title": "Positive Prompt"},
        },
        "3": {
            "inputs": {"text": negative, "clip": ["1", 1]},
            "class_type": "CLIPTextEncode",
            "_meta": {"title": "Negative Prompt"},
        },
        "4": {
            "inputs": {"width": width, "height": height, "batch_size": 1},
            "class_type": "EmptyLatentImage",
            "_meta": {"title": "Empty Latent"},
        },
        "5": {
            "inputs": {"model": ["1", 0], "preset": preset},
            "class_type": "IPAdapterUnifiedLoader",
            "_meta": {"title": "IP-Adapter Loader"},
        },
        "6": {
            "inputs": {"image": image_name, "upload": "image"},
            "class_type": "LoadImage",
            "_meta": {"title": f"Load {title_label} Image"},
        },
        "7": {
            "inputs": {
                "model": ["5", 0],
                "ipadapter": ["5", 1],
                "image": ["6", 0],
                "weight": ipadapter_weight,
                "start_at": 0.0,
                "end_at": 1.0,
                "weight_type": "style transfer" if "FACE" not in preset else "standard",
            },
            "class_type": "IPAdapter",
            "_meta": {"title": "IP-Adapter Apply"},
        },
        "8": {
            "inputs": {
                "seed": actual_seed,
                "steps": steps,
                "cfg": cfg,
                "sampler_name": sampler,
                "scheduler": scheduler,
                "denoise": 1.0,
                "model": ["7", 0],
                "positive": ["2", 0],
                "negative": ["3", 0],
                "latent_image": ["4", 0],
            },
            "class_type": "KSampler",
            "_meta": {"title": "KSampler"},
        },
        "9": {
            "inputs": {"samples": ["8", 0], "vae": ["1", 2]},
            "class_type": "VAEDecode",
            "_meta": {"title": "VAE Decode"},
        },
        "10": {
            "inputs": {"filename_prefix": "jarvis_gen", "images": ["9", 0]},
            "class_type": "SaveImage",
            "_meta": {"title": "Save Image"},
        },
    }


def _build_pose_workflow(
    prompt: str,
    negative: str,
    checkpoint: str,
    pose_image_path: str,
    width: int,
    height: int,
    seed: int,
    steps: int,
    cfg: float,
    controlnet_strength: float,
) -> dict:
    """Build an OpenPose ControlNet workflow for pose control."""

    actual_seed = seed if seed > 0 else int(time.time() * 1000) % (2**31)
    pose_name = Path(pose_image_path).name
    sampler = "euler_ancestral"
    scheduler = "normal"

    return {
        "1": {
            "inputs": {"ckpt_name": checkpoint},
            "class_type": "CheckpointLoaderSimple",
            "_meta": {"title": "Load Checkpoint"},
        },
        "2": {
            "inputs": {
                "text": prompt,
                "clip": ["1", 1],
            },
            "class_type": "CLIPTextEncode",
            "_meta": {"title": "Positive Prompt"},
        },
        "3": {
            "inputs": {
                "text": negative,
                "clip": ["1", 1],
            },
            "class_type": "CLIPTextEncode",
            "_meta": {"title": "Negative Prompt"},
        },
        "4": {
            "inputs": {
                "width": width,
                "height": height,
                "batch_size": 1,
            },
            "class_type": "EmptyLatentImage",
            "_meta": {"title": "Empty Latent"},
        },
        "5": {
            "inputs": {"image": pose_name, "upload": "image"},
            "class_type": "LoadImage",
            "_meta": {"title": "Load Pose Image"},
        },
        "6": {
            "inputs": {
                "image": ["5", 0],
                "hand_and_face": True,
                "detect_hand": True,
                "detect_body": True,
                "detect_face": True,
                "resolution": 512,
            },
            "class_type": "OpenposePreprocessor",
            "_meta": {"title": "OpenPose Preprocessor"},
        },
        "7": {
            "inputs": {
                "control_net_name": "control_v11p_sd15_openpose.safetensors",
            },
            "class_type": "ControlNetLoader",
            "_meta": {"title": "Load ControlNet"},
        },
        "8": {
            "inputs": {
                "strength": controlnet_strength,
                "conditioning": ["2", 0],
                "control_net": ["7", 0],
                "image": ["6", 0],
            },
            "class_type": "ControlNetApply",
            "_meta": {"title": "Apply ControlNet"},
        },
        "9": {
            "inputs": {
                "seed": actual_seed,
                "steps": steps,
                "cfg": cfg,
                "sampler_name": sampler,
                "scheduler": scheduler,
                "denoise": 1.0,
                "model": ["1", 0],
                "positive": ["8", 0],
                "negative": ["3", 0],
                "latent_image": ["4", 0],
            },
            "class_type": "KSampler",
            "_meta": {"title": "KSampler"},
        },
        "10": {
            "inputs": {
                "samples": ["9", 0],
                "vae": ["1", 2],
            },
            "class_type": "VAEDecode",
            "_meta": {"title": "VAE Decode"},
        },
        "11": {
            "inputs": {"filename_prefix": "jarvis_gen", "images": ["10", 0]},
            "class_type": "SaveImage",
            "_meta": {"title": "Save Image"},
        },
    }


def _build_full_workflow(
    prompt: str,
    negative: str,
    checkpoint: str,
    face_image_path: str,
    pose_image_path: str,
    width: int,
    height: int,
    seed: int,
    steps: int,
    cfg: float,
    ipadapter_weight: float,
    controlnet_strength: float,
) -> dict:
    """Build combined IP-Adapter + OpenPose ControlNet workflow."""

    actual_seed = seed if seed > 0 else int(time.time() * 1000) % (2**31)
    face_name = Path(face_image_path).name
    pose_name = Path(pose_image_path).name
    sampler = "euler_ancestral"
    scheduler = "normal"

    return {
        "1": {
            "inputs": {"ckpt_name": checkpoint},
            "class_type": "CheckpointLoaderSimple",
            "_meta": {"title": "Load Checkpoint"},
        },
        "2": {
            "inputs": {"text": prompt, "clip": ["1", 1]},
            "class_type": "CLIPTextEncode",
            "_meta": {"title": "Positive Prompt"},
        },
        "3": {
            "inputs": {"text": negative, "clip": ["1", 1]},
            "class_type": "CLIPTextEncode",
            "_meta": {"title": "Negative Prompt"},
        },
        "4": {
            "inputs": {"width": width, "height": height, "batch_size": 1},
            "class_type": "EmptyLatentImage",
            "_meta": {"title": "Empty Latent"},
        },
        # ── IP-Adapter (face) ──
        "5": {
            "inputs": {"model": ["1", 0], "preset": "PLUS FACE (portraits)"},
            "class_type": "IPAdapterUnifiedLoader",
            "_meta": {"title": "IP-Adapter Loader"},
        },
        "6": {
            "inputs": {"image": face_name, "upload": "image"},
            "class_type": "LoadImage",
            "_meta": {"title": "Load Face Image"},
        },
        "7": {
            "inputs": {
                "model": ["5", 0],
                "ipadapter": ["5", 1],
                "image": ["6", 0],
                "weight": ipadapter_weight,
                "start_at": 0.0,
                "end_at": 1.0,
                "weight_type": "standard",
            },
            "class_type": "IPAdapter",
            "_meta": {"title": "IP-Adapter Apply"},
        },
        # ── ControlNet OpenPose ──
        "8": {
            "inputs": {"image": pose_name, "upload": "image"},
            "class_type": "LoadImage",
            "_meta": {"title": "Load Pose Image"},
        },
        "9": {
            "inputs": {
                "image": ["8", 0],
                "hand_and_face": True,
                "detect_hand": True,
                "detect_body": True,
                "detect_face": True,
                "resolution": 512,
            },
            "class_type": "OpenposePreprocessor",
            "_meta": {"title": "OpenPose Preprocessor"},
        },
        "10": {
            "inputs": {
                "control_net_name": "control_v11p_sd15_openpose.safetensors",
            },
            "class_type": "ControlNetLoader",
            "_meta": {"title": "Load ControlNet"},
        },
        "11": {
            "inputs": {
                "strength": controlnet_strength,
                "conditioning": ["2", 0],
                "control_net": ["10", 0],
                "image": ["9", 0],
            },
            "class_type": "ControlNetApply",
            "_meta": {"title": "Apply ControlNet"},
        },
        # ── KSampler ──
        "12": {
            "inputs": {
                "seed": actual_seed,
                "steps": steps,
                "cfg": cfg,
                "sampler_name": sampler,
                "scheduler": scheduler,
                "denoise": 1.0,
                "model": ["7", 0],
                "positive": ["11", 0],
                "negative": ["3", 0],
                "latent_image": ["4", 0],
            },
            "class_type": "KSampler",
            "_meta": {"title": "KSampler"},
        },
        "13": {
            "inputs": {"samples": ["12", 0], "vae": ["1", 2]},
            "class_type": "VAEDecode",
            "_meta": {"title": "VAE Decode"},
        },
        "14": {
            "inputs": {"filename_prefix": "jarvis_gen", "images": ["13", 0]},
            "class_type": "SaveImage",
            "_meta": {"title": "Save Image"},
        },
    }


def _build_style_pose_workflow(
    prompt: str,
    negative: str,
    checkpoint: str,
    style_image_path: str,
    pose_image_path: str,
    width: int,
    height: int,
    seed: int,
    steps: int,
    cfg: float,
    ipadapter_weight: float,
    controlnet_strength: float,
) -> dict:
    """Build a style reference + OpenPose ControlNet workflow."""

    actual_seed = seed if seed > 0 else int(time.time() * 1000) % (2**31)
    style_name = Path(style_image_path).name
    pose_name = Path(pose_image_path).name
    sampler = "euler_ancestral"
    scheduler = "normal"

    return {
        "1": {
            "inputs": {"ckpt_name": checkpoint},
            "class_type": "CheckpointLoaderSimple",
            "_meta": {"title": "Load Checkpoint"},
        },
        "2": {
            "inputs": {"text": prompt, "clip": ["1", 1]},
            "class_type": "CLIPTextEncode",
            "_meta": {"title": "Positive Prompt"},
        },
        "3": {
            "inputs": {"text": negative, "clip": ["1", 1]},
            "class_type": "CLIPTextEncode",
            "_meta": {"title": "Negative Prompt"},
        },
        "4": {
            "inputs": {"width": width, "height": height, "batch_size": 1},
            "class_type": "EmptyLatentImage",
            "_meta": {"title": "Empty Latent"},
        },
        # ── IP-Adapter (style) ──
        "5": {
            "inputs": {"model": ["1", 0], "preset": "PLUS (high strength)"},
            "class_type": "IPAdapterUnifiedLoader",
            "_meta": {"title": "IP-Adapter Loader (Style)"},
        },
        "6": {
            "inputs": {"image": style_name, "upload": "image"},
            "class_type": "LoadImage",
            "_meta": {"title": "Load Style Image"},
        },
        "7": {
            "inputs": {
                "model": ["5", 0],
                "ipadapter": ["5", 1],
                "image": ["6", 0],
                "weight": ipadapter_weight,
                "start_at": 0.0,
                "end_at": 1.0,
                "weight_type": "style transfer",
            },
            "class_type": "IPAdapter",
            "_meta": {"title": "IP-Adapter Apply (Style)"},
        },
        # ── ControlNet OpenPose ──
        "8": {
            "inputs": {"image": pose_name, "upload": "image"},
            "class_type": "LoadImage",
            "_meta": {"title": "Load Pose Image"},
        },
        "9": {
            "inputs": {
                "image": ["8", 0],
                "hand_and_face": True,
                "detect_hand": True,
                "detect_body": True,
                "detect_face": True,
                "resolution": 512,
            },
            "class_type": "OpenposePreprocessor",
            "_meta": {"title": "OpenPose Preprocessor"},
        },
        "10": {
            "inputs": {"control_net_name": "control_v11p_sd15_openpose.safetensors"},
            "class_type": "ControlNetLoader",
            "_meta": {"title": "Load ControlNet"},
        },
        "11": {
            "inputs": {
                "strength": controlnet_strength,
                "conditioning": ["2", 0],
                "control_net": ["10", 0],
                "image": ["9", 0],
            },
            "class_type": "ControlNetApply",
            "_meta": {"title": "Apply ControlNet"},
        },
        # ── KSampler ──
        "12": {
            "inputs": {
                "seed": actual_seed,
                "steps": steps,
                "cfg": cfg,
                "sampler_name": sampler,
                "scheduler": scheduler,
                "denoise": 1.0,
                "model": ["7", 0],
                "positive": ["11", 0],
                "negative": ["3", 0],
                "latent_image": ["4", 0],
            },
            "class_type": "KSampler",
            "_meta": {"title": "KSampler"},
        },
        "13": {
            "inputs": {"samples": ["12", 0], "vae": ["1", 2]},
            "class_type": "VAEDecode",
            "_meta": {"title": "VAE Decode"},
        },
        "14": {
            "inputs": {"filename_prefix": "jarvis_gen", "images": ["13", 0]},
            "class_type": "SaveImage",
            "_meta": {"title": "Save Image"},
        },
    }


def _build_face_style_workflow(
    prompt: str,
    negative: str,
    checkpoint: str,
    face_image_path: str,
    style_image_path: str,
    width: int,
    height: int,
    seed: int,
    steps: int,
    cfg: float,
    ipadapter_weight: float,
) -> dict:
    """Build a dual IP-Adapter workflow: face consistency + style reference."""

    actual_seed = seed if seed > 0 else int(time.time() * 1000) % (2**31)
    face_name = Path(face_image_path).name
    style_name = Path(style_image_path).name
    sampler = "euler_ancestral"
    scheduler = "normal"

    return {
        "1": {
            "inputs": {"ckpt_name": checkpoint},
            "class_type": "CheckpointLoaderSimple",
            "_meta": {"title": "Load Checkpoint"},
        },
        "2": {
            "inputs": {"text": prompt, "clip": ["1", 1]},
            "class_type": "CLIPTextEncode",
            "_meta": {"title": "Positive Prompt"},
        },
        "3": {
            "inputs": {"text": negative, "clip": ["1", 1]},
            "class_type": "CLIPTextEncode",
            "_meta": {"title": "Negative Prompt"},
        },
        "4": {
            "inputs": {"width": width, "height": height, "batch_size": 1},
            "class_type": "EmptyLatentImage",
            "_meta": {"title": "Empty Latent"},
        },
        # ── IP-Adapter (face) ──
        "5": {
            "inputs": {"model": ["1", 0], "preset": "PLUS FACE (portraits)"},
            "class_type": "IPAdapterUnifiedLoader",
            "_meta": {"title": "IP-Adapter Loader (Face)"},
        },
        "6": {
            "inputs": {"image": face_name, "upload": "image"},
            "class_type": "LoadImage",
            "_meta": {"title": "Load Face Image"},
        },
        "7": {
            "inputs": {
                "model": ["5", 0],
                "ipadapter": ["5", 1],
                "image": ["6", 0],
                "weight": ipadapter_weight,
                "start_at": 0.0,
                "end_at": 1.0,
                "weight_type": "standard",
            },
            "class_type": "IPAdapter",
            "_meta": {"title": "IP-Adapter (Face)"},
        },
        # ── IP-Adapter (style) ──
        "8": {
            "inputs": {"model": ["7", 0], "preset": "PLUS (high strength)"},
            "class_type": "IPAdapterUnifiedLoader",
            "_meta": {"title": "IP-Adapter Loader (Style)"},
        },
        "9": {
            "inputs": {"image": style_name, "upload": "image"},
            "class_type": "LoadImage",
            "_meta": {"title": "Load Style Image"},
        },
        "10": {
            "inputs": {
                "model": ["8", 0],
                "ipadapter": ["8", 1],
                "image": ["9", 0],
                "weight": ipadapter_weight * 0.6,
                "start_at": 0.0,
                "end_at": 1.0,
                "weight_type": "style transfer",
            },
            "class_type": "IPAdapter",
            "_meta": {"title": "IP-Adapter (Style)"},
        },
        # ── KSampler ──
        "11": {
            "inputs": {
                "seed": actual_seed,
                "steps": steps,
                "cfg": cfg,
                "sampler_name": sampler,
                "scheduler": scheduler,
                "denoise": 1.0,
                "model": ["10", 0],
                "positive": ["2", 0],
                "negative": ["3", 0],
                "latent_image": ["4", 0],
            },
            "class_type": "KSampler",
            "_meta": {"title": "KSampler"},
        },
        "12": {
            "inputs": {"samples": ["11", 0], "vae": ["1", 2]},
            "class_type": "VAEDecode",
            "_meta": {"title": "VAE Decode"},
        },
        "13": {
            "inputs": {"filename_prefix": "jarvis_gen", "images": ["12", 0]},
            "class_type": "SaveImage",
            "_meta": {"title": "Save Image"},
        },
    }


def _submit_and_wait(workflow: dict, files: Optional[dict] = None) -> Optional[str]:
    """Submit a workflow to ComfyUI and wait for the result.

    Returns the output filename (from ComfyUI output dir), or None on failure.
    """
    client_id = str(uuid.uuid4())
    payload = {
        "prompt": workflow,
        "client_id": client_id,
    }

    try:
        with httpx.Client(timeout=300.0) as client:
            # Upload images if needed
            upload_files = {}
            if files:
                for node_id, filepath in files.items():
                    if filepath and Path(filepath).exists():
                        filename = Path(filepath).name
                        upload_files[node_id] = filepath
                        print(f"[ComfyUI] Uploading: {filename}")

            # Submit prompt
            # For file uploads, use multipart
            if upload_files:
                multipart = {
                    "prompt": (None, json.dumps(workflow), "application/json"),
                    "client_id": (None, client_id),
                }
                for node_id, filepath in upload_files.items():
                    filename = Path(filepath).name
                    # Read as binary and upload
                    with open(filepath, "rb") as f:
                        file_data = f.read()
                    # Base64 encode the image for inline upload
                    # We need to send the image data as part of the multipart
                    multipart[f"image_{node_id}"] = (filename, file_data, "image/png")

                # Actually, ComfyUI expects images to be uploaded separately
                # Let's first upload images, then submit prompt
                for node_id, filepath in upload_files.items():
                    filename = Path(filepath).name
                    with open(filepath, "rb") as f:
                        upload_resp = client.post(
                            f"{COMFYUI_URL}/upload/image",
                            files={"image": (filename, f, "image/png")},
                            timeout=30.0,
                        )
                    if upload_resp.status_code != 200:
                        print(f"[ComfyUI] Upload failed for {filename}: {upload_resp.status_code}")
                        return None
                    print(f"[ComfyUI] Uploaded: {filename}")

            # Submit prompt as JSON POST
            resp = client.post(
                f"{COMFYUI_URL}/prompt",
                json=payload,
                timeout=30.0,
            )

            if resp.status_code != 200:
                print(f"[ComfyUI] Prompt submission failed: {resp.status_code} {resp.text[:300]}")
                return None

            data = resp.json()
            prompt_id = data.get("prompt_id")
            if not prompt_id:
                print(f"[ComfyUI] No prompt_id in response: {data}")
                return None

            print(f"[ComfyUI] Submitted prompt: {prompt_id}")

            # Poll for completion
            max_wait = 300  # 5 minutes max
            poll_interval = 2  # seconds
            elapsed = 0

            while elapsed < max_wait:
                time.sleep(poll_interval)
                elapsed += poll_interval

                history_resp = client.get(
                    f"{COMFYUI_URL}/history/{prompt_id}",
                    timeout=10.0,
                )

                if history_resp.status_code != 200:
                    continue

                history = history_resp.json()
                if prompt_id not in history:
                    continue

                prompt_history = history[prompt_id]

                # Check status
                if prompt_history.get("status", {}).get("completed", True) is False:
                    continue

                # Completed — extract outputs
                outputs = prompt_history.get("outputs", {})
                if not outputs:
                    print(f"[ComfyUI] No outputs found in history")
                    return None

                # Find the first image output
                for node_id_str, node_output in outputs.items():
                    images = node_output.get("images", [])
                    if images:
                        img_info = images[0]
                        filename = img_info.get("filename", "")
                        subfolder = img_info.get("subfolder", "")
                        img_type = img_info.get("type", "output")
                        print(f"[ComfyUI] Generated: {filename}")
                        return filename

                print(f"[ComfyUI] Completed but no image in outputs: {list(outputs.keys())}")
                return None

            print(f"[ComfyUI] Timed out waiting for generation (>{max_wait}s)")
            return None

    except httpx.ConnectError:
        print("[ComfyUI] Connection refused — is ComfyUI running?")
        return None
    except Exception as e:
        print(f"[ComfyUI] Error: {e}")
        return None


def generate_image_comfyui(
    prompt: str,
    face_image: Optional[str] = None,
    reference_image: Optional[str] = None,
    pose_image: Optional[str] = None,
    model: str = "realistic",
    negative: str = "",
    width: int = 512,
    height: int = 768,
    seed: int = 0,
    steps: int = 25,
    cfg: float = 7.5,
    ipadapter_weight: float = 0.85,
    controlnet_strength: float = 0.8,
) -> dict:
    """Generate an image locally via ComfyUI.

    Args:
        prompt: Text description of what to generate.
        face_image: Path to a face reference image (keeps face consistent via IP-Adapter Face preset).
        reference_image: Path to a general reference image (style/composition guidance via IP-Adapter).
        pose_image: Path to a pose reference image (controls body pose via OpenPose ControlNet).
        model: Checkpoint name or key: realistic, dreamshaper, deliberate, anime.
        negative: Negative prompt (uses a good default if empty).
        width: Image width (default 512).
        height: Image height (default 768, portrait).
        seed: Random seed (0 = random).
        steps: Inference steps (default 25, more = higher quality but slower).
        cfg: CFG scale (default 7.5, higher = more prompt adherence).
        ipadapter_weight: Face/style influence strength (0-1, default 0.85).
        controlnet_strength: Pose influence strength (0-1, default 0.8).

    Returns:
        Dict with success status and file path to the generated image.
    """
    # Check ComfyUI
    error = _ensure_comfyui()
    if error:
        return {"success": False, "error": error}

    # Resolve checkpoint
    checkpoint = CHECKPOINTS.get(model.lower(), model)

    # Default negative
    if not negative:
        negative = NEGATIVE_PROMPT

    # Validate images
    if face_image and not Path(face_image).exists():
        return {"success": False, "error": f"Face image not found: {face_image}"}
    if reference_image and not Path(reference_image).exists():
        return {"success": False, "error": f"Reference image not found: {reference_image}"}
    if pose_image and not Path(pose_image).exists():
        return {"success": False, "error": f"Pose image not found: {pose_image}"}

    # Build mode label
    parts = []
    if face_image: parts.append("face")
    if reference_image: parts.append("ref")
    if pose_image: parts.append("pose")
    mode = "+".join(parts) if parts else "txt2img"

    print(f"[ComfyUI] Mode: {mode}")
    print(f"[ComfyUI] Model: {checkpoint}")
    print(f"[ComfyUI] Size: {width}x{height}")

    # Build the right workflow
    files_to_upload = {}

    if face_image and pose_image:
        workflow = _build_full_workflow(
            prompt, negative, checkpoint,
            face_image, pose_image,
            width, height, seed, steps, cfg,
            ipadapter_weight, controlnet_strength,
        )
        files_to_upload = {"6": face_image, "8": pose_image}
    elif reference_image and pose_image:
        workflow = _build_style_pose_workflow(
            prompt, negative, checkpoint,
            reference_image, pose_image,
            width, height, seed, steps, cfg,
            ipadapter_weight, controlnet_strength,
        )
        files_to_upload = {"6": reference_image, "8": pose_image}
    elif face_image and reference_image:
        workflow = _build_face_style_workflow(
            prompt, negative, checkpoint,
            face_image, reference_image,
            width, height, seed, steps, cfg,
            ipadapter_weight,
        )
        files_to_upload = {"6": face_image, "8": reference_image}
    elif reference_image:
        workflow = _build_ipadapter_workflow(
            prompt, negative, checkpoint,
            reference_image,
            width, height, seed, steps, cfg,
            ipadapter_weight,
            preset="PLUS (high strength)",
        )
        files_to_upload = {"6": reference_image}
        mode = "style_ref"
    elif face_image:
        workflow = _build_ipadapter_workflow(
            prompt, negative, checkpoint,
            face_image,
            width, height, seed, steps, cfg,
            ipadapter_weight,
        )
        files_to_upload = {"6": face_image}
        mode = "face"
    elif pose_image:
        workflow = _build_pose_workflow(
            prompt, negative, checkpoint,
            pose_image,
            width, height, seed, steps, cfg,
            controlnet_strength,
        )
        files_to_upload = {"5": pose_image}
        mode = "pose"
    else:
        workflow = _build_txt2img_workflow(
            prompt, negative, checkpoint,
            width, height, seed, steps, cfg,
        )
        mode = "txt2img"

    # Submit and wait
    print(f"[ComfyUI] Generating ({mode} mode)...")
    start_time = time.time()

    output_filename = _submit_and_wait(workflow, files_to_upload)

    elapsed = time.time() - start_time

    if not output_filename:
        return {"success": False, "error": "Generation failed or timed out"}

    # Copy from ComfyUI output to JARVIS output dir
    comfyui_output = Path("D:/Projects/ComfyUI/output") / output_filename
    if comfyui_output.exists():
        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        ext = output_filename.split(".")[-1] if "." in output_filename else "png"
        local_filename = f"comfyui_{mode}_{timestamp}.{ext}"
        local_path = _get_output_dir() / local_filename
        shutil.copy2(comfyui_output, local_path)
        print(f"[ComfyUI] Saved: {local_path} ({elapsed:.1f}s)")

        return {
            "success": True,
            "path": str(local_path),
            "filename": local_filename,
            "prompt": prompt,
            "mode": mode,
            "model": checkpoint,
            "size": f"{width}x{height}",
            "time_seconds": round(elapsed, 1),
        }
    else:
        return {
            "success": False,
            "error": f"Output file not found in ComfyUI output dir: {comfyui_output}",
        }


def get_comfyui_models() -> dict:
    """List available ComfyUI checkpoints and which models are loaded."""
    error = _ensure_comfyui()
    if error:
        return {"success": False, "error": error, "configured": list(CHECKPOINTS.keys())}

    try:
        with httpx.Client(timeout=10.0) as client:
            # Get object info to list available checkpoints
            resp = client.get(f"{COMFYUI_URL}/object_info/CheckpointLoaderSimple")
            if resp.status_code == 200:
                data = resp.json()
                ckpt_list = (
                    data.get("CheckpointLoaderSimple", {})
                    .get("input", {})
                    .get("required", {})
                    .get("ckpt_name", [[]])[0]
                )
                return {
                    "success": True,
                    "available_models": ckpt_list,
                    "preset_keys": list(CHECKPOINTS.keys()),
                    "presets": CHECKPOINTS,
                }

        return {"success": False, "error": "Could not fetch model list"}
    except Exception as e:
        return {"success": False, "error": str(e)}


def get_comfyui_status() -> dict:
    """Check if ComfyUI is running and get system info."""
    error = _ensure_comfyui()
    if error:
        return {"online": False, "error": error, "url": COMFYUI_URL}

    try:
        with httpx.Client(timeout=10.0) as client:
            resp = client.get(f"{COMFYUI_URL}/system_stats")
            stats = resp.json() if resp.status_code == 200 else {}

        return {
            "online": True,
            "url": COMFYUI_URL,
            "system": stats.get("system", {}),
            "devices": stats.get("devices", []),
        }
    except Exception:
        return {"online": False, "error": "Could not fetch system stats", "url": COMFYUI_URL}


def start_comfyui(comfyui_path: Optional[str] = None) -> dict:
    """Start the ComfyUI server if it's not already running.

    Launches ComfyUI as a background process. It may take 30-60 seconds
    to load models before it's ready to generate images.

    Args:
        comfyui_path: Path to ComfyUI installation (default: D:/Projects/ComfyUI)

    Returns:
        Status dict with process info or error.
    """
    import subprocess
    import platform as _platform

    # Check if already running
    status = get_comfyui_status()
    if status.get("online"):
        return {"success": True, "message": "ComfyUI is already running.", "url": COMFYUI_URL}

    if not comfyui_path:
        comfyui_path = "D:/Projects/ComfyUI"

    comfy_dir = Path(comfyui_path).resolve()
    if not comfy_dir.exists():
        return {"success": False, "error": f"ComfyUI not found at {comfy_dir}"}

    main_py = comfy_dir / "main.py"
    if not main_py.exists():
        return {"success": False, "error": f"main.py not found in {comfy_dir}. Is ComfyUI installed correctly?"}

    try:
        is_win = _platform.system() == "Windows"

        if is_win:
            # Windows: spawn in new console window so user can see logs
            process = subprocess.Popen(
                ["python", str(main_py)],
                cwd=str(comfy_dir),
                creationflags=subprocess.CREATE_NEW_CONSOLE,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
            )
        else:
            process = subprocess.Popen(
                ["python", str(main_py)],
                cwd=str(comfy_dir),
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
                start_new_session=True,
            )

        return {
            "success": True,
            "message": f"ComfyUI starting (PID: {process.pid}). It may take 30-60 seconds to load models.",
            "url": COMFYUI_URL,
            "pid": process.pid,
        }
    except Exception as e:
        return {"success": False, "error": str(e)}


def stop_comfyui() -> dict:
    """Stop the ComfyUI server if it is running.

    Kills the ComfyUI Python process. Use with caution — any in-progress
    generations will be lost.

    Returns:
        Status dict.
    """
    import subprocess
    import platform as _platform

    status = get_comfyui_status()
    if not status.get("online"):
        return {"success": True, "message": "ComfyUI is not running."}

    try:
        is_win = _platform.system() == "Windows"

        if is_win:
            # Windows: find and kill process listening on port 8188
            result = subprocess.run(
                ["netstat", "-ano"],
                capture_output=True, text=True, timeout=10
            )
            for line in result.stdout.splitlines():
                if ":8188" in line and "LISTENING" in line:
                    parts = line.strip().split()
                    pid = parts[-1]
                    subprocess.run(
                        ["taskkill", "/F", "/PID", pid],
                        capture_output=True, timeout=10
                    )
                    return {"success": True, "message": f"ComfyUI stopped (PID {pid})."}
            return {"success": True, "message": "ComfyUI process not found on port 8188."}
        else:
            subprocess.run(["pkill", "-f", "ComfyUI/main.py"], timeout=10)
            return {"success": True, "message": "ComfyUI stopped."}

    except Exception as e:
        return {"success": False, "error": str(e)}
