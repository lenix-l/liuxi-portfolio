"""Agent 注册表：编排器按名称取用 Agent，新增角色时不必改动其他节点。"""
from typing import Dict, List

from app.agents.base import BaseAgent


class AgentRegistry:
    def __init__(self) -> None:
        self._agents: Dict[str, BaseAgent] = {}

    def register(self, agent: BaseAgent) -> BaseAgent:
        if not agent.name or agent.name in self._agents:
            raise ValueError(f"Agent 名称缺失或重复: {agent.name!r}")
        self._agents[agent.name] = agent
        return agent

    def get(self, name: str) -> BaseAgent:
        if name not in self._agents:
            raise KeyError(f"未注册的 Agent: {name}")
        return self._agents[name]

    def names(self) -> List[str]:
        return list(self._agents.keys())

    def describe(self) -> List[Dict[str, str]]:
        """列出已注册 Agent 的名称与职责，便于 /api/agents 展示与排障。"""
        return [agent.info for agent in self._agents.values()]
