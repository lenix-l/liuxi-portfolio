"""权限服务：用户 → 部门 → 文档库 三级权限映射，Redis 缓存用户可访问的文档库集合。"""
from typing import Iterable, List, Optional, Set

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import DeptKbPermission, KnowledgeBase, User

CACHE_KEY_PREFIX = "perm:user_kb:"


class PermissionService:
    def __init__(self, db: Session, redis_client=None, ttl_seconds: int = 600) -> None:
        self.db = db
        self.redis = redis_client
        self.ttl_seconds = ttl_seconds

    def _cache_key(self, user_id: int) -> str:
        return f"{CACHE_KEY_PREFIX}{user_id}"

    def _read_cache(self, user_id: int) -> Optional[Set[int]]:
        if self.redis is None:
            return None
        try:
            cached = self.redis.get(self._cache_key(user_id))
        except Exception:
            return None
        if cached is None:
            return None
        if isinstance(cached, bytes):
            cached = cached.decode("utf-8")
        if cached == "":
            return set()
        return {int(x) for x in cached.split(",") if x}

    def _write_cache(self, user_id: int, kb_ids: Set[int]) -> None:
        if self.redis is None:
            return
        value = ",".join(str(x) for x in sorted(kb_ids))
        try:
            self.redis.setex(self._cache_key(user_id), self.ttl_seconds, value)
        except Exception:
            pass

    def evict(self, user_id: int) -> None:
        if self.redis is None:
            return
        try:
            self.redis.delete(self._cache_key(user_id))
        except Exception:
            pass

    def allowed_kb_ids(self, user_id: int) -> Set[int]:
        """返回用户有权限访问的文档库 ID 集合：先读缓存，未命中再查库并回填。"""
        cached = self._read_cache(user_id)
        if cached is not None:
            return cached

        dept_id = self.db.scalar(select(User.dept_id).where(User.id == user_id))
        if dept_id is None:
            # 用户不存在：缓存空集合，避免无效请求持续穿透数据库
            self._write_cache(user_id, set())
            return set()
        rows = self.db.scalars(
            select(DeptKbPermission.kb_id).where(DeptKbPermission.dept_id == dept_id)
        ).all()
        kb_ids = {int(x) for x in rows}
        self._write_cache(user_id, kb_ids)
        return kb_ids

    def allowed_kbs(self, user_id: int) -> List[KnowledgeBase]:
        kb_ids = self.allowed_kb_ids(user_id)
        if not kb_ids:
            return []
        rows = self.db.scalars(select(KnowledgeBase).where(KnowledgeBase.id.in_(kb_ids))).all()
        return list(rows)

    def allowed_tools(self, user_id: int, candidate_tools: Iterable[str]) -> List[str]:
        """先按权限过滤文档库，再只保留这些文档库开放的工具，避免模型越权调用。"""
        candidates = set(candidate_tools)
        tools: List[str] = []
        for kb in self.allowed_kbs(user_id):
            for tool in (kb.tools or "").split(","):
                tool = tool.strip()
                if tool and tool in candidates and tool not in tools:
                    tools.append(tool)
        return tools
