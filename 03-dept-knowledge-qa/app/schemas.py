"""Pydantic 请求/响应模型。"""
from typing import List

from pydantic import BaseModel, Field


class AskRequest(BaseModel):
    user_id: int = Field(..., ge=1, description="提问用户 ID")
    question: str = Field(..., min_length=1, max_length=1000, description="用户问题")


class SourceItem(BaseModel):
    doc_id: int
    kb_id: int
    title: str
    score: float


class AskResponse(BaseModel):
    trace_id: str
    answer: str
    intent: str
    tools: List[str]
    kb_ids: List[int]
    sources: List[SourceItem]


class KbItem(BaseModel):
    id: int
    name: str
    tools: List[str]


class KbListResponse(BaseModel):
    user_id: int
    kbs: List[KbItem]
