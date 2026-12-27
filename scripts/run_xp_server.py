#!/usr/bin/env python3
"""
Starts the API server of the Windows XP-themed Debate Simulator frontend, on port 5040.
The code is in src/serving/xp/.
"""

import sys
from pathlib import Path

# Add project root to path
PROJECT_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(PROJECT_ROOT))

from src.serving.xp import crews
from src.serving.xp.app import app  # noqa: F401  (uvicorn loads "run_xp_server:app")
from src.serving.xp.store import LESSONS_DIR, RUNS_DIR

if __name__ == "__main__":
    import uvicorn

    print("=" * 60)
    print("Debate Simulator XP - API Server")
    print("=" * 60)
    print(f"CrewAI Available: {crews.CREWAI_AVAILABLE}")
    print(f"TeacherCrew Available: {crews.TEACHER_AVAILABLE}")
    print(f"Project Root: {PROJECT_ROOT}")
    print(f"Runs Directory: {RUNS_DIR}")
    print(f"Lessons Directory: {LESSONS_DIR}")
    print(f"Server Port: 5040")
    print("=" * 60)

    uvicorn.run(
        "run_xp_server:app",
        host="0.0.0.0",
        port=5040,
        reload=True,
        reload_dirs=[str(PROJECT_ROOT / "src" / "serving")],
    )
