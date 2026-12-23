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


def test_list_kbs_only_returns_authorized(client, seed):
    resp = client.get(f"/api/kbs?user_id={seed['users']['alice']}")
    assert resp.status_code == 200
    kbs = resp.json()["kbs"]
    assert [kb["id"] for kb in kbs] == [seed["kbs"]["tech"]]
    assert kbs[0]["tools"] == ["search_kb", "summarize"]
