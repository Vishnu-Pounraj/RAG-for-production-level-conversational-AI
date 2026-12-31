from pydantic import BaseModel, Field
from typing import Any, Dict, List, Literal, Optional, Union


class ChatMessageTurn(BaseModel):
    role: Literal["user", "assistant"]
    content: str = Field(..., min_length=1, max_length=4000)


class ChatRequest(BaseModel):
    query: str = Field(..., min_length=2, max_length=500, description="User question")
    user_id: Optional[Union[str, int]] = Field(default=None, description="User or student identifier")
    session_id: Optional[str] = Field(default=None, description="Conversation session identifier")
    request_id: Optional[str] = Field(default=None, description="Client request identifier")
    language: str = Field(default="English", description="Response language name, ISO code, or 'Auto'")
    lms_name: Optional[str] = Field(default=None, description="LMS display name")
    roadmap_id: Optional[str] = Field(default=None, description="Active roadmap identifier")
    node_id: Optional[str] = Field(default=None, description="Selected roadmap node identifier")
    subtopic: Optional[str] = Field(default=None, max_length=200, description="Selected subtopic title for scoped tutoring")
    course_slug: Optional[str] = Field(default=None, description="Active course slug for scoping retrieval")
    tutor_mode: Literal["qa", "explain", "example", "quiz"] = Field(default="qa", description="AI Tutor response style")
    filters: Optional[Dict[str, Any]] = Field(default=None, description="Optional metadata filter for Pinecone/BM25 retrieval")
    chat_history: Optional[List[ChatMessageTurn]] = Field(default=None, description="Recent conversation turns for multi-turn chaining")


class SourceReference(BaseModel):
    id: str
    source_url: Optional[str] = None
    title: Optional[str] = None
    chapter: Optional[str] = None
    heading: Optional[str] = None


class ChatData(BaseModel):
    content: str
    source_file: List[SourceReference] = Field(default_factory=list)
    suggested_questions: List[str] = Field(default_factory=list)
    response_id: str
    history_title: Optional[str] = None
    input_tokens: int = 0
    output_tokens: int = 0


class ChatResponse(BaseModel):
    status_code: int
    data: ChatData


class VoiceSpeakRequest(BaseModel):
    text: str = Field(..., min_length=1, max_length=6000, description="Assistant text to convert to speech")
    language: str = Field(default="English", description="Target language name or ISO code")


class LoginRequest(BaseModel):
    user_id: str = Field(..., min_length=1, max_length=120, description="User or student identifier")
    name: Optional[str] = Field(default=None, max_length=120, description="Display name")
    role: Literal["student", "admin"] = Field(default="student", description="Requested login role")
    password: Optional[str] = Field(default=None, max_length=200, description="Student passcode/PIN or admin passcode")
    admin_key: Optional[str] = Field(default=None, max_length=200, description="Legacy alias for admin passcode")


class OnboardingRequest(BaseModel):
    user_id: str = Field(..., min_length=1, max_length=120)
    name: Optional[str] = Field(default=None, max_length=120)
    selected_course: str = Field(..., min_length=1, max_length=200)
    skill_level: Literal["zero", "novice", "beginner", "intermediate", "professional", "advanced"] = Field(default="zero")
    learning_goal: Optional[str] = Field(default="", max_length=300)


class AssessmentGenerateRequest(BaseModel):
    user_id: str = Field(..., min_length=1, max_length=120)
    name: Optional[str] = Field(default=None, max_length=120)
    course_title: str = Field(..., min_length=1, max_length=200)
    skill_level: Literal["zero", "novice", "beginner", "intermediate", "professional", "advanced"] = Field(default="zero")
    learning_goal: Optional[str] = Field(default="", max_length=300)


class AssessmentSubmitRequest(BaseModel):
    user_id: str = Field(..., min_length=1, max_length=120)
    name: Optional[str] = Field(default=None, max_length=120)
    assessment_id: str = Field(..., min_length=1, max_length=120)
    course_title: str = Field(..., min_length=1, max_length=200)
    skill_level: Literal["zero", "novice", "beginner", "intermediate", "professional", "advanced"] = Field(default="zero")
    learning_goal: Optional[str] = Field(default="", max_length=300)
    answers: Dict[str, int] = Field(..., description="Map of question id (e.g. q1..q5) to chosen 0-based option index")


class RoadmapGenerateRequest(BaseModel):
    course_title: str = Field(..., min_length=2, max_length=200)
    roadmap_id: Optional[str] = Field(default=None, max_length=120)
    course_id: Optional[int] = Field(default=None)
    course_slug: Optional[str] = Field(default=None, max_length=120)
    level: str = Field(default="Beginner to Intermediate")
    status: Literal["draft", "published"] = Field(default="published")
    use_chroma_toc: bool = Field(default=True, description="Legacy alias for use_vector_toc")
    use_vector_toc: Optional[bool] = Field(default=None, description="Extract TOC metadata from Pinecone Cloud to structure the roadmap")
    fetch_youtube: bool = Field(default=True, description="Enrich nodes with YouTube videos when YOUTUBE_API_KEY is set")


class BatchRoadmapGenerateRequest(BaseModel):
    only_missing: bool = Field(default=True, description="Skip courses that already have a roadmap")
    fetch_youtube: bool = Field(default=True, description="Enrich generated nodes with YouTube links when YOUTUBE_API_KEY is set")
    status: Literal["draft", "published"] = Field(default="published")


class RoadmapStatusUpdate(BaseModel):
    status: Literal["draft", "published"]


class NodeProgressUpdate(BaseModel):
    user_id: str = Field(..., min_length=1, max_length=120)
    node_id: str = Field(..., min_length=1, max_length=120)
    subtopic_id: Optional[str] = Field(default=None, max_length=160)
    status: Literal["pending", "in_progress", "completed", "skipped"]


class AdminNodePatch(BaseModel):
    id: str = Field(..., min_length=1, max_length=120)
    title: Optional[str] = Field(default=None, min_length=1, max_length=200)
    category: Optional[str] = Field(default=None, max_length=120)
    description: Optional[str] = Field(default=None, max_length=1000)
    youtube_url: Optional[str] = Field(default=None, max_length=500)


class RoadmapAdminUpdateRequest(BaseModel):
    title: Optional[str] = Field(default=None, min_length=2, max_length=200)
    level: Optional[str] = Field(default=None, max_length=120)
    status: Optional[Literal["draft", "published"]] = Field(default=None)
    nodes: Optional[List[AdminNodePatch]] = Field(default=None)
