"""多智能体编排器：意图 Agent → 检索 Agent → 引用校验 Agent。

- 只负责编排与兜底：决定调用顺序、何时短路拒答、日志与响应组装，不做检索也不写答案；
- Agent 之间通过 MessageBus 传递消息，全部往返记入响应 agent_trace，便于演示与排障；
- 四个链路节点日志（intent / tool_filter / retrieval / result）由编排器统一输出，保持与原有排障口径一致。
"""
import time
import uuid
from dataclasses import dataclass
from typing import Callable, List, Optional

from sqlalchemy.orm import Session

from app.agents.base import MessageBus
from app.agents.citation_agent import CitationAgent
from app.agents.intent_agent import IntentAgent
from app.agents.registry import AgentRegistry
from app.agents.retrieval_agent import RetrievalAgent
from app.core.logging import log_node
from app.schemas import AgentTraceItem, SourceItem, VerificationReport
from app.services.llm import NO_EVIDENCE_TEXT, LLMClient
from app.services.permission import PermissionService
from app.services.retrieval import Retriever

NO_PERMISSION_TEXT = "你当前没有可访问的文档库权限，请联系管理员为你所在部门开通。"
SMALLTALK_TEXT = "你好，我是部门知识库问答助手，可以帮你检索有权限访问的部门文档。"


@dataclass
class AgentRunResult:
    trace_id: str
    answer: str
    intent: str
    evidence_status: str
    kb_ids: List[int]
    tools: List[str]
    sources: List[SourceItem]
    verification: VerificationReport
    agent_trace: List[AgentTraceItem]
    latency_ms: int


def _skipped_report(answer_source: str) -> VerificationReport:
    """未进入生成阶段（无权限 / 无依据 / 闲聊）时的校验报告占位。"""
    return VerificationReport(
        status="skipped",
        answer_source=answer_source,
        attempts=0,
        cited=[],
        invalid_citations=[],
        checks=[],
    )


class QAOrchestrator:
    def __init__(
        self,
        db: Session,
        permission_service: PermissionService,
        retriever: Retriever,
        llm: LLMClient,
        top_k: int = 3,
        min_score: float = 0.08,
        node_log: Optional[Callable[..., None]] = None,
        max_citation_attempts: int = 2,
    ) -> None:
        self.db = db
        self.top_k = top_k
        self.min_score = min_score
        self.node_log = node_log or log_node
        self.registry = AgentRegistry()
        self.registry.register(IntentAgent())
        self.registry.register(RetrievalAgent(db, permission_service, retriever, top_k, min_score))
        self.registry.register(CitationAgent(llm, max_citation_attempts))

    def run(self, user_id: int, question: str) -> AgentRunResult:
        started = time.perf_counter()
        trace_id = uuid.uuid4().hex[:16]
        bus = MessageBus(trace_id)

        # 节点 1：意图识别
        bus.send("orchestrator", "intent_agent", "classify", detail=f"user_id={user_id}")
        intent = self.registry.get(IntentAgent.name).run(question, bus)
        self.node_log("intent", trace_id=trace_id, user_id=user_id, intent=intent)

        if intent == "smalltalk":
            self.node_log("tool_filter", trace_id=trace_id, user_id=user_id, kb_ids=[], tools=[])
            self.node_log("retrieval", trace_id=trace_id, user_id=user_id, kb_count=0, hit_count=0)
            latency_ms = self._elapsed(started)
            self.node_log(
                "result",
                trace_id=trace_id,
                user_id=user_id,
                hit_count=0,
                evidence_status="smalltalk",
                latency_ms=latency_ms,
            )
            return AgentRunResult(
                trace_id=trace_id,
                answer=SMALLTALK_TEXT,
                intent=intent,
                evidence_status="smalltalk",
                kb_ids=[],
                tools=[],
                sources=[],
                verification=_skipped_report("rule"),
                agent_trace=self._trace(bus),
                latency_ms=latency_ms,
            )

        # 节点 2、3：检索 Agent 完成权限过滤、工具收敛与授权范围内检索
        bus.send("orchestrator", "retrieval_agent", "retrieve", detail=f"user_id={user_id} intent={intent}")
        retrieval = self.registry.get(RetrievalAgent.name).run(user_id, question, intent, bus)
        self.node_log(
            "tool_filter",
            trace_id=trace_id,
            user_id=user_id,
            kb_ids=sorted(retrieval.kb_ids),
            tools=retrieval.tools,
        )
        self.node_log(
            "retrieval",
            trace_id=trace_id,
            user_id=user_id,
            kb_count=len(retrieval.kb_ids),
            hit_count=len(retrieval.hits),
            top_doc=retrieval.hits[0].doc_id if retrieval.hits else None,
            min_score=self.min_score,
        )

        # 节点 4：按证据情况决定短路拒答还是交给引用校验 Agent 生成
        if retrieval.stop_reason == "no_permission":
            answer = NO_PERMISSION_TEXT
            evidence_status = "no_permission"
            verification = _skipped_report("rule")
        elif retrieval.stop_reason == "insufficient":
            answer = NO_EVIDENCE_TEXT
            evidence_status = "insufficient"
            verification = _skipped_report("rule")
        else:
            bus.send(
                "orchestrator",
                "citation_agent",
                "generate_verify",
                detail=f"hits={len(retrieval.hits)}",
            )
            outcome = self.registry.get(CitationAgent.name).run(question, retrieval.hits, bus)
            answer = outcome.answer
            evidence_status = outcome.evidence_status
            verification = outcome.verification

        latency_ms = self._elapsed(started)
        self.node_log(
            "result",
            trace_id=trace_id,
            user_id=user_id,
            hit_count=len(retrieval.hits),
            evidence_status=evidence_status,
            latency_ms=latency_ms,
        )
        return AgentRunResult(
            trace_id=trace_id,
            answer=answer,
            intent=intent,
            evidence_status=evidence_status,
            kb_ids=sorted(retrieval.kb_ids),
            tools=retrieval.tools,
            sources=retrieval.sources,
            verification=verification,
            agent_trace=self._trace(bus),
            latency_ms=latency_ms,
        )

    @staticmethod
    def _trace(bus: MessageBus) -> List[AgentTraceItem]:
        return [
            AgentTraceItem(
                seq=msg.seq,
                sender=msg.sender,
                receiver=msg.receiver,
                action=msg.action,
                detail=msg.detail,
            )
            for msg in bus.messages
        ]

    @staticmethod
    def _elapsed(started: float) -> int:
        return int((time.perf_counter() - started) * 1000)
