"""Health, CrewAI status, settings and the list of domain adapters."""

import os
import subprocess
import sys
from typing import List

from fastapi import APIRouter

from src.serving.xp import crews
from src.serving.xp.models import AdapterInfo, Settings
from src.serving.xp.store import debates, get_adapters

router = APIRouter()
settings: Settings = Settings()


@router.get("/api/health")
async def health_check():
    """Health check endpoint."""
    return {
        "status": "healthy" if crews.CREWAI_AVAILABLE else "degraded",
        "crewai_available": crews.CREWAI_AVAILABLE,
        "crewai_error": crews.CREWAI_ERROR,
        "debates_count": len(debates),
    }


@router.get("/api/crewai/status")
async def crewai_status():
    """Get detailed CrewAI status information."""
    status = {
        "available": crews.CREWAI_AVAILABLE,
        "error": crews.CREWAI_ERROR,
        "packages": {},
        "gpu": None,
        "venv_active": os.environ.get("VIRTUAL_ENV") is not None,
        "python_version": sys.version,
    }

    # Check package versions
    try:
        import pkg_resources
        packages_to_check = [
            "crewai", "openai", "pydantic", "transformers",
            "torch", "peft", "tokenizers"
        ]
        for pkg in packages_to_check:
            try:
                version = pkg_resources.get_distribution(pkg).version
                status["packages"][pkg] = {"installed": True, "version": version}
            except pkg_resources.DistributionNotFound:
                status["packages"][pkg] = {"installed": False, "version": None}
    except Exception as e:
        status["packages_error"] = str(e)

    # Check GPU status
    try:
        result = subprocess.run(
            ["nvidia-smi", "--query-gpu=name,memory.total,memory.used,memory.free",
             "--format=csv,noheader,nounits"],
            capture_output=True, text=True, timeout=5
        )
        if result.returncode == 0:
            parts = result.stdout.strip().split(", ")
            if len(parts) >= 4:
                status["gpu"] = {
                    "name": parts[0],
                    "memory_total_mb": int(float(parts[1])),
                    "memory_used_mb": int(float(parts[2])),
                    "memory_free_mb": int(float(parts[3])),
                }
    except Exception:
        status["gpu"] = None

    # Check if vLLM server is running (could cause conflicts)
    try:
        import requests
        resp = requests.get("http://localhost:8000/health", timeout=1)
        status["vllm_server_running"] = resp.status_code == 200
    except Exception:
        status["vllm_server_running"] = False

    return status


@router.get("/api/settings", response_model=Settings)
async def get_settings():
    """Get current settings."""
    return settings


@router.put("/api/settings", response_model=Settings)
async def update_settings(new_settings: Settings):
    """Update settings."""
    global settings
    settings = new_settings
    return settings


@router.get("/api/adapters", response_model=List[AdapterInfo])
async def list_adapters():
    """List available domain adapters."""
    return get_adapters()
