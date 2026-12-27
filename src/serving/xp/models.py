"""What the XP API receives and sends."""

from typing import List, Optional

from pydantic import BaseModel, Field


class DebateRequest(BaseModel):
    topic: str
    rounds: int = Field(default=2, ge=1, le=5)
    use_internet: bool = False
    recommend_guests: bool = False
    domain: Optional[str] = "auto"
    adapter: Optional[str] = "auto"
    mode: Optional[str] = "ai_vs_ai"  # 'ai_vs_ai' or 'human_vs_ai'
    human_side: Optional[str] = "pro"  # 'pro' or 'con' when mode='human_vs_ai'


class DebateResponse(BaseModel):
    id: str
    status: str
    message: str


class DebateArgument(BaseModel):
    side: str  # 'pro' or 'con'
    round: int
    content: str
    timestamp: str


class JudgeScore(BaseModel):
    winner: str  # 'pro', 'con', or 'tie'
    pro_score: float  # Changed from int to float
    con_score: float  # Changed from int to float
    reasoning: str
    fact_check_passed: bool


class DebateSession(BaseModel):
    id: str
    topic: str
    domain: str
    rounds: int
    status: str  # 'pending', 'running', 'completed', 'error', 'stopped'
    start_time: str
    end_time: Optional[str] = None
    current_round: int = 0
    current_step: str = "Initializing"
    progress: float = 0
    pro_arguments: List[DebateArgument] = []
    con_arguments: List[DebateArgument] = []
    current_argument: Optional[str] = None
    judge_score: Optional[JudgeScore] = None
    error: Optional[str] = None


class Settings(BaseModel):
    wallpaper: str = "bliss"
    theme: str = "bliss"
    default_rounds: int = 2
    use_internet: bool = False
    recommend_guests: bool = False
    auto_save_results: bool = True
    window_animation: bool = True
    sound_effects: bool = True
    api_endpoint: str = "http://localhost:8001/api"
    debug_mode: bool = False


class AdapterInfo(BaseModel):
    id: str
    name: str
    domain: str
    description: str
    path: str


class HumanTurnRequest(BaseModel):
    """Request body for submitting a human argument."""
    argument: str


class LessonRequest(BaseModel):
    """Request body for creating a new lesson."""
    topic: str
    detail_level: str = "intermediate"  # beginner, intermediate, advanced
    use_internet: bool = True


class LessonResponse(BaseModel):
    """Response when a lesson is created."""
    id: str
    status: str
    message: str


class LessonSection(BaseModel):
    """Structured lesson content."""
    topic: str
    overview: str
    key_concepts: List[str] = []
    examples: List[str] = []
    quiz_questions: List[str] = []


class LessonSession(BaseModel):
    """A lesson session with status and content."""
    id: str
    topic: str
    domain: str
    detail_level: str
    status: str  # 'pending', 'running', 'completed', 'error'
    start_time: str
    end_time: Optional[str] = None
    progress: float = 0
    current_step: str = "Initializing"
    lesson: Optional[LessonSection] = None
    error: Optional[str] = None
