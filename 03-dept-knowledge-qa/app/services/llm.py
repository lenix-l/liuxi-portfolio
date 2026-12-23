"""大模型调用：兼容 OpenAI Chat Completions 协议；未配置或调用失败时降级为抽取式回答。"""
import json
from typing import List

import httpx

from app.config import settings
from app.services.retrieval import Hit

SYSTEM_PROMPT = (
    "你是部门知识库问答助手。只能依据给定的资料片段回答，不要编造资料之外的信息；"
    "如果资料不足以回答，请直接说明未在知识库中找到依据，并提示补充文档。回答控制在 200 字以内。"
)


class LLMClient:
    def __init__(self, base_url: str = "", api_key: str = "", model: str = "", timeout: float = 5.0) -> None:
        self.base_url = base_url
        self.api_key = api_key
        self.model = model
        self.timeout = timeout

    def answer(self, question: str, hits: List[Hit]) -> str:
        if not hits:
            return "未在你有权限的文档库中找到相关内容，请补充文档或换个问法。"
        if self.base_url:
            try:
                return self._call_llm(question, hits)
            except Exception:
                pass
        return self._extractive_answer(hits)

    def _call_llm(self, question: str, hits: List[Hit]) -> str:
        context = "\n\n".join(f"[{i + 1}] {h.title}\n{h.content}" for i, h in enumerate(hits))
        payload = {
            "model": self.model,
            "temperature": 0.1,
            "messages": [
                {"role": "system", "content": SYSTEM_PROMPT},
                {"role": "user", "content": f"资料：\n{context}\n\n问题：{question}"},
            ],
        }
        headers = {"Content-Type": "application/json"}
        if self.api_key:
            headers["Authorization"] = f"Bearer {self.api_key}"
        url = self.base_url.rstrip("/") + "/chat/completions"
        resp = httpx.post(url, json=payload, headers=headers, timeout=self.timeout)
        resp.raise_for_status()
        data = resp.json()
        return data["choices"][0]["message"]["content"].strip()

    @staticmethod
    def _extractive_answer(hits: List[Hit]) -> str:
        top = hits[0]
        content = top.content.strip().replace("\n", " ")
        if len(content) > 180:
            content = content[:180] + "…"
        return f"根据《{top.title}》：{content}"


def default_llm_client() -> LLMClient:
    return LLMClient(settings.llm_base_url, settings.llm_api_key, settings.llm_model, settings.llm_timeout)


def parse_json_response(text: str) -> dict:
    """容错解析模型返回的 JSON（去掉 markdown 代码块围栏）。"""
    cleaned = text.strip().replace("```json", "").replace("```", "").strip()
    return json.loads(cleaned)
