"""结构化日志：意图识别、工具过滤、检索、结果返回四个节点统一输出 JSON 行。"""
import json
import logging
import time
from typing import Any

from app.config import settings

logger = logging.getLogger("knowledge_qa")
logger.setLevel(settings.log_level)


class JsonFormatter(logging.Formatter):
    def format(self, record: logging.LogRecord) -> str:
        payload: dict[str, Any] = {
            "ts": time.strftime("%Y-%m-%dT%H:%M:%S", time.localtime(record.created)),
            "level": record.levelname,
            "message": record.getMessage(),
        }
        extra = getattr(record, "extra_fields", None)
        if isinstance(extra, dict):
            payload.update(extra)
        return json.dumps(payload, ensure_ascii=False)


if not logger.handlers:
    handler = logging.StreamHandler()
    handler.setFormatter(JsonFormatter())
    logger.addHandler(handler)
    logger.propagate = False


def log_node(node: str, **fields: Any) -> None:
    """在链路节点输出一条结构化日志，便于按 trace_id 检索排障。"""
    logger.info(node, extra={"extra_fields": {"node": node, **fields}})


def log_agent(trace_id: str, **fields: Any) -> None:
    """多智能体协作消息日志（node=agent），与四个链路节点日志分开，便于单独统计 Agent 往返。"""
    logger.info("agent", extra={"extra_fields": {"node": "agent", "trace_id": trace_id, **fields}})
