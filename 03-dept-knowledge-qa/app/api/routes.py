"""HTTP 路由。"""
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from app.agents.orchestrator import QAOrchestrator
from app.config import settings
from app.database import get_db
from app.models import Document, KnowledgeBase
from app.schemas import AskRequest, AskResponse, DocumentDetail, KbItem, KbListResponse
from app.services.llm import default_llm_client
from app.services.permission import PermissionService
from app.services.qa import QAService
from app.services.retrieval import Retriever

router = APIRouter(prefix="/api")

_redis_client: Optional[object] = None
_redis_initialized = False


def get_redis():
    """惰性创建 Redis 客户端；连接不可用时权限服务会自动降级查库。"""
    global _redis_client, _redis_initialized
    if not _redis_initialized:
        _redis_initialized = True
        try:
            import redis

            _redis_client = redis.Redis.from_url(
                settings.redis_url, decode_responses=True, socket_timeout=1, socket_connect_timeout=1
            )
        except Exception:
            _redis_client = None
    return _redis_client


def build_permission_service(db: Session) -> PermissionService:
    return PermissionService(db, get_redis(), settings.permission_cache_ttl)


@router.post("/qa/ask", response_model=AskResponse)
def ask(req: AskRequest, db: Session = Depends(get_db)) -> AskResponse:
    service = QAService(
        db=db,
        permission_service=build_permission_service(db),
        retriever=Retriever(db),
        llm=default_llm_client(),
        top_k=settings.top_k,
        min_score=settings.retrieval_min_score,
    )
    return service.answer(req.user_id, req.question)


def build_orchestrator(db: Session) -> QAOrchestrator:
    return QAOrchestrator(
        db=db,
        permission_service=build_permission_service(db),
        retriever=Retriever(db),
        llm=default_llm_client(),
        top_k=settings.top_k,
        min_score=settings.retrieval_min_score,
    )


@router.get("/agents")
def list_agents(db: Session = Depends(get_db)) -> dict:
    """列出已注册的 Agent 与职责：编排器、意图识别、检索、引用校验。"""
    return {"code": 0, "message": "ok", "data": build_orchestrator(db).registry.describe()}


@router.get("/documents/{doc_id}", response_model=DocumentDetail)
def get_document(doc_id: int, user_id: int, db: Session = Depends(get_db)) -> DocumentDetail:
    """按 sources 中的 doc_id 回到原始材料：只允许查看用户有权限的文档库内的文档。"""
    doc = db.get(Document, doc_id)
    if doc is None:
        raise HTTPException(status_code=404, detail="文档不存在")
    if doc.kb_id not in build_permission_service(db).allowed_kb_ids(user_id):
        raise HTTPException(status_code=403, detail="无权访问该文档")
    kb = db.get(KnowledgeBase, doc.kb_id)
    return DocumentDetail(
        id=doc.id,
        kb_id=doc.kb_id,
        kb_name=kb.name if kb else "",
        title=doc.title,
        content=doc.content,
        updated_at=doc.updated_at,
    )


@router.get("/kbs", response_model=KbListResponse)
def list_kbs(user_id: int, db: Session = Depends(get_db)) -> KbListResponse:
    permission = build_permission_service(db)
    kbs = permission.allowed_kbs(user_id)
    return KbListResponse(
        user_id=user_id,
        kbs=[
            KbItem(id=kb.id, name=kb.name, tools=[t.strip() for t in (kb.tools or "").split(",") if t.strip()])
            for kb in kbs
        ],
    )


@router.post("/permissions/{user_id}/evict")
def evict_permission_cache(user_id: int, db: Session = Depends(get_db)) -> dict:
    build_permission_service(db).evict(user_id)
    return {"code": 0, "message": "cache evicted", "data": {"user_id": user_id}}
