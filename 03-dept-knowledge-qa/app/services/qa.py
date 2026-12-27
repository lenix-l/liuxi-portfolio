"""问答编排：意图识别 → 工具过滤 → 检索 → 结果返回，四个节点均输出结构化日志。

回答可回溯：sources 按检索排名带 index，回答中的 [n] 与 sources[index-1] 一一对应；
检索无命中或低于阈值时不调用模型，直接返回固定的「无依据」提示。
"""
import time
import uuid
from typing import Dict, List

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.config import settings
from app.core.logging import log_node
from app.models import KnowledgeBase, QaLog
from app.schemas import AskResponse, SourceItem
from app.services.llm import ABSTAIN_TEXT, NO_EVIDENCE_TEXT, LLMClient
from app.services.permission import PermissionService
from app.services.retrieval import Hit, Retriever

TOOLS_BY_INTENT: Dict[str, List[str]] = {
    "kb_query": ["search_kb", "summarize"],
    "smalltalk": [],
}

SMALLTALK_KEYWORDS = ("你好", "您好", "hi", "hello", "谢谢", "感谢", "在吗", "你是谁")

NO_PERMISSION_TEXT = "你当前没有可访问的文档库权限，请联系管理员为你所在部门开通。"
SMALLTALK_TEXT = "你好，我是部门知识库问答助手，可以帮你检索有权限访问的部门文档。"


def recognize_intent(question: str) -> str:
    text = question.strip().lower()
    if any(text == kw or text.startswith(kw) for kw in SMALLTALK_KEYWORDS):
        return "smalltalk"
    return "kb_query"


class QAService:
    def __init__(
        self,
        db: Session,
        permission_service: PermissionService,
        retriever: Retriever,
        llm: LLMClient,
        top_k: int = 3,
        min_score: float = settings.retrieval_min_score,
        record_log: bool = True,
    ) -> None:
        self.db = db
        self.permission = permission_service
        self.retriever = retriever
        self.llm = llm
        self.top_k = top_k
        self.min_score = min_score
        self.record_log = record_log

    def answer(self, user_id: int, question: str) -> AskResponse:
        started = time.perf_counter()
        trace_id = uuid.uuid4().hex[:16]

        # 节点 1：意图识别
        intent = recognize_intent(question)
        log_node("intent", trace_id=trace_id, user_id=user_id, intent=intent)

        if intent == "smalltalk":
            log_node("tool_filter", trace_id=trace_id, user_id=user_id, kb_ids=[], tools=[])
            log_node("retrieval", trace_id=trace_id, user_id=user_id, kb_count=0, hit_count=0)
            log_node(
                "result",
                trace_id=trace_id,
                user_id=user_id,
                hit_count=0,
                evidence_status="smalltalk",
                latency_ms=self._elapsed(started),
            )
            return AskResponse(
                trace_id=trace_id,
                answer=SMALLTALK_TEXT,
                intent=intent,
                evidence_status="smalltalk",
                tools=[],
                kb_ids=[],
                sources=[],
            )

        # 节点 2：权限与工具过滤（先按用户部门过滤文档库，再收敛可用工具集）
        kb_ids = self.permission.allowed_kb_ids(user_id)
        tools = self.permission.allowed_tools(user_id, TOOLS_BY_INTENT[intent])
        log_node("tool_filter", trace_id=trace_id, user_id=user_id, kb_ids=sorted(kb_ids), tools=tools)

        # 节点 3：检索（只在有权限的文档库范围内检索，弱相关命中按 min_score 丢弃）
        hits: List[Hit] = []
        if "search_kb" in tools and kb_ids:
            hits = self.retriever.search(question, kb_ids, self.top_k, min_score=self.min_score)
        log_node(
            "retrieval",
            trace_id=trace_id,
            user_id=user_id,
            kb_count=len(kb_ids),
            hit_count=len(hits),
            top_doc=hits[0].doc_id if hits else None,
            min_score=self.min_score,
        )

        # 节点 4：结果返回（按证据情况区分：无权限 / 无依据 / 有依据作答）
        if not tools or not kb_ids:
            answer = NO_PERMISSION_TEXT
            evidence_status = "no_permission"
        elif not hits:
            answer = NO_EVIDENCE_TEXT
            evidence_status = "insufficient"
        else:
            answer = self.llm.answer(question, hits)
            # 模型按提示词返回固定拒答前缀时，同样视为无依据，不把 sources 当作已被引用的证据
            evidence_status = "insufficient" if answer.startswith(ABSTAIN_TEXT) else "supported"
        latency_ms = self._elapsed(started)
        log_node(
            "result",
            trace_id=trace_id,
            user_id=user_id,
            hit_count=len(hits),
            evidence_status=evidence_status,
            latency_ms=latency_ms,
        )

        if self.record_log:
            self.db.add(
                QaLog(
                    trace_id=trace_id,
                    user_id=user_id,
                    question=question,
                    intent=intent,
                    kb_ids=",".join(str(x) for x in sorted(kb_ids)),
                    hit_count=len(hits),
                    latency_ms=latency_ms,
                )
            )
            self.db.commit()

        return AskResponse(
            trace_id=trace_id,
            answer=answer,
            intent=intent,
            evidence_status=evidence_status,
            tools=tools,
            kb_ids=sorted(kb_ids),
            sources=self._build_sources(hits),
        )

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

    @staticmethod
    def _elapsed(started: float) -> int:
        return int((time.perf_counter() - started) * 1000)
