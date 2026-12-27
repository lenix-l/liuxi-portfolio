"""大模型调用：兼容 OpenAI Chat Completions 协议；未配置、调用失败或回答缺少有效引用时降级为抽取式回答。"""
import json
import re
from typing import List

import httpx

from app.config import settings
from app.services.retrieval import Hit

# 检索无命中时返回给用户的固定提示（不调用模型，避免幻觉）
NO_EVIDENCE_TEXT = "未在你有权限的文档库中找到相关内容，请补充文档或换个问法。"
# 模型判断「资料不足以回答」时要求输出的固定前缀，用于上层标记 evidence_status=insufficient
ABSTAIN_TEXT = "未在知识库中找到足够依据"

SYSTEM_PROMPT = (
    "你是部门知识库问答助手。只能依据给定的资料片段回答，不要编造资料之外的信息。"
    "每条结论句末必须标注资料编号，如 [1] 或 [1][2]，编号只能取自给定资料。"
    f"如果资料不足以回答，只输出「{ABSTAIN_TEXT}」，不要输出任何编号，也不要补充资料外的推测。"
    "回答控制在 200 字以内。"
)


def extract_citations(answer: str, source_count: int) -> List[int]:
    """按出现顺序提取回答中有效的 [n] 引用编号（去重；越界编号忽略）。"""
    cited: List[int] = []
    for raw in re.findall(r"\[(\d+)\]", answer or ""):
        index = int(raw)
        if 1 <= index <= source_count and index not in cited:
            cited.append(index)
    return cited


def has_valid_citations(answer: str, source_count: int) -> bool:
    """回答至少引用一条资料，且所有 [n] 编号都落在 sources 范围内时才视为可回溯。"""
    numbers = [int(raw) for raw in re.findall(r"\[(\d+)\]", answer or "")]
    return bool(numbers) and all(1 <= n <= source_count for n in numbers)


class LLMClient:
    def __init__(self, base_url: str = "", api_key: str = "", model: str = "", timeout: float = 5.0) -> None:
        self.base_url = base_url
        self.api_key = api_key
        self.model = model
        self.timeout = timeout

    def answer(self, question: str, hits: List[Hit]) -> str:
        if not hits:
            return NO_EVIDENCE_TEXT
        if self.base_url:
            try:
                text = self._call_llm(question, hits)
                # 模型明确表示资料不足，或回答可回溯到给定编号，才采用模型结果
                if text and (text.startswith(ABSTAIN_TEXT) or has_valid_citations(text, len(hits))):
                    return text
            except Exception:
                pass
        # 模型不可用、回答为空、没带引用或引用了不存在的编号：统一回退到带引用的抽取式回答
        return self.extractive_answer(hits)

    def generate(self, question: str, hits: List[Hit], revision_note: str = "") -> str:
        """单次模型生成：带 revision_note 时把上次引用校验失败原因写进提示词要求重答。

        不做校验、不吞异常，由 CitationAgent 决定重试、采纳还是回退抽取式。
        """
        if revision_note:
            return self._call_llm(question, hits, revision_note=revision_note)
        return self._call_llm(question, hits)

    def _call_llm(self, question: str, hits: List[Hit], revision_note: str = "") -> str:
        context = "\n\n".join(f"[{i + 1}] {h.title}\n{h.content}" for i, h in enumerate(hits))
        user_content = f"资料：\n{context}\n\n问题：{question}"
        if revision_note:
            user_content += (
                f"\n\n上次回答未通过引用校验：{revision_note}。"
                f"请重新回答，句末标注资料编号 [n]；资料不足只输出「{ABSTAIN_TEXT}」，不要输出编号。"
            )
        payload = {
            "model": self.model,
            "temperature": 0.1,
            "messages": [
                {"role": "system", "content": SYSTEM_PROMPT},
                {"role": "user", "content": user_content},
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
    def extractive_answer(hits: List[Hit]) -> str:
        top = hits[0]
        content = top.content.strip().replace("\n", " ")
        if len(content) > 180:
            content = content[:180] + "…"
        # [1] 与 sources 中 index=1 的条目对应，用户可据此回到原文
        return f"根据《{top.title}》[1]：{content}"


def default_llm_client() -> LLMClient:
    return LLMClient(settings.llm_base_url, settings.llm_api_key, settings.llm_model, settings.llm_timeout)


def parse_json_response(text: str) -> dict:
    """容错解析模型返回的 JSON（去掉 markdown 代码块围栏）。"""
    cleaned = text.strip().replace("```json", "").replace("```", "").strip()
    return json.loads(cleaned)
