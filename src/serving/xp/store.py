"""Debates and lessons in memory, and the finished ones on disk under runs/."""

import asyncio
import json
from datetime import datetime
from pathlib import Path
from typing import List

from src.serving.xp.models import AdapterInfo, DebateArgument, DebateSession, JudgeScore, LessonSession

PROJECT_ROOT = Path(__file__).resolve().parents[3]


debates: dict[str, DebateSession] = {}
debate_progress_queues: dict[str, asyncio.Queue] = {}

# Lessons storage
lessons: dict[str, LessonSession] = {}
lesson_progress_queues: dict[str, asyncio.Queue] = {}

# Runs directories for persisting results
RUNS_DIR = PROJECT_ROOT / "runs" / "debates"
RUNS_DIR.mkdir(parents=True, exist_ok=True)
LESSONS_DIR = PROJECT_ROOT / "runs" / "lessons"
LESSONS_DIR.mkdir(parents=True, exist_ok=True)


def get_adapters() -> List[AdapterInfo]:
    """Get list of available domain adapters."""
    adapters_dir = PROJECT_ROOT / "models" / "adapters"
    adapters = []

    if adapters_dir.exists():
        for domain_dir in adapters_dir.iterdir():
            if domain_dir.is_dir():
                adapters.append(AdapterInfo(
                    id=domain_dir.name,
                    name=domain_dir.name.title(),
                    domain=domain_dir.name,
                    description=f"Domain adapter for {domain_dir.name} topics",
                    path=str(domain_dir)
                ))

    # Add fallback if no adapters found
    if not adapters:
        for domain in ["general", "education", "medicine", "ecology", "debate"]:
            adapters.append(AdapterInfo(
                id=domain,
                name=domain.title(),
                domain=domain,
                description=f"Domain adapter for {domain} topics",
                path=""
            ))

    return adapters


def save_debate_result(debate: DebateSession):
    """Save debate result to filesystem."""
    debate_dir = RUNS_DIR / debate.id
    debate_dir.mkdir(exist_ok=True)

    with open(debate_dir / "result.json", "w") as f:
        json.dump(debate.model_dump(), f, indent=2)


def load_debate_history() -> List[DebateSession]:
    """Load debate history from filesystem with backward compatibility."""
    history = []

    for debate_dir in RUNS_DIR.iterdir():
        if debate_dir.is_dir():
            result_file = debate_dir / "result.json"
            if result_file.exists():
                try:
                    with open(result_file) as f:
                        data = json.load(f)

                    # Handle old format (from original run_debate_crew.py)
                    if "id" not in data:
                        # Migrate old format to new format
                        debate_id = debate_dir.name

                        # Convert arguments from strings to DebateArgument objects
                        pro_arguments = []
                        for i, arg_text in enumerate(data.get("pro_arguments", [])):
                            if isinstance(arg_text, str):
                                pro_arguments.append(DebateArgument(
                                    side="pro",
                                    round=i + 1,
                                    content=arg_text,
                                    timestamp=datetime.now().isoformat()
                                ))
                            else:
                                # Already in new format
                                pro_arguments.append(DebateArgument(**arg_text))

                        con_arguments = []
                        for i, arg_text in enumerate(data.get("con_arguments", [])):
                            if isinstance(arg_text, str):
                                con_arguments.append(DebateArgument(
                                    side="con",
                                    round=i + 1,
                                    content=arg_text,
                                    timestamp=datetime.now().isoformat()
                                ))
                            else:
                                # Already in new format
                                con_arguments.append(DebateArgument(**arg_text))

                        # Convert judge score
                        judge_data = data.get("judge", {})
                        judge_score = None
                        if judge_data:
                            judge_score = JudgeScore(
                                winner=judge_data.get("winner", "tie"),
                                pro_score=float(judge_data.get("pro_score", 0)),
                                con_score=float(judge_data.get("con_score", 0)),
                                reasoning=judge_data.get("reasoning", ""),
                                fact_check_passed=True  # Assume passed for old debates
                            )

                        # Create migrated session
                        migrated = DebateSession(
                            id=debate_id,
                            topic=data.get("topic", "Unknown"),
                            domain=data.get("domain", "general"),
                            rounds=data.get("rounds", 2),
                            status="completed",
                            start_time=datetime.now().isoformat(),
                            end_time=datetime.now().isoformat(),
                            current_round=data.get("rounds", 2),
                            current_step="Completed",
                            progress=100,
                            pro_arguments=pro_arguments,
                            con_arguments=con_arguments,
                            judge_score=judge_score,
                        )
                        history.append(migrated)
                    else:
                        # New format - load directly
                        history.append(DebateSession(**data))

                except Exception as e:
                    print(f"Warning: Failed to load debate from {debate_dir}: {e}")
                    continue

    # Sort by start time descending
    history.sort(key=lambda d: d.start_time, reverse=True)
    return history
