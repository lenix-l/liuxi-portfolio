"""问答链路测试：跨部门隔离、无权限短路、空结果、四个节点的结构化日志。"""
import app.services.qa as qa_module
from app.services.llm import ABSTAIN_TEXT, LLMClient
from app.services.permission import PermissionService
from app.services.qa import QAService
from app.services.retrieval import Retriever


def build_service(db, redis_fake, seed):
    permission = PermissionService(db, redis_fake, ttl_seconds=600)
    return QAService(
        db=db,
        permission_service=permission,
        retriever=Retriever(db),
        llm=LLMClient(),  # 不配置模型地址 -> 抽取式兜底
        top_k=3,
    )


def test_answer_within_own_department(db, redis_fake, seed):
    service = build_service(db, redis_fake, seed)
    resp = service.answer(seed["users"]["alice"], "权限校验结果缓存 Redis 的 key 是什么")

    assert resp.intent == "kb_query"
    assert "search_kb" in resp.tools
    assert resp.kb_ids == [seed["kbs"]["tech"]]
    assert len(resp.sources) == 1
    assert resp.sources[0].title == "权限缓存设计说明"
    assert "权限缓存设计说明" in resp.answer


def test_answer_carries_citation_and_source_snippet(db, redis_fake, seed):
    """回答带 [n] 引用编号，sources 带 index、文档库名与原文片段，便于回到原始材料核对。"""
    service = build_service(db, redis_fake, seed)
    resp = service.answer(seed["users"]["alice"], "权限缓存 TTL 是多少")

    assert resp.evidence_status == "supported"
    assert "[1]" in resp.answer
    source = resp.sources[0]
    assert source.index == 1
    assert source.kb_name == "技术文档库"
    assert "TTL" in source.snippet
    assert len(source.snippet) <= 90


def test_low_score_hits_are_treated_as_no_evidence(db, redis_fake, seed):
    """命中得分低于阈值时不调用模型作答，直接按无依据处理。"""
    service = QAService(
        db=db,
        permission_service=PermissionService(db, redis_fake, ttl_seconds=600),
        retriever=Retriever(db),
        llm=LLMClient(),
        top_k=3,
        min_score=0.9,
    )
    resp = service.answer(seed["users"]["alice"], "权限缓存 TTL 是多少")

    assert resp.sources == []
    assert resp.answer == qa_module.NO_EVIDENCE_TEXT
    assert resp.evidence_status == "insufficient"


def test_llm_abstain_marks_insufficient_evidence(db, redis_fake, seed, monkeypatch):
    """模型判断资料不足并返回固定拒答前缀时，evidence_status 标记为 insufficient。"""
    llm = LLMClient(base_url="http://llm.local")
    monkeypatch.setattr(llm, "_call_llm", lambda question, hits: f"{ABSTAIN_TEXT}，请补充相关文档。")
    service = QAService(
        db=db,
        permission_service=PermissionService(db, redis_fake, ttl_seconds=600),
        retriever=Retriever(db),
        llm=llm,
        top_k=3,
    )
    resp = service.answer(seed["users"]["alice"], "权限缓存 TTL 是多少")

    assert resp.evidence_status == "insufficient"
    assert resp.answer.startswith(ABSTAIN_TEXT)


def test_cross_department_query_is_isolated(db, redis_fake, seed):
    """技术部用户问市场部文档里的问题：只能看到自己的文档库，检索不到市场部文档。"""
    service = build_service(db, redis_fake, seed)
    resp = service.answer(seed["users"]["alice"], "市场活动预算申请流程是什么")

    assert resp.kb_ids == [seed["kbs"]["tech"]]
    assert resp.sources == []
    assert "未在你有权限的文档库中找到相关内容" in resp.answer
    assert resp.evidence_status == "insufficient"


def test_user_without_any_kb_gets_permission_hint(db, redis_fake, seed):
    service = build_service(db, redis_fake, seed)
    resp = service.answer(seed["users"]["carol"], "员工考勤制度怎么规定")

    assert resp.tools == []
    assert resp.kb_ids == []
    assert resp.sources == []
    assert "没有可访问的文档库权限" in resp.answer
    assert resp.evidence_status == "no_permission"


def test_empty_result_keeps_permission_context(db, redis_fake, seed):
    """空结果集场景：权限判断不能被短路，仍要带上用户可访问的文档库与工具信息。"""
    service = build_service(db, redis_fake, seed)
    resp = service.answer(seed["users"]["bob"], "zzzzqqqq")

    assert resp.kb_ids == [seed["kbs"]["market"]]
    assert resp.tools == ["search_kb"]
    assert resp.sources == []
    assert "未在你有权限的文档库中找到相关内容" in resp.answer


def test_smalltalk_intent_short_circuits(db, redis_fake, seed):
    service = build_service(db, redis_fake, seed)
    resp = service.answer(seed["users"]["alice"], "你好")

    assert resp.intent == "smalltalk"
    assert resp.tools == []
    assert resp.sources == []
    assert resp.evidence_status == "smalltalk"
    assert "知识库问答助手" in resp.answer


def test_four_nodes_emit_structured_logs(db, redis_fake, seed, monkeypatch):
    events = []
    monkeypatch.setattr(qa_module, "log_node", lambda node, **fields: events.append((node, fields)))
    service = build_service(db, redis_fake, seed)

    resp = service.answer(seed["users"]["alice"], "权限缓存 TTL 是多少")

    nodes = [e[0] for e in events]
    assert nodes == ["intent", "tool_filter", "retrieval", "result"]
    trace_ids = {e[1]["trace_id"] for e in events}
    assert trace_ids == {resp.trace_id}
    retrieval = events[2][1]
    assert retrieval["hit_count"] == 1
    assert retrieval["top_doc"] is not None
    assert events[3][1]["latency_ms"] >= 0


def test_qa_log_persisted(db, redis_fake, seed):
    from app.models import QaLog

    service = build_service(db, redis_fake, seed)
    resp = service.answer(seed["users"]["alice"], "权限缓存 TTL 是多少")

    log = db.query(QaLog).filter(QaLog.trace_id == resp.trace_id).one()
    assert log.user_id == seed["users"]["alice"]
    assert log.hit_count == 1
    assert log.kb_ids == str(seed["kbs"]["tech"])
