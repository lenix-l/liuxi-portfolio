"""检索服务测试：分词、排序、权限范围隔离、得分阈值与原文片段。"""
from app.services.retrieval import Retriever, make_snippet, tokenize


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


def test_min_score_filters_weak_hits(db, seed):
    retriever = Retriever(db)
    # 同一问题：默认阈值下有命中，阈值抬高后命中被过滤，交给上层按「无依据」处理
    assert retriever.search("权限缓存 TTL", {seed["kbs"]["tech"]}, top_k=3)
    assert retriever.search("权限缓存 TTL", {seed["kbs"]["tech"]}, top_k=3, min_score=0.9) == []


def test_search_returns_snippet_containing_matched_term(db, seed):
    hits = Retriever(db).search("权限缓存 TTL", {seed["kbs"]["tech"]}, top_k=3)
    assert hits[0].snippet
    assert "TTL" in hits[0].snippet
    assert len(hits[0].snippet) <= len(hits[0].content)


def test_make_snippet_windows_around_hit():
    content = "发布前需通过单元测试与代码评审；上线使用镜像 tag 部署，回滚时切换回上一个稳定 tag 并观察 10 分钟核心指标。"
    snippet = make_snippet(content, "回滚怎么做", width=30)
    assert "回滚" in snippet
    assert snippet in content or "…" in snippet


def test_make_snippet_falls_back_to_prefix_when_no_token_matched():
    content = "员工每日 9:30 前打卡，迟到 30 分钟以内记一次迟到。"
    assert make_snippet(content, "zzzz", width=10).endswith("…")
