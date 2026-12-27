"""意图识别 Agent：区分知识库提问与闲聊，纯规则实现，不消耗模型调用。"""
from typing import Dict, List

from app.agents.base import BaseAgent, MessageBus

TOOLS_BY_INTENT: Dict[str, List[str]] = {
    "kb_query": ["search_kb", "summarize"],
    "smalltalk": [],
}

SMALLTALK_KEYWORDS = ("你好", "您好", "hi", "hello", "谢谢", "感谢", "在吗", "你是谁")


def recognize_intent(question: str) -> str:
    text = question.strip().lower()
    if any(text == kw or text.startswith(kw) for kw in SMALLTALK_KEYWORDS):
        return "smalltalk"
    return "kb_query"


class IntentAgent(BaseAgent):
    name = "intent_agent"
    role = "意图识别：判断问题走知识库检索还是闲聊，决定后续可用的候选工具集"

    def run(self, question: str, bus: MessageBus) -> str:
        intent = recognize_intent(question)
        bus.send("intent_agent", "orchestrator", "classified", detail=intent)
        return intent
