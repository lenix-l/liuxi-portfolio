"""检索 Agent：负责「能不能查、查什么、查到什么」，不生成答案。

职责边界：
- 先按用户部门过滤文档库与工具集（越权文档库不进入检索范围）；
- 只在授权文档库内检索，低于阈值的弱相关命中直接丢弃；
- 把命中整理成带编号、文档库名与原文片段的 sources，供引用校验 Agent 与前端回溯使用；
- 明确给出 stop_reason（no_permission / insufficient），由编排器决定是否继续调用生成环节。
"""
from dataclasses import dataclass
from typing import List, Optional, Set

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.agents.base import BaseAgent, MessageBus
from app.agents.intent_agent import TOOLS_BY_INTENT
from app.models import KnowledgeBase
from app.schemas import SourceItem
from app.services.permission import PermissionService
from app.services.retrieval import Hit, Retriever


@dataclass
class RetrievalResult:
    kb_ids: Set[int]
    tools: List[str]
    hits: List[Hit]
    sources: List[SourceItem]
    # None 表示可以继续生成；no_permission / insufficient 表示编排器应直接返回兜底文案
    stop_reason: Optional[str] = None


class RetrievalAgent(BaseAgent):
    name = "retrieval_agent"
    role = "检索：先过滤文档库与工具集，再在授权范围内检索并整理来源片段"

    def __init__(
        self,
        db: Session,
        permission_service: PermissionService,
        retriever: Retriever,
        top_k: int = 3,
        min_score: float = 0.08,
    ) -> None:
        self.db = db
        self.permission = permission_service
        self.retriever = retriever
        self.top_k = top_k
        self.min_score = min_score

    def run(self, user_id: int, question: str, intent: str, bus: MessageBus) -> RetrievalResult:
        kb_ids = self.permission.allowed_kb_ids(user_id)
        tools = self.permission.allowed_tools(user_id, TOOLS_BY_INTENT.get(intent, []))
        hits: List[Hit] = []
        if "search_kb" in tools and kb_ids:
            hits = self.retriever.search(question, kb_ids, self.top_k, min_score=self.min_score)

        stop_reason: Optional[str] = None
        if not tools or not kb_ids:
            stop_reason = "no_permission"
        elif not hits:
            stop_reason = "insufficient"

        result = RetrievalResult(
            kb_ids=kb_ids,
            tools=tools,
            hits=hits,
            sources=self._build_sources(hits),
            stop_reason=stop_reason,
        )
        bus.send(
            "retrieval_agent",
            "orchestrator",
            "evidence",
            payload={"hits": hits, "sources": result.sources},
            detail=(
                f"kb={sorted(kb_ids)} tools={len(tools)} hits={len(hits)} "
                f"stop={stop_reason or 'none'}"
            ),
        )
        return result

    def _build_sources(self, hits: List[Hit]) -> List[SourceItem]:
        """把命中整理成带编号的来源列表，补齐文档库名称与原文片段，供回答回溯核对。"""
        if not hits:
            return []
        kb_ids = {h.kb_id for h in hits}
        kb_names = {
            kb.id: kb.name
            for kb in self.db.scalars(select(KnowledgeBase).where(KnowledgeBase.id.in_(kb_ids))).all()
        }
        return [
            SourceItem(
                index=i,
                doc_id=h.doc_id,
                kb_id=h.kb_id,
                kb_name=kb_names.get(h.kb_id, ""),
                title=h.title,
                snippet=h.snippet,
                score=h.score,
            )
            for i, h in enumerate(hits, start=1)
        ]
