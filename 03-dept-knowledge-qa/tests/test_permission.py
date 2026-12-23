"""权限服务测试：缓存命中、未命中回源、TTL、失效、工具过滤。"""
from sqlalchemy import delete

from app.models import DeptKbPermission
from app.services.permission import CACHE_KEY_PREFIX, PermissionService


def test_cache_miss_loads_from_db_and_fills_cache(db, redis_fake, seed):
    service = PermissionService(db, redis_fake, ttl_seconds=600)
    alice = seed["users"]["alice"]

    kb_ids = service.allowed_kb_ids(alice)

    assert kb_ids == {seed["kbs"]["tech"]}
    key = f"{CACHE_KEY_PREFIX}{alice}"
    assert redis_fake.store[key] == str(seed["kbs"]["tech"])
    assert redis_fake.ttl[key] == 600


def test_cache_hit_skips_database(db, redis_fake, seed):
    service = PermissionService(db, redis_fake, ttl_seconds=600)
    alice = seed["users"]["alice"]
    assert service.allowed_kb_ids(alice) == {seed["kbs"]["tech"]}

    # 删除数据库中的授权关系：如果仍能返回旧结果，说明命中缓存且没有查库
    db.execute(delete(DeptKbPermission))
    db.commit()
    assert service.allowed_kb_ids(alice) == {seed["kbs"]["tech"]}

    # 主动失效缓存后回源，拿到最新（空）权限
    service.evict(alice)
    assert service.allowed_kb_ids(alice) == set()


def test_empty_permission_is_cached_as_empty_string(db, redis_fake, seed):
    service = PermissionService(db, redis_fake, ttl_seconds=600)
    carol = seed["users"]["carol"]

    assert service.allowed_kb_ids(carol) == set()
    assert redis_fake.store[f"{CACHE_KEY_PREFIX}{carol}"] == ""


def test_unknown_user_returns_empty_without_error(db, redis_fake):
    service = PermissionService(db, redis_fake)
    assert service.allowed_kb_ids(9999) == set()


def test_redis_failure_falls_back_to_database(db, seed):
    class BrokenRedis:
        def get(self, key):
            raise ConnectionError("redis down")

        def setex(self, key, ttl, value):
            raise ConnectionError("redis down")

        def delete(self, key):
            raise ConnectionError("redis down")

    service = PermissionService(db, BrokenRedis(), ttl_seconds=600)
    assert service.allowed_kb_ids(seed["users"]["alice"]) == {seed["kbs"]["tech"]}


def test_tools_filtered_by_allowed_kb(db, redis_fake, seed):
    service = PermissionService(db, redis_fake, ttl_seconds=600)

    assert service.allowed_tools(seed["users"]["alice"], ["search_kb", "summarize"]) == [
        "search_kb",
        "summarize",
    ]
    # 市场部文档库只开放 search_kb，summarize 不能越权出现
    assert service.allowed_tools(seed["users"]["bob"], ["search_kb", "summarize"]) == ["search_kb"]
    # 人事部 carol 没有任何文档库授权，工具集为空
    assert service.allowed_tools(seed["users"]["carol"], ["search_kb", "summarize"]) == []
