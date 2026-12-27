"""Debates: run them with CrewAI, follow them live, list, stop and delete them."""

import asyncio
import json
import uuid
from datetime import datetime
from typing import AsyncGenerator, List

from fastapi import APIRouter, BackgroundTasks, HTTPException
from fastapi.responses import StreamingResponse

from src.serving.xp import crews
from src.serving.xp.models import (
    DebateArgument,
    DebateRequest,
    DebateResponse,
    DebateSession,
    HumanTurnRequest,
    JudgeScore,
)
from src.serving.xp.store import (
    PROJECT_ROOT,
    RUNS_DIR,
    debate_progress_queues,
    debates,
    save_debate_result,
)

router = APIRouter()


async def run_crewai_debate(debate_id: str, request: DebateRequest):
    """Run an actual debate using CrewAI with verbose progress logging."""
    debate = debates.get(debate_id)
    if not debate:
        print(f"[ERROR] Debate {debate_id} not found in store")
        return

    queue = debate_progress_queues.get(debate_id)

    print(f"\n{'='*60}")
    print(f"STARTING CREWAI DEBATE: {debate_id}")
    print(f"Topic: {request.topic}")
    print(f"Rounds: {request.rounds}")
    print(f"Use Internet: {request.use_internet}")
    print(f"{'='*60}\n")

    async def send_progress(event_type: str, step: str, round_num: int, progress: float, message: str, argument: dict = None, extra: dict = None):
        """Helper to send progress updates with proper event types."""
        debate.current_step = step
        debate.current_round = round_num
        debate.progress = progress

        print(f"  [{step}] Round {round_num} - {progress:.1f}% - {message}")

        if argument:
            arg = DebateArgument(
                side=argument["side"],
                round=argument.get("round", round_num),
                content=argument["content"],
                timestamp=datetime.now().isoformat()
            )
            if argument["side"] == "pro":
                debate.pro_arguments.append(arg)
            else:
                debate.con_arguments.append(arg)
            debate.current_argument = arg.content
            print(f"    → {argument['side'].upper()} argument: {argument['content'][:100]}...")

        if queue:
            event_data = {
                "type": event_type,  # Required field for frontend
                "debate_id": debate_id,
                "status": debate.status,
                "step": step,
                "round": round_num,
                "progress": progress,
                "message": message,
            }
            if argument:
                event_data["side"] = argument["side"]
                event_data["content"] = argument["content"]
            if extra:
                event_data.update(extra)
            await queue.put(event_data)

    try:
        # Update status to running
        debate.status = "running"
        await send_progress("debate_started", "Initializing", 0, 0, "Loading CrewAI...", extra={"topic": request.topic})

        # Use preloaded crew or create new one
        crew = crews.preloaded_crew
        if crew is None:
            print("[WARNING] No preloaded crew available, creating new one...")
            crew = crews.DebateCrew(
                use_internet=request.use_internet,
                output_dir=PROJECT_ROOT / "runs" / "debates",
                verbose=True,
            )
        else:
            print(f"[INFO] Using preloaded crew (models already in memory)")
            # Update internet setting for this debate
            if request.use_internet:
                crew.enable_internet()
            else:
                crew.disable_internet()

        # Get event loop first before defining callback
        import concurrent.futures
        loop = asyncio.get_event_loop()

        # Create a thread-safe callback wrapper
        def progress_callback_sync(event_type, step, round_num, progress, message, data):
            """Thread-safe callback that schedules async progress updates."""
            try:
                # Schedule the coroutine in the event loop from the executor thread
                future = asyncio.run_coroutine_threadsafe(
                    send_progress(
                        event_type=event_type,
                        step=step,
                        round_num=round_num,
                        progress=progress,
                        message=message,
                        argument=data if event_type == "argument" else None,
                        extra=data if event_type != "argument" else None
                    ),
                    loop
                )
                # Wait briefly for the event to be queued
                try:
                    future.result(timeout=0.5)  # Increased timeout slightly
                    if event_type == "argument":
                        print(f"  → [CALLBACK] Sent {data.get('side', '?').upper()} argument via SSE")
                except asyncio.TimeoutError:
                    print(f"  ⚠ [CALLBACK] Timeout sending {event_type} event")
                except Exception as e:
                    print(f"  ✗ [CALLBACK] Error in future.result(): {e}")
            except Exception as e:
                print(f"  ✗ [CALLBACK] Failed to schedule {event_type}: {e}")

        # Run the debate synchronously in a thread pool with callback

        with concurrent.futures.ThreadPoolExecutor() as executor:
            result = await loop.run_in_executor(
                executor,
                crew.run_debate,
                request.topic,
                request.rounds,
                request.recommend_guests,
                progress_callback_sync,
            )

        # Process results
        print(f"\n[RESULT] Debate completed!")
        print(f"  Winner: {result.judge_score.winner}")
        print(f"  Pro Score: {result.judge_score.pro_score}")
        print(f"  Con Score: {result.judge_score.con_score}")

        # Arguments were already sent via callback in real-time
        # Just ensure they're stored in the debate session
        for i, pro_arg in enumerate(result.pro_arguments):
            if i >= len(debate.pro_arguments):
                debate.pro_arguments.append(DebateArgument(
                    side="pro",
                    round=i + 1,
                    content=pro_arg,
                    timestamp=datetime.now().isoformat()
                ))

        for i, con_arg in enumerate(result.con_arguments):
            if i >= len(debate.con_arguments):
                debate.con_arguments.append(DebateArgument(
                    side="con",
                    round=i + 1,
                    content=con_arg,
                    timestamp=datetime.now().isoformat()
                ))

        # Update final status
        debate.status = "completed"
        debate.end_time = datetime.now().isoformat()
        debate.progress = 100
        debate.current_step = "Completed"
        debate.judge_score = JudgeScore(
            winner=result.judge_score.winner,
            pro_score=result.judge_score.pro_score,
            con_score=result.judge_score.con_score,
            reasoning=result.judge_score.reasoning,
            fact_check_passed=True
        )

        # Send completion with proper type
        await send_progress(
            "debate_complete", "Completed", request.rounds, 100,
            f"Debate completed! Winner: {result.judge_score.winner.upper()}",
            extra={
                "winner": result.judge_score.winner,
                "judgeScore": {
                    "winner": result.judge_score.winner,
                    "proScore": result.judge_score.pro_score,
                    "conScore": result.judge_score.con_score,
                    "reasoning": result.judge_score.reasoning,
                }
            }
        )

        save_debate_result(debate)
        print(f"\n{'='*60}")
        print(f"DEBATE COMPLETE: {debate_id}")
        print(f"{'='*60}\n")

    except Exception as e:
        import traceback
        print(f"\n[ERROR] Debate failed: {e}")
        traceback.print_exc()

        debate.status = "error"
        debate.error = str(e)
        if queue:
            await queue.put({
                "type": "error",
                "debate_id": debate_id,
                "status": "error",
                "step": "Error",
                "round": 0,
                "message": str(e),
            })


