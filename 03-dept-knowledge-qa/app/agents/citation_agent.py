"""引用校验 Agent：负责「生成 + 核验」，不接触权限与检索范围。

流程：
1. 未配置模型（LLM_BASE_URL 为空）时，直接用抽取式回答（自带 [1]），核验通过；
2. 配置了模型时调用模型生成回答，逐条核验引用：回答非空、至少一个 [n]、编号全部落在 sources 范围内，
   或以固定前缀「未在知识库中找到足够依据」拒答且不带编号；
3. 核验不通过时带着失败原因要求模型重答（默认最多 2 次），仍不通过则回退抽取式回答并标记 fallback，
   保证任何情况下返回给用户的回答都能回溯到 sources；
4. 每次调用与修订都通过消息总线留痕，最终返回 VerificationReport 供审计。
"""
import re
from dataclasses import dataclass
from typing import List

from app.agents.base import BaseAgent, MessageBus
from app.schemas import VerificationCheck, VerificationReport
from app.services.llm import ABSTAIN_TEXT, LLMClient, extract_citations
from app.services.retrieval import Hit


@dataclass
class CitationOutcome:
    answer: str
    evidence_status: str
    verification: VerificationReport


class CitationAgent(BaseAgent):
    name = "citation_agent"
    role = "引用校验：调用模型生成带 [n] 的回答，核验引用有效性与拒答文案，不通过则重答或回退抽取式"

    def __init__(self, llm: LLMClient, max_attempts: int = 2) -> None:
        self.llm = llm
        self.max_attempts = max(1, max_attempts)

    def run(self, question: str, hits: List[Hit], bus: MessageBus) -> CitationOutcome:
        if not self.llm.base_url:
            answer = self.llm.extractive_answer(hits)
            report = self._verify(answer, hits, source="extractive", attempts=0)
            return self._finish(answer, report, bus)

        failures: List[str] = []
        last_report: VerificationReport = self._empty_report("failed", 0)
        attempts_used = 0
        for attempt in range(1, self.max_attempts + 1):
            attempts_used = attempt
            revision_note = failures[-1] if failures else ""
            action = "revise" if revision_note else "generate"
            bus.send(
                "citation_agent",
                "llm",
                action,
                detail=f"attempt={attempt}" + (f" reason={revision_note}" if revision_note else ""),
            )
            try:
                text = self.llm.generate(question, hits, revision_note)
            except Exception as exc:
                failures.append(f"模型调用失败（{exc.__class__.__name__}）")
                bus.send("llm", "citation_agent", "draft", detail=f"attempt={attempt} error")
                continue

            bus.send("llm", "citation_agent", "draft", detail=f"attempt={attempt} chars={len(text)}")
            report = self._verify(text, hits, source="llm", attempts=attempt)
            if report.status in ("passed", "abstained"):
                return self._finish(text, report, bus)
            last_report = report
            failures.append(self._failure_reason(report))

        # 模型多轮都未给出可回溯答案：回退到带 [1] 的抽取式回答，保证仍可核对原文
        answer = self.llm.extractive_answer(hits)
        report = self._verify(answer, hits, source="extractive", attempts=attempts_used)
        report = report.model_copy(
            update={
                "status": "fallback",
                "fallback_reason": failures[-1] if failures else "模型未给出可回溯的答案",
            }
        )
        if last_report.status == "failed":
            # 保留最后一次模型校验的明细，便于排查模型为什么没过
            report = report.model_copy(update={"checks": last_report.checks or report.checks})
        return self._finish(answer, report, bus)

    def _finish(self, answer: str, report: VerificationReport, bus: MessageBus) -> CitationOutcome:
        bus.send(
            "citation_agent",
            "orchestrator",
            "verified",
            detail=(
                f"status={report.status} source={report.answer_source} "
                f"attempts={report.attempts} cited={report.cited}"
            ),
        )
        evidence_status = "insufficient" if report.status == "abstained" else "supported"
        return CitationOutcome(answer=answer, evidence_status=evidence_status, verification=report)

    @staticmethod
    def _verify(answer: str, hits: List[Hit], source: str, attempts: int) -> VerificationReport:
        text = (answer or "").strip()
        source_count = len(hits)
        raw_numbers = [int(raw) for raw in re.findall(r"\[(\d+)\]", text)]
        cited = extract_citations(text, source_count)
        invalid = sorted({n for n in raw_numbers if not 1 <= n <= source_count})
        abstained = text.startswith(ABSTAIN_TEXT)

        if abstained:
            checks = [
                VerificationCheck(name="non_empty", passed=bool(text), detail="回答不能为空"),
                VerificationCheck(
                    name="abstain_prefix",
                    passed=not raw_numbers,
                    detail="资料不足的拒答文案不应带引用编号",
                ),
            ]
            status = "abstained" if all(c.passed for c in checks) else "failed"
        else:
            checks = [
                VerificationCheck(name="non_empty", passed=bool(text), detail="回答不能为空"),
                VerificationCheck(
                    name="citation_present",
                    passed=bool(raw_numbers),
                    detail="回答至少包含一个 [n] 引用",
                ),
                VerificationCheck(
                    name="citation_in_range",
                    passed=not invalid,
                    detail=f"引用编号必须落在 1..{source_count}",
                ),
            ]
            status = "passed" if all(c.passed for c in checks) else "failed"
        return VerificationReport(
            status=status,
            answer_source=source,
            attempts=attempts,
            cited=cited,
            invalid_citations=invalid,
            checks=checks,
        )

    @staticmethod
    def _failure_reason(report: VerificationReport) -> str:
        failed = [c.detail for c in report.checks if not c.passed]
        return "；".join(failed) if failed else "引用校验未通过"

    @staticmethod
    def _empty_report(status: str, attempts: int) -> VerificationReport:
        return VerificationReport(
            status=status, answer_source="llm", attempts=attempts, cited=[], invalid_citations=[], checks=[]
        )
