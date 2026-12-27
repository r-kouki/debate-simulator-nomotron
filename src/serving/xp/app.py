"""The FastAPI application: startup, CORS and the routes."""

from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from src.serving.xp import crews, debates as debate_routes, lessons, system
from src.serving.xp.store import RUNS_DIR, debates, load_debate_history


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Startup and shutdown events."""
    # Load saved debates on startup
    for saved_debate in load_debate_history():
        debates[saved_debate.id] = saved_debate
    print(f"Loaded {len(debates)} debates from history")

    # Preload CrewAI models in memory for faster debate startup
    if crews.CREWAI_AVAILABLE:
        print("\n" + "="*60)
        print("PRELOADING CREWAI MODELS...")
        print("="*60)
        try:
            crews.preloaded_crew = crews.DebateCrew(
                use_internet=False,  # Can be changed per debate
                output_dir=RUNS_DIR,
                verbose=True,
            )
            # Trigger lazy model loading
            _ = crews.preloaded_crew.model_manager
            print("✓ Models preloaded successfully!")
            print("="*60 + "\n")
        except Exception as e:
            print(f"✗ Failed to preload models: {e}")
            print("Debates will load models on demand.")
            print("="*60 + "\n")
            crews.preloaded_crew = None

    yield

    # Cleanup on shutdown
    print("Shutting down...")
    if crews.preloaded_crew and crews.preloaded_crew._model_manager:
        print("Unloading models...")
        # Models will be automatically garbage collected


app = FastAPI(
    title="Debate Simulator XP API",
    description="Backend API for the Windows XP-themed Debate Simulator",
    version="1.0.0",
    lifespan=lifespan,
)

# CORS middleware
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],  # Configure appropriately in production
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(system.router)
app.include_router(debate_routes.router)
app.include_router(lessons.router)