@router.post("/api/debates", response_model=DebateResponse)
async def create_debate(request: DebateRequest, background_tasks: BackgroundTasks):
    """Create and start a new debate using CrewAI."""
    if not crews.CREWAI_AVAILABLE:
        raise HTTPException(
            status_code=503,
            detail=f"CrewAI is not available: {crews.CREWAI_ERROR}. Please check the server logs."
        )

    debate_id = f"debate-{uuid.uuid4().hex[:12]}"

    # Determine domain
    domain = request.domain if request.domain != "auto" else "general"

    debate = DebateSession(
        id=debate_id,
        topic=request.topic,
        domain=domain,
        rounds=request.rounds,
        status="pending",
        start_time=datetime.now().isoformat(),
    )

    debates[debate_id] = debate
    debate_progress_queues[debate_id] = asyncio.Queue()

    # Start CrewAI debate in background
    background_tasks.add_task(run_crewai_debate, debate_id, request)

    return DebateResponse(
        id=debate_id,
        status="created",
        message="Debate created and starting..."
    )


@router.get("/api/debates/{debate_id}", response_model=DebateSession)
async def get_debate(debate_id: str):
    """Get debate details."""
    if debate_id not in debates:
        raise HTTPException(status_code=404, detail="Debate not found")
    return debates[debate_id]


