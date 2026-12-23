"""问答编排：意图识别 → 工具过滤 → 检索 → 结果返回，四个节点均输出结构化日志。"""
import time
import uuid
from typing import Dict, List

from sqlalchemy.orm import Session

from app.core.logging import log_node
from app.models import QaLog
from app.schemas import AskResponse, SourceItem
from app.services.llm import LLMClient
from app.services.permission import PermissionService
from app.services.retrieval import Retriever

TOOLS_BY_INTENT: Dict[str, List[str]] = {
    "kb_query": ["search_kb", "summarize"],
    "smalltalk": [],
}

SMALLTALK_KEYWORDS = ("你好", "您好", "hi", "hello", "谢谢", "感谢", "在吗", "你是谁")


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
        record_log: bool = True,
    ) -> None:
        self.db = db
        self.permission = permission_service
        self.retriever = retriever
        self.llm = llm
        self.top_k = top_k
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
            answer = "你好，我是部门知识库问答助手，可以帮你检索有权限访问的部门文档。"
            log_node("result", trace_id=trace_id, user_id=user_id, hit_count=0, latency_ms=self._elapsed(started))
            return AskResponse(
                trace_id=trace_id, answer=answer, intent=intent, tools=[], kb_ids=[], sources=[]
            )

        # 节点 2：权限与工具过滤（先按用户部门过滤文档库，再收敛可用工具集）
        kb_ids = self.permission.allowed_kb_ids(user_id)
        tools = self.permission.allowed_tools(user_id, TOOLS_BY_INTENT[intent])
        log_node("tool_filter", trace_id=trace_id, user_id=user_id, kb_ids=sorted(kb_ids), tools=tools)

        # 节点 3：检索（只在有权限的文档库范围内检索）
        hits = []
        if "search_kb" in tools and kb_ids:
            hits = self.retriever.search(question, kb_ids, self.top_k)
        log_node(
            "retrieval",
            trace_id=trace_id,
            user_id=user_id,
            kb_count=len(kb_ids),
            hit_count=len(hits),
            top_doc=hits[0].doc_id if hits else None,
        )

        # 节点 4：结果返回
        if not tools or not kb_ids:
            answer = "你当前没有可访问的文档库权限，请联系管理员为你所在部门开通。"
        else:
            answer = self.llm.answer(question, hits)
        latency_ms = self._elapsed(started)
        log_node("result", trace_id=trace_id, user_id=user_id, hit_count=len(hits), latency_ms=latency_ms)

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
            tools=tools,
            kb_ids=sorted(kb_ids),
            sources=[
                SourceItem(doc_id=h.doc_id, kb_id=h.kb_id, title=h.title, score=h.score) for h in hits
            ],
        )

    @staticmethod
    def _elapsed(started: float) -> int:
        return int((time.perf_counter() - started) * 1000)
