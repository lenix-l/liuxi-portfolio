"""pytest 公共夹具：内存 SQLite 数据库、FakeRedis 与演示数据。"""
import sys
from pathlib import Path

import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.database import Base  # noqa: E402
from app.models import Department, DeptKbPermission, Document, KnowledgeBase, User  # noqa: E402


class FakeRedis:
    """最小化 Redis 替身：只实现权限缓存用到的 get / setex / delete。"""

    def __init__(self) -> None:
        self.store = {}
        self.ttl = {}
        self.get_calls = 0
        self.set_calls = 0

    def get(self, key):
        self.get_calls += 1
        return self.store.get(key)

    def setex(self, key, ttl, value):
        self.set_calls += 1
        self.store[key] = value
        self.ttl[key] = ttl

    def delete(self, key):
        self.store.pop(key, None)
        self.ttl.pop(key, None)


@pytest.fixture()
def db():
    engine = create_engine(
        "sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool
    )
    Base.metadata.create_all(engine)
    session_factory = sessionmaker(bind=engine, autoflush=False, autocommit=False)
    session = session_factory()
    try:
        yield session
    finally:
        session.close()


@pytest.fixture()
def redis_fake():
    return FakeRedis()


@pytest.fixture()
def seed(db):
    tech = Department(name="技术部")
    market = Department(name="市场部")
    hr = Department(name="人事部")
    db.add_all([tech, market, hr])
    db.flush()

    alice = User(username="alice", dept_id=tech.id)
    bob = User(username="bob", dept_id=market.id)
    carol = User(username="carol", dept_id=hr.id)
    db.add_all([alice, bob, carol])

    kb_tech = KnowledgeBase(name="技术文档库", dept_id=tech.id, tools="search_kb,summarize")
    kb_market = KnowledgeBase(name="市场资料库", dept_id=market.id, tools="search_kb")
    kb_hr = KnowledgeBase(name="人事制度库", dept_id=hr.id, tools="search_kb")
    db.add_all([kb_tech, kb_market, kb_hr])
    db.flush()

    db.add_all(
        [
            DeptKbPermission(dept_id=tech.id, kb_id=kb_tech.id),
            DeptKbPermission(dept_id=market.id, kb_id=kb_market.id),
        ]
    )
    db.add_all(
        [
            Document(
                kb_id=kb_tech.id,
                title="权限缓存设计说明",
                content="权限校验结果缓存在 Redis，key 为 perm:user_kb:{userId}，TTL 600 秒；"
                "缓存未命中时回源查询用户部门与部门文档库授权关系并回填。",
            ),
            Document(
                kb_id=kb_market.id,
                title="市场活动预算申请流程",
                content="市场活动预算需提前 5 个工作日在 OA 提交申请，注明活动目标、预计曝光量与费用明细。",
            ),
            Document(
                kb_id=kb_hr.id,
                title="员工考勤制度",
                content="员工每日 9:30 前打卡，迟到 30 分钟以内记一次迟到；请假需提前在系统提交。",
            ),
        ]
    )
    db.commit()
    return {
        "depts": {"tech": tech.id, "market": market.id, "hr": hr.id},
        "users": {"alice": alice.id, "bob": bob.id, "carol": carol.id},
        "kbs": {"tech": kb_tech.id, "market": kb_market.id, "hr": kb_hr.id},
    }
