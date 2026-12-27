"""问答服务门面：对外保持 QAService.answer() 接口与四节点日志口径，内部交给多智能体编排器。

Agent 拆分：
- IntentAgent      意图识别（纯规则）
- RetrievalAgent   权限过滤 + 授权范围内检索 + 来源片段整理
- CitationAgent    生成回答并核验引用，必要时要求模型重答或回退抽取式
- QAOrchestrator   编排消息往返、短路拒答、日志与响应组装
"""
from sqlalchemy.orm import Session

from app.agents.intent_agent import SMALLTALK_KEYWORDS, TOOLS_BY_INTENT, IntentAgent, recognize_intent  # noqa: F401
from app.agents.orchestrator import NO_PERMISSION_TEXT, SMALLTALK_TEXT, QAOrchestrator  # noqa: F401
from app.config import settings
from app.core.logging import log_node
from app.models import QaLog
from app.schemas import AskResponse
from app.services.llm import ABSTAIN_TEXT, NO_EVIDENCE_TEXT, LLMClient  # noqa: F401
from app.services.permission import PermissionService
from app.services.retrieval import Retriever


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
        max_citation_attempts: int = 2,
    ) -> None:
        self.db = db
        self.permission = permission_service
        self.retriever = retriever
        self.llm = llm
        self.top_k = top_k
        self.min_score = min_score
        self.record_log = record_log
        self.max_citation_attempts = max_citation_attempts

    def answer(self, user_id: int, question: str) -> AskResponse:
        orchestrator = QAOrchestrator(
            db=self.db,
            permission_service=self.permission,
            retriever=self.retriever,
            llm=self.llm,
            top_k=self.top_k,
            min_score=self.min_score,
            node_log=self._log_node,
            max_citation_attempts=self.max_citation_attempts,
        )
        result = orchestrator.run(user_id, question)

        if self.record_log:
            self.db.add(
                QaLog(
                    trace_id=result.trace_id,
                    user_id=user_id,
                    question=question,
                    intent=result.intent,
                    kb_ids=",".join(str(x) for x in result.kb_ids),
                    hit_count=len(result.sources),
                    latency_ms=result.latency_ms,
                )
            )
            self.db.commit()

        return AskResponse(
            trace_id=result.trace_id,
            answer=result.answer,
            intent=result.intent,
            evidence_status=result.evidence_status,
            tools=result.tools,
            kb_ids=result.kb_ids,
            sources=result.sources,
            verification=result.verification,
            agent_trace=result.agent_trace,
        )

    @staticmethod
    def _log_node(node: str, **fields) -> None:
        """转调模块级 log_node，保证测试替换 qa_module.log_node 仍然生效。"""
        log_node(node, **fields)
