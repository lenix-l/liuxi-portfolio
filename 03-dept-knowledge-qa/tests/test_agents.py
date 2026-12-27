"""多智能体协作测试：消息轨迹、引用校验重试与回退、短路拒答不进入引用校验、注册表与总线。"""
import pytest

from app.agents.base import BaseAgent, MessageBus
from app.agents.orchestrator import QAOrchestrator
from app.agents.registry import AgentRegistry
from app.services.llm import ABSTAIN_TEXT, LLMClient
from app.services.permission import PermissionService
from app.services.retrieval import Retriever


def build_orchestrator(db, redis_fake, llm, **kwargs):
    return QAOrchestrator(
        db=db,
        permission_service=PermissionService(db, redis_fake, ttl_seconds=600),
        retriever=Retriever(db),
        llm=llm,
        top_k=3,
        **kwargs,
    )


def test_orchestrator_registers_three_agents(db, redis_fake, seed):
    orchestrator = build_orchestrator(db, redis_fake, LLMClient())
    assert orchestrator.registry.names() == ["intent_agent", "retrieval_agent", "citation_agent"]
    roles = {item["name"]: item["role"] for item in orchestrator.registry.describe()}
    assert "引用校验" in roles["citation_agent"]
    assert "检索" in roles["retrieval_agent"]


def test_agent_trace_records_full_collaboration(db, redis_fake, seed):
    result = build_orchestrator(db, redis_fake, LLMClient()).run(
        seed["users"]["alice"], "权限缓存 TTL 是多少"
    )

    pairs = [(t.sender, t.receiver, t.action) for t in result.agent_trace]
    assert ("orchestrator", "intent_agent", "classify") in pairs
    assert ("intent_agent", "orchestrator", "classified") in pairs
    assert ("orchestrator", "retrieval_agent", "retrieve") in pairs
    assert ("retrieval_agent", "orchestrator", "evidence") in pairs
    assert ("orchestrator", "citation_agent", "generate_verify") in pairs
    assert ("citation_agent", "orchestrator", "verified") in pairs
    assert [t.seq for t in result.agent_trace] == list(range(1, len(result.agent_trace) + 1))
    assert result.agent_trace[-1].action == "verified"
    assert "status=passed" in result.agent_trace[-1].detail


def test_verification_report_passed_for_extractive(db, redis_fake, seed):
    result = build_orchestrator(db, redis_fake, LLMClient()).run(
        seed["users"]["alice"], "权限缓存 TTL 是多少"
    )

    report = result.verification
    assert report.status == "passed"
    assert report.answer_source == "extractive"
    assert report.attempts == 0
    assert report.cited == [1]
    assert report.invalid_citations == []
    assert [c.name for c in report.checks] == ["non_empty", "citation_present", "citation_in_range"]
    assert all(c.passed for c in report.checks)


def test_model_answer_revised_after_missing_citation(db, redis_fake, seed, monkeypatch):
    """第一次模型回答没有 [n] 引用，校验不通过后带原因要求重答，第二次带引用则采纳。"""
    llm = LLMClient(base_url="http://llm.local")
    replies = iter(["权限缓存 TTL 是 600 秒。", "权限缓存 TTL 为 600 秒 [1]。"])
    monkeypatch.setattr(
        llm, "_call_llm", lambda question, hits, revision_note="": next(replies)
    )

    result = build_orchestrator(db, redis_fake, llm).run(
        seed["users"]["alice"], "权限缓存 TTL 是多少"
    )

    assert result.answer == "权限缓存 TTL 为 600 秒 [1]。"
    assert result.evidence_status == "supported"
    report = result.verification
    assert report.status == "passed"
    assert report.answer_source == "llm"
    assert report.attempts == 2
    actions = [t.action for t in result.agent_trace]
    assert actions.count("generate") == 1
    assert actions.count("revise") == 1
    revise = next(t for t in result.agent_trace if t.action == "revise")
    assert "引用" in revise.detail


