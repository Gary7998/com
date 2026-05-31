"""Pydantic schemas for API request / response."""

from __future__ import annotations

from typing import Any, Dict, List, Optional

from pydantic import BaseModel, Field


# ---------------------------------------------------------------------------
# Chat
# ---------------------------------------------------------------------------

class ChatRequest(BaseModel):
    query: str = Field(..., description="User question text")
    image_path: Optional[str] = Field(None, description="Server-side path to an uploaded image")
    use_vl_model: bool = Field(False, description="Whether to use the VL model for answer generation")
    session_id: str = Field("default", description="Conversation session identifier")


class OfficialChatRequest(BaseModel):
    question: str = Field(..., min_length=1, description="User question text")
    images: List[str] = Field(default_factory=list, description="0-3 Base64 data URL images")
    session_id: Optional[str] = Field(None, description="Conversation session identifier")
    stream: bool = Field(False, description="Reserved for streaming; current implementation is synchronous")
    use_vl_model: bool = Field(False, description="Whether to use the VL model for answer generation")


class EvidenceItem(BaseModel):
    chunk_id: str
    score: float
    metadata: Dict[str, Any]
    text: str


class ChatResponse(BaseModel):
    answer: str
    confidence: str  # "normal" | "low"
    intent: Dict[str, Any]
    search_queries: List[str]
    retrieved_chunks: List[Dict[str, Any]]
    selected_evidence: List[Dict[str, Any]]
    sources: List[str]
    related_images: List[Dict[str, Any]]
    timing_metrics: Dict[str, Any] = Field(default_factory=dict)
    log_path: Optional[str] = None


class OfficialChatData(BaseModel):
    answer: str
    session_id: str
    timestamp: int
    confidence: Optional[str] = None
    sources: List[str] = Field(default_factory=list)
    related_images: List[Dict[str, Any]] = Field(default_factory=list)
    timing_metrics: Dict[str, Any] = Field(default_factory=dict)
    log_path: Optional[str] = None


class OfficialChatResponse(BaseModel):
    code: int
    msg: str
    data: Optional[OfficialChatData] = None


class ReadyResponse(BaseModel):
    ready: bool
    warmup_started: bool
    warmup_error: Optional[str] = None
    metrics: Dict[str, Any] = Field(default_factory=dict)


# ---------------------------------------------------------------------------
# Image upload
# ---------------------------------------------------------------------------

class ImageUploadResponse(BaseModel):
    image_path: str
    preview_url: str
    filename: str


# ---------------------------------------------------------------------------
# System status
# ---------------------------------------------------------------------------

class SystemStatusResponse(BaseModel):
    python_env: str
    cuda_available: bool
    gpu_name: Optional[str]
    vl_model_ready: bool
    vl_model_path: str
    embedding_model_ready: bool
    embedding_model_path: str
    chroma_ready: bool
    chroma_path: str


# ---------------------------------------------------------------------------
# Knowledge base status
# ---------------------------------------------------------------------------

class KBStatusResponse(BaseModel):
    manual_count: int
    chunk_count: int
    chroma_count: int
    policy_kb_ready: bool
    last_build_time: Optional[str]
    kb_exists: bool


# ---------------------------------------------------------------------------
# Error
# ---------------------------------------------------------------------------

class ErrorResponse(BaseModel):
    error: str
    detail: Optional[str] = None
