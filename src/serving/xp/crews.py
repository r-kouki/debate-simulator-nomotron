"""The CrewAI crews. The server also starts without them, and then answers 503 to new debates and lessons."""


# Import CrewAI components
try:
    from src.crew.debate_crew import DebateCrew
    CREWAI_AVAILABLE = True
    CREWAI_ERROR = None
except ImportError as e:
    CREWAI_AVAILABLE = False
    CREWAI_ERROR = str(e)
    print(f"ERROR: CrewAI not available: {e}")
except Exception as e:
    CREWAI_AVAILABLE = False
    CREWAI_ERROR = str(e)
    print(f"ERROR: Failed to import CrewAI: {e}")

# Import TeacherCrew for lesson generation
try:
    from src.crew.teacher_crew import TeacherCrew
    TEACHER_AVAILABLE = True
    TEACHER_ERROR = None
except ImportError as e:
    TEACHER_AVAILABLE = False
    TEACHER_ERROR = str(e)
    print(f"WARNING: TeacherCrew not available: {e}")
except Exception as e:
    TEACHER_AVAILABLE = False
    TEACHER_ERROR = str(e)
    print(f"WARNING: Failed to import TeacherCrew: {e}")


# Loaded once at startup (see app.lifespan), so that debates start faster
preloaded_crew = None
preloaded_teacher_crew = None
