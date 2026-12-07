from datetime import datetime
from typing import Any, Optional
from pydantic import BaseModel, EmailStr, Field


# --- Auth & Users ---
class RegisterRequest(BaseModel):
    email: EmailStr
    password: str = Field(min_length=8, max_length=128)
    full_name: str = Field(min_length=1, max_length=120)


class LoginRequest(BaseModel):
    email: EmailStr
    password: str = Field(min_length=1, max_length=128)


class UserOut(BaseModel):
    id: str
    email: str
    full_name: str
    avatar_url: Optional[str] = None
    providers: list[str] = []
    created_at: datetime

    model_config = {"from_attributes": True}


class AuthResponse(BaseModel):
    user: UserOut
    access_token: str
    token_type: str = "bearer"


# --- Conversations & Messages ---
class ConversationCreate(BaseModel):
    title: Optional[str] = "New Chat"
    active_document_id: Optional[str] = None


class ConversationUpdate(BaseModel):
    title: str = Field(min_length=1, max_length=255)


class ConversationOut(BaseModel):
    id: str
    title: str
    active_document_id: Optional[str] = None
    created_at: datetime
    updated_at: datetime

    model_config = {"from_attributes": True}


class AttachmentRef(BaseModel):
    file_id: str
    filename: str
    content_type: str
    file_kind: str


class MessageCreate(BaseModel):
    conversation_id: Optional[str] = None
    content: str = Field(default="", max_length=16000)
    document_id: Optional[str] = None
    image_file_id: Optional[str] = None
    modality: str = "text"


class MessageOut(BaseModel):
    id: str
    conversation_id: str
    role: str
    content: str
    modality: str
    attachments_json: Optional[list[dict[str, Any]]] = None
    citations_json: Optional[list[dict[str, Any]]] = None
    meta_json: Optional[dict[str, Any]] = None
    created_at: datetime

    model_config = {"from_attributes": True}


# --- PDF & RAG ---
class DocumentOut(BaseModel):
    id: str
    file_id: str
    title: str
    page_count: int
    status: str
    error_message: Optional[str] = None
    created_at: datetime
    updated_at: datetime

    model_config = {"from_attributes": True}


class RagQueryRequest(BaseModel):
    question: str = Field(min_length=1, max_length=4000)
    document_ids: Optional[list[str]] = None
    conversation_id: Optional[str] = None
    style: str = "standard"  # standard | simple | exam | notes | summary


class CitationOut(BaseModel):
    document_id: str
    document_title: str
    page_number: int
    excerpt: str
    score: float


class RagQueryResponse(BaseModel):
    answer: str
    grounded: bool
    citations: list[CitationOut]
    conversation_id: Optional[str] = None
    message_id: Optional[str] = None


# --- Images ---
class ImageUnderstandRequest(BaseModel):
    file_id: str
    question: str = Field(default="Describe and analyze this image in detail.", max_length=4000)
    conversation_id: Optional[str] = None


class ImageGenerateRequest(BaseModel):
    prompt: str = Field(min_length=2, max_length=2000)
    conversation_id: Optional[str] = None


class ImageEditRequest(BaseModel):
    source_file_id: str
    instruction: str = Field(min_length=2, max_length=2000)
    conversation_id: Optional[str] = None


class ImageUsageAllowanceOut(BaseModel):
    limit: int
    used: int
    remaining: int
    allowed: bool
    window_hours: int
    next_reset_at: Optional[datetime] = None


# --- Settings ---
class UserSettingsOut(BaseModel):
    theme: str
    voice_output_enabled: bool
    language: str
    notifications_enabled: bool

    model_config = {"from_attributes": True}


class UserSettingsUpdate(BaseModel):
    theme: Optional[str] = None
    voice_output_enabled: Optional[bool] = None
    language: Optional[str] = None
    notifications_enabled: Optional[bool] = None
