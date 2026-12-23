"""检索服务测试：分词、排序、权限范围隔离。"""
from app.services.retrieval import Retriever, tokenize


def test_tokenize_mixed_text():
    tokens = tokenize("Redis 缓存 TTL 600 秒")
    assert "redis" in tokens
    assert "缓存" in tokens
    assert "600" in tokens


def test_search_ranks_relevant_document_first(db, seed):
    retriever = Retriever(db)
    hits = retriever.search("权限校验缓存 Redis TTL", {seed["kbs"]["tech"]}, top_k=3)

    assert len(hits) == 1
    assert hits[0].title == "权限缓存设计说明"
    assert hits[0].score > 0


def test_search_respects_kb_scope(db, seed):
    retriever = Retriever(db)
    # 只传入技术部文档库，即使问题与市场部文档高度相关也检索不到
    hits = retriever.search("市场活动预算申请流程", {seed["kbs"]["tech"]}, top_k=3)
    assert hits == []

    hits = retriever.search("市场活动预算申请流程", {seed["kbs"]["market"]}, top_k=3)
    assert len(hits) == 1
    assert hits[0].title == "市场活动预算申请流程"


def test_empty_kb_ids_returns_empty(db, seed):
    assert Retriever(db).search("任意问题", set()) == []
