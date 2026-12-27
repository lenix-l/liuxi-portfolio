"""Pydantic 请求/响应模型。"""
from datetime import datetime
from typing import List

from pydantic import BaseModel, Field


class AskRequest(BaseModel):
    user_id: int = Field(..., ge=1, description="提问用户 ID")
    question: str = Field(..., min_length=1, max_length=1000, description="用户问题")


class SourceItem(BaseModel):
    index: int = Field(..., ge=1, description="引用编号，与 answer 中的 [n] 一一对应")
    doc_id: int
    kb_id: int
    kb_name: str
    title: str
    snippet: str = Field(..., description="命中位置附近的原文片段，用于快速核对依据")
    score: float


class AgentTraceItem(BaseModel):
    seq: int
    sender: str
    receiver: str
    action: str
    detail: str = ""


class VerificationCheck(BaseModel):
    name: str
    passed: bool
    detail: str


class VerificationReport(BaseModel):
    # passed：引用有效；abstained：模型按提示拒答；fallback：模型回答未过校验，回退抽取式；skipped：未进入生成阶段
    status: str
    # llm / extractive / rule
    answer_source: str
    attempts: int
    cited: List[int]
    invalid_citations: List[int]
    checks: List[VerificationCheck]
    fallback_reason: str = ""


class AskResponse(BaseModel):
    trace_id: str
    answer: str
    intent: str
    # supported：有检索依据；insufficient：无命中/低于阈值/模型判定资料不足；no_permission：无文档库权限；smalltalk：闲聊
    evidence_status: str
    tools: List[str]
    kb_ids: List[int]
    sources: List[SourceItem]
    verification: VerificationReport
    agent_trace: List[AgentTraceItem]


class DocumentDetail(BaseModel):
    id: int
    kb_id: int
    kb_name: str
    title: str
    content: str
    updated_at: datetime


class KbItem(BaseModel):
    id: int
    name: str
    tools: List[str]


class KbListResponse(BaseModel):
    user_id: int
    kbs: List[KbItem]
