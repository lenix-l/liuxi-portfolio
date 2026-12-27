"""多智能体基础设施：消息、消息总线与 Agent 基类。

Agent 之间只通过消息协作：编排器发请求消息（sender=orchestrator），Agent 处理完回响应消息；
总线记录全部消息并写结构化日志（node=agent），响应里的 agent_trace 就来自这里。
"""
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional

from app.core.logging import log_agent


@dataclass
class AgentMessage:
    seq: int
    sender: str
    receiver: str
    action: str
    detail: str = ""
    # payload 仅进程内传递结构化数据（如 hits），不进入响应与日志
    payload: Dict[str, Any] = field(default_factory=dict)


class MessageBus:
    """一次问答对应一个总线实例：按顺序记录消息，并逐条写 agent 日志。"""

    def __init__(self, trace_id: str) -> None:
        self.trace_id = trace_id
        self.messages: List[AgentMessage] = []

    def send(
        self,
        sender: str,
        receiver: str,
        action: str,
        payload: Optional[Dict[str, Any]] = None,
        detail: str = "",
    ) -> AgentMessage:
        message = AgentMessage(
            seq=len(self.messages) + 1,
            sender=sender,
            receiver=receiver,
            action=action,
            detail=detail,
            payload=payload or {},
        )
        self.messages.append(message)
        log_agent(
            self.trace_id,
            seq=message.seq,
            sender=sender,
            receiver=receiver,
            action=action,
            detail=detail,
        )
        return message


class BaseAgent:
    """所有 Agent 的基类：声明名称与职责说明，子类实现各自的处理入口。"""

    name = "agent"
    role = ""

    @property
    def info(self) -> Dict[str, str]:
        return {"name": self.name, "role": self.role}
