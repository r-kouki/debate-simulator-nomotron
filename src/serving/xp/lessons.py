"""Lessons: write them with TeacherCrew, follow them live, list them."""

import asyncio
import json
import uuid
from datetime import datetime
from typing import AsyncGenerator, List

from fastapi import APIRouter, BackgroundTasks, HTTPException
from fastapi.responses import StreamingResponse

from src.serving.xp import crews
from src.serving.xp.models import LessonRequest, LessonResponse, LessonSection, LessonSession
from src.serving.xp.store import LESSONS_DIR, lesson_progress_queues, lessons

router = APIRouter()


async def run_teacher_lesson(lesson_id: str, request: LessonRequest):
    """Run lesson generation using TeacherCrew in background."""
    lesson = lessons.get(lesson_id)
    if not lesson:
        print(f"[ERROR] Lesson {lesson_id} not found")
        return

    queue = lesson_progress_queues.get(lesson_id)

    print(f"\n{'='*60}")
    print(f"STARTING LESSON GENERATION: {lesson_id}")
    print(f"Topic: {request.topic}")
    print(f"Level: {request.detail_level}")
    print(f"{'='*60}\n")

    async def send_progress(step: str, progress: float, message: str):
        """Send lesson progress update."""
        lesson.current_step = step
        lesson.progress = progress
        print(f"  [{step}] {progress:.1f}% - {message}")

        if queue:
            await queue.put({
                "type": "lesson_progress",
                "lesson_id": lesson_id,
                "status": lesson.status,
                "step": step,
                "progress": progress,
                "message": message,
            })

    try:
        lesson.status = "running"
        # Send lesson_started event so frontend can set topic and status
        if queue:
            await queue.put({
                "type": "lesson_started",
                "lesson_id": lesson_id,
                "topic": request.topic,
                "status": "running",
            })
        await send_progress("Initializing", 0, "Loading TeacherCrew...")

        # Use preloaded teacher crew or create new one
        if crews.TEACHER_AVAILABLE:
            teacher = crews.preloaded_teacher_crew
            if teacher is None:
                await send_progress("Loading", 10, "Creating TeacherCrew instance...")
                teacher = crews.TeacherCrew(
                    use_internet=request.use_internet,
                    output_dir=LESSONS_DIR,
                    verbose=True,
                )
            else:
                if request.use_internet:
                    teacher.enable_internet()
                else:
                    teacher.disable_internet()

            await send_progress("Researching", 20, "Gathering research on topic...")

            # Run teaching in thread pool
            import concurrent.futures
            loop = asyncio.get_event_loop()

            with concurrent.futures.ThreadPoolExecutor() as executor:
                result = await loop.run_in_executor(
                    executor,
                    teacher.teach,
                    request.topic,
                    request.detail_level,
                )

            await send_progress("Generating", 80, "Structuring lesson content...")

            # Convert result to our model
            lesson.domain = result.domain
            lesson.lesson = LessonSection(
                topic=result.lesson.topic,
                overview=result.lesson.overview,
                key_concepts=result.lesson.key_concepts or [],
                examples=result.lesson.examples or [],
                quiz_questions=result.lesson.quiz_questions or [],
            )
            lesson.end_time = datetime.now().isoformat()
            lesson.progress = 100
            lesson.current_step = "Completed"

            # Send completion progress (while status is still "running" so SSE doesn't close)
            await send_progress("Completed", 100, "Lesson generation complete!")

            # Now send the lesson_complete event with the lesson data
            # This will trigger SSE stream to close after client receives the lesson
            lesson.status = "completed"
            if queue:
                await queue.put({
                    "type": "lesson_complete",
                    "lesson_id": lesson_id,
                    "status": "completed",
                    "lesson": lesson.lesson.model_dump() if lesson.lesson else None,
                })
        else:
            raise Exception(f"TeacherCrew not available: {crews.TEACHER_ERROR}")

    except Exception as e:
        import traceback
        print(f"[ERROR] Lesson generation failed: {e}")
        traceback.print_exc()

        lesson.status = "error"
        lesson.error = str(e)

        if queue:
            await queue.put({
                "type": "error",
                "lesson_id": lesson_id,
                "status": "error",
                "message": str(e),
            })


@router.post("/api/lessons", response_model=LessonResponse)
async def create_lesson(request: LessonRequest, background_tasks: BackgroundTasks):
    """Create and generate a new lesson using TeacherCrew."""
    if not crews.TEACHER_AVAILABLE:
        raise HTTPException(
            status_code=503,
            detail=f"TeacherCrew is not available: {crews.TEACHER_ERROR}"
        )

    lesson_id = f"lesson-{uuid.uuid4().hex[:12]}"

    lesson = LessonSession(
        id=lesson_id,
        topic=request.topic,
        domain="unknown",  # Will be determined during generation
        detail_level=request.detail_level,
        status="pending",
        start_time=datetime.now().isoformat(),
    )

    lessons[lesson_id] = lesson
    lesson_progress_queues[lesson_id] = asyncio.Queue()

    # Start lesson generation in background
    background_tasks.add_task(run_teacher_lesson, lesson_id, request)

    return LessonResponse(
        id=lesson_id,
        status="created",
        message="Lesson created and generation starting..."
    )


@router.get("/api/lessons/{lesson_id}", response_model=LessonSession)
async def get_lesson(lesson_id: str):
    """Get lesson details."""
    if lesson_id not in lessons:
        raise HTTPException(status_code=404, detail="Lesson not found")
    return lessons[lesson_id]


@router.get("/api/lessons", response_model=List[LessonSession])
async def list_lessons(limit: int = 50, offset: int = 0):
    """List all lessons with pagination."""
    all_lessons = list(lessons.values())
    all_lessons.sort(key=lambda l: l.start_time, reverse=True)
    return all_lessons[offset:offset + limit]


@router.get("/api/lessons/{lesson_id}/stream")
async def stream_lesson_progress(lesson_id: str):
    """Server-Sent Events stream for real-time lesson generation progress."""
    if lesson_id not in lessons:
        raise HTTPException(status_code=404, detail="Lesson not found")

    async def event_stream() -> AsyncGenerator[str, None]:
        queue = lesson_progress_queues.get(lesson_id)
        if not queue:
            queue = asyncio.Queue()
            lesson_progress_queues[lesson_id] = queue

        try:
            while True:
                try:
                    progress = await asyncio.wait_for(queue.get(), timeout=30)
                    yield f"data: {json.dumps(progress)}\n\n"

                    if progress.get("status") in ["completed", "error"]:
                        break
                except asyncio.TimeoutError:
                    # Send keepalive
                    yield ": keepalive\n\n"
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
