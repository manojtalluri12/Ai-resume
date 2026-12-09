from typing import Any, Dict, List, Optional
from pydantic import BaseModel, Field


class ChatMessageRequest(BaseModel):
    message: str = Field(..., min_length=1, description="User chat message")


class RewriteRequest(BaseModel):
    feedback: str = Field(..., min_length=1, description="User rewrite instructions")


class SessionSummary(BaseModel):
    id: int
    candidate_name: str
    status: str
    revision_count: int
    updated_at: Optional[str] = None


class SessionDetail(BaseModel):
    id: int
    candidate_name: str
    status: str
    chat_history: List[Dict[str, str]]
    missing_items: List[str]
    ready_to_generate: bool
    resume_json: Optional[Dict[str, Any]] = None
    feedback_history: List[Dict[str, Any]]
    revision_count: int
    files_ready: bool
