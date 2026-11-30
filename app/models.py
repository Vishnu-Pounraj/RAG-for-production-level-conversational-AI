from pydantic import BaseModel, Field
from typing import List, Optional


class ChatRequest(BaseModel):
    query: str = Field(..., min_length=2, max_length=500, description="User question")
    user_id: Optional[str] = Field(default=None, description="User or student identifier")
    session_id: Optional[str] = Field(default=None, description="Conversation session identifier")
    request_id: Optional[str] = Field(default=None, description="Client request identifier")
    language: str = Field(default="English", description="Response language")
    lms_name: Optional[str] = Field(default=None, description="LMS display name")


class SourceReference(BaseModel):
    id: str
    source_url: Optional[str] = None
    title: Optional[str] = None
    chapter: Optional[str] = None
    heading: Optional[str] = None


class ChatData(BaseModel):
    content: str
    source_file: List[SourceReference] = Field(default_factory=list)
    response_id: str
    history_title: Optional[str] = None
    input_tokens: int = 0
    output_tokens: int = 0


class ChatResponse(BaseModel):
    status_code: int
    data: ChatData