def test_out_of_range_citation_falls_back_to_extractive(db, redis_fake, seed, monkeypatch):
    """两轮模型回答都引用不存在的编号 [9]：最终回退抽取式，仍带 [1] 可回溯。"""
    llm = LLMClient(base_url="http://llm.local")
    notes = []

    def fake_call(question, hits, revision_note=""):
        notes.append(revision_note)
        return "权限缓存 TTL 为 600 秒 [9]。"

    monkeypatch.setattr(llm, "_call_llm", fake_call)
    result = build_orchestrator(db, redis_fake, llm).run(
        seed["users"]["alice"], "权限缓存 TTL 是多少"
    )

    assert result.answer.startswith("根据《权限缓存设计说明》[1]")
    assert "[9]" not in result.answer
    assert result.evidence_status == "supported"
    report = result.verification
    assert report.status == "fallback"
    assert report.answer_source == "extractive"
    assert report.attempts == 2
    assert "引用编号" in report.fallback_reason
    assert notes[0] == ""
    assert "引用" in notes[1]


def test_model_call_failure_falls_back_to_extractive(db, redis_fake, seed, monkeypatch):
    llm = LLMClient(base_url="http://llm.local")

    def boom(question, hits, revision_note=""):
        raise TimeoutError("llm timeout")

    monkeypatch.setattr(llm, "_call_llm", boom)
    result = build_orchestrator(db, redis_fake, llm).run(
        seed["users"]["alice"], "权限缓存 TTL 是多少"
    )

    assert result.verification.status == "fallback"
    assert "TimeoutError" in result.verification.fallback_reason
    assert result.answer.startswith("根据《权限缓存设计说明》[1]")


def test_model_abstain_returns_insufficient(db, redis_fake, seed, monkeypatch):
    llm = LLMClient(base_url="http://llm.local")
    monkeypatch.setattr(llm, "_call_llm", lambda question, hits: ABSTAIN_TEXT)
    result = build_orchestrator(db, redis_fake, llm).run(
        seed["users"]["alice"], "权限缓存 TTL 是多少"
    )

    assert result.answer == ABSTAIN_TEXT
    assert result.evidence_status == "insufficient"
    assert result.verification.status == "abstained"
    assert result.verification.attempts == 1
    assert "status=abstained" in result.agent_trace[-1].detail


def test_no_evidence_short_circuits_without_citation_agent(db, redis_fake, seed):
    result = build_orchestrator(db, redis_fake, LLMClient()).run(
        seed["users"]["alice"], "公司的差旅报销标准是多少"
    )

    assert result.evidence_status == "insufficient"
    assert result.verification.status == "skipped"
    assert "citation_agent" not in [t.receiver for t in result.agent_trace]
    evidence = next(t for t in result.agent_trace if t.action == "evidence")
    assert "stop=insufficient" in evidence.detail


def test_no_permission_short_circuits_before_citation(db, redis_fake, seed):
    result = build_orchestrator(db, redis_fake, LLMClient()).run(
        seed["users"]["carol"], "员工考勤制度怎么规定"
    )

    assert result.evidence_status == "no_permission"
    assert result.verification.status == "skipped"
    assert "citation_agent" not in [t.receiver for t in result.agent_trace]
    evidence = next(t for t in result.agent_trace if t.action == "evidence")
    assert "stop=no_permission" in evidence.detail


def test_smalltalk_only_runs_intent_agent(db, redis_fake, seed):
    result = build_orchestrator(db, redis_fake, LLMClient()).run(seed["users"]["alice"], "你好")

    assert result.evidence_status == "smalltalk"
    assert [t.action for t in result.agent_trace] == ["classify", "classified"]
    assert result.verification.answer_source == "rule"


def test_registry_rejects_duplicate_and_unknown_agent():
    class Dummy(BaseAgent):
        name = "dummy"
        role = "测试用"

    registry = AgentRegistry()
    registry.register(Dummy())
    assert registry.names() == ["dummy"]
    assert registry.describe() == [{"name": "dummy", "role": "测试用"}]
    with pytest.raises(ValueError):
        registry.register(Dummy())
    with pytest.raises(KeyError):
        registry.get("missing")


def test_message_bus_keeps_payload_out_of_detail():
    bus = MessageBus("trace-1")
    first = bus.send("a", "b", "ping", payload={"hits": [1, 2]}, detail="hits=2")
    second = bus.send("b", "a", "pong")

    assert first.seq == 1 and second.seq == 2
    assert second.payload == {}
    assert second.detail == ""
    assert [m.action for m in bus.messages] == ["ping", "pong"]