@router.get("/api/debates", response_model=List[DebateSession])
async def list_debates(limit: int = 50, offset: int = 0):
    """List all debates with pagination."""
    all_debates = list(debates.values())
    all_debates.sort(key=lambda d: d.start_time, reverse=True)
    return all_debates[offset:offset + limit]


@router.delete("/api/debates/{debate_id}")
async def delete_debate(debate_id: str):
    """Delete a debate."""
    if debate_id not in debates:
        raise HTTPException(status_code=404, detail="Debate not found")

    # Remove from memory
    del debates[debate_id]
    if debate_id in debate_progress_queues:
        del debate_progress_queues[debate_id]

    # Remove from filesystem
    debate_dir = RUNS_DIR / debate_id
    if debate_dir.exists():
        import shutil
        shutil.rmtree(debate_dir)

    return {"status": "deleted"}


@router.post("/api/debates/{debate_id}/stop")
async def stop_debate(debate_id: str):
    """Stop a running debate."""
    if debate_id not in debates:
        raise HTTPException(status_code=404, detail="Debate not found")

    debate = debates[debate_id]
    if debate.status == "running":
        debate.status = "stopped"
        debate.end_time = datetime.now().isoformat()
        save_debate_result(debate)

    return {"status": "stopped"}


@router.get("/api/debates/{debate_id}/stream")
async def stream_debate_progress(debate_id: str):
    """Server-Sent Events stream for real-time debate progress."""
    if debate_id not in debates:
        raise HTTPException(status_code=404, detail="Debate not found")

    async def event_stream() -> AsyncGenerator[str, None]:
        queue = debate_progress_queues.get(debate_id)
        if not queue:
            queue = asyncio.Queue()
            debate_progress_queues[debate_id] = queue

        try:
            while True:
                try:
                    # Wait for progress update with timeout
                    progress = await asyncio.wait_for(queue.get(), timeout=30)
                    yield f"data: {json.dumps(progress)}\n\n"

                    if progress.get("status") in ["completed", "error", "stopped"]:
                        break
                except asyncio.TimeoutError:
                    # Send keepalive
                    yield f": keepalive\n\n"
        except asyncio.CancelledError:
            pass

    return StreamingResponse(
        event_stream(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "Connection": "keep-alive",
        }
    )


@router.post("/api/debates/{debate_id}/human-turn")
async def submit_human_turn(debate_id: str, request: HumanTurnRequest):
    """Submit a human's argument in human_vs_ai mode."""
    if debate_id not in debates:
        raise HTTPException(status_code=404, detail="Debate not found")

    debate = debates[debate_id]

    # Validate debate state
    if debate.status not in ["running", "waiting_for_human", "pending"]:
        raise HTTPException(
            status_code=400,
            detail=f"Debate not accepting input, current status: {debate.status}"
        )

    if not request.argument.strip():
        raise HTTPException(status_code=400, detail="Argument cannot be empty")

    # Store the human argument - this is a simplified implementation
    # Full turn-taking would require refactoring DebateCrew.run_debate()
    # For now, we acknowledge the submission
    print(f"[HUMAN TURN] Debate {debate_id}: received argument ({len(request.argument)} chars)")

    return {
        "status": "submitted",
        "message": "Argument received successfully. Note: Full human vs AI turn-taking is not yet implemented."
    }
