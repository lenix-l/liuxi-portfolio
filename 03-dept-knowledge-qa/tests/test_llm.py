"""大模型回答校验测试：引用编号解析、无引用/越界引用回退抽取式、模型主动拒答。"""
from app.services.llm import (
    ABSTAIN_TEXT,
    NO_EVIDENCE_TEXT,
    LLMClient,
    extract_citations,
    has_valid_citations,
)
from app.services.retrieval import Hit


def make_hits():
    return [
        Hit(
            doc_id=1,
            kb_id=1,
            title="权限缓存设计说明",
            content="权限校验结果缓存在 Redis，TTL 600 秒。",
            score=0.3,
            snippet="权限校验结果缓存在 Redis，TTL 600 秒。",
        ),
        Hit(
            doc_id=2,
            kb_id=1,
            title="发布与回滚流程",
            content="发布前需通过单元测试与代码评审。",
            score=0.1,
            snippet="发布前需通过单元测试与代码评审。",
        ),
    ]


def test_extract_citations_dedupes_and_ignores_out_of_range():
    assert extract_citations("结论 [1]，补充 [1][2]，越界 [9]", 2) == [1, 2]
    assert extract_citations("没有任何编号", 2) == []


def test_has_valid_citations_requires_in_range_markers():
    assert has_valid_citations("TTL 为 600 秒 [1]", 2)
    assert not has_valid_citations("TTL 为 600 秒", 2)
    assert not has_valid_citations("TTL 为 600 秒 [3]", 2)
    assert not has_valid_citations("TTL 为 600 秒 [1][3]", 2)


def test_no_hits_returns_fixed_no_evidence_text():
    client = LLMClient(base_url="http://llm.local")
    assert client.answer("随便问问", []) == NO_EVIDENCE_TEXT


def test_llm_answer_with_valid_citation_is_kept(monkeypatch):
    client = LLMClient(base_url="http://llm.local")
    monkeypatch.setattr(client, "_call_llm", lambda question, hits: "权限缓存 TTL 为 600 秒 [1]")
    assert client.answer("TTL 是多少", make_hits()) == "权限缓存 TTL 为 600 秒 [1]"


def test_llm_answer_without_citation_falls_back_to_extractive(monkeypatch):
    client = LLMClient(base_url="http://llm.local")
    monkeypatch.setattr(client, "_call_llm", lambda question, hits: "权限缓存 TTL 为 600 秒")
    answer = client.answer("TTL 是多少", make_hits())
    assert answer.startswith("根据《权限缓存设计说明》[1]")
    assert "TTL 600 秒" in answer


def test_llm_out_of_range_citation_falls_back_to_extractive(monkeypatch):
    client = LLMClient(base_url="http://llm.local")
    monkeypatch.setattr(client, "_call_llm", lambda question, hits: "权限缓存 TTL 为 600 秒 [9]")
    answer = client.answer("TTL 是多少", make_hits())
    assert "[9]" not in answer
    assert answer.startswith("根据《权限缓存设计说明》[1]")


def test_llm_abstain_text_is_returned_as_is(monkeypatch):
    client = LLMClient(base_url="http://llm.local")
    monkeypatch.setattr(client, "_call_llm", lambda question, hits: ABSTAIN_TEXT)
    assert client.answer("年假有几天", make_hits()) == ABSTAIN_TEXT
