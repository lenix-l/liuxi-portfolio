"""接口层冒烟测试：使用 FastAPI TestClient 验证路由与校验。"""
import pytest
from fastapi.testclient import TestClient

from app.api import routes
from app.database import get_db
from app.main import app


@pytest.fixture()
def client(db, seed):
    def override_get_db():
        yield db

    app.dependency_overrides[get_db] = override_get_db
    routes._redis_initialized = True
    routes._redis_client = None
    with TestClient(app) as c:
        yield c
    app.dependency_overrides.clear()


def test_health(client):
    resp = client.get("/health")
    assert resp.status_code == 200
    assert resp.json()["status"] == "UP"


def test_ask_endpoint(client, seed):
    resp = client.post(
        "/api/qa/ask",
        json={"user_id": seed["users"]["alice"], "question": "权限缓存 TTL 是多少"},
    )
    assert resp.status_code == 200
    body = resp.json()
    assert body["intent"] == "kb_query"
    assert len(body["sources"]) == 1
    assert body["kb_ids"] == [seed["kbs"]["tech"]]


def test_ask_rejects_empty_question(client):
    resp = client.post("/api/qa/ask", json={"user_id": 1, "question": ""})
    assert resp.status_code == 422


def test_ask_exposes_evidence_and_citation(client, seed):
    resp = client.post(
        "/api/qa/ask",
        json={"user_id": seed["users"]["alice"], "question": "权限缓存 TTL 是多少"},
    )
    body = resp.json()
    assert body["evidence_status"] == "supported"
    assert "[1]" in body["answer"]
    source = body["sources"][0]
    assert source["index"] == 1
    assert source["kb_name"] == "技术文档库"
    assert "TTL" in source["snippet"]


def test_agents_endpoint_lists_registered_agents(client):
    resp = client.get("/api/agents")
    assert resp.status_code == 200
    data = resp.json()["data"]
    assert [item["name"] for item in data] == ["intent_agent", "retrieval_agent", "citation_agent"]
    assert all(item["role"] for item in data)


def test_ask_exposes_verification_and_agent_trace(client, seed):
    resp = client.post(
        "/api/qa/ask",
        json={"user_id": seed["users"]["alice"], "question": "权限缓存 TTL 是多少"},
    )
    body = resp.json()
    verification = body["verification"]
    assert verification["status"] == "passed"
    assert verification["cited"] == [1]
    assert verification["attempts"] == 0
    actions = [item["action"] for item in body["agent_trace"]]
    assert actions[0] == "classify"
    assert actions[-1] == "verified"
    assert "generate_verify" in actions


def test_ask_insufficient_skips_citation_agent(client, seed):
    resp = client.post(
        "/api/qa/ask",
        json={"user_id": seed["users"]["alice"], "question": "公司的报销标准是多少"},
    )
    body = resp.json()
    assert body["verification"]["status"] == "skipped"
    assert "citation_agent" not in [item["receiver"] for item in body["agent_trace"]]


def test_ask_returns_insufficient_evidence_when_nothing_matched(client, seed):
    resp = client.post(
        "/api/qa/ask",
        json={"user_id": seed["users"]["alice"], "question": "公司的报销标准是多少"},
    )
    body = resp.json()
    assert body["evidence_status"] == "insufficient"
    assert body["sources"] == []
    assert "未在你有权限的文档库中找到相关内容" in body["answer"]


def test_get_document_returns_original_material(client, db, seed):
    from app.models import Document

    doc = db.query(Document).filter(Document.title == "权限缓存设计说明").one()
    resp = client.get(f"/api/documents/{doc.id}?user_id={seed['users']['alice']}")

    assert resp.status_code == 200
    body = resp.json()
    assert body["title"] == "权限缓存设计说明"
    assert body["kb_name"] == "技术文档库"
    assert "TTL 600 秒" in body["content"]


def test_get_document_forbidden_outside_authorized_kb(client, db, seed):
    from app.models import Document

    doc = db.query(Document).filter(Document.title == "权限缓存设计说明").one()
    resp = client.get(f"/api/documents/{doc.id}?user_id={seed['users']['bob']}")
    assert resp.status_code == 403


def test_get_document_not_found(client, seed):
    resp = client.get(f"/api/documents/999999?user_id={seed['users']['alice']}")
    assert resp.status_code == 404


def test_list_kbs_only_returns_authorized(client, seed):
    resp = client.get(f"/api/kbs?user_id={seed['users']['alice']}")
    assert resp.status_code == 200
    kbs = resp.json()["kbs"]
    assert [kb["id"] for kb in kbs] == [seed["kbs"]["tech"]]
    assert kbs[0]["tools"] == ["search_kb", "summarize"]
