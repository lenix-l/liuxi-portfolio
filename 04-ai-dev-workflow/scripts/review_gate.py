#!/usr/bin/env python3
"""AI Code Review 闸门：解析审查结果 JSON，输出 Step Summary 并决定是否阻断合并。

阻断规则：
  - 存在 severity == high 的问题 -> exit 1（阻断）
  - 模型调用被跳过（skipped=true）-> 只提示不阻断
  - 其余情况 -> exit 0

用法：
  python scripts/review_gate.py --input examples/review-sample.json --summary summary.md
"""
import argparse
import json
import os
import sys
from collections import Counter

SEVERITY_ORDER = {"high": 3, "medium": 2, "low": 1}


def load_result(path: str) -> dict:
    with open(path, "r", encoding="utf-8") as f:
        data = json.load(f)
    if not isinstance(data, dict):
        raise ValueError("review result must be a JSON object")
    data.setdefault("issues", [])
    return data


def render_summary(result: dict, blocking: bool) -> str:
    issues = result.get("issues", [])
    by_type = Counter(i.get("type", "UNKNOWN") for i in issues)
    by_severity = Counter(i.get("severity", "low") for i in issues)
    lines = []
    lines.append("## AI Code Review 闸门结果")
    lines.append("")
    if result.get("skipped"):
        lines.append(f"> 模型未调用，已跳过阻断：{result.get('summary', '')}")
        lines.append("")
    lines.append(f"- 结论：{'**阻断合并**（存在 high 级别问题）' if blocking else '通过（无 high 级别问题）'}")
    lines.append(f"- 问题总数：{len(issues)}")
    lines.append(f"- 按类型：{dict(by_type) if by_type else '无'}")
    lines.append(f"- 按级别：{dict(by_severity) if by_severity else '无'}")
    lines.append("")
    if issues:
        lines.append("| 级别 | 类型 | 位置 | 问题 | 建议 |")
        lines.append("| --- | --- | --- | --- | --- |")
        sorted_issues = sorted(issues, key=lambda i: -SEVERITY_ORDER.get(i.get("severity", "low"), 0))
        for issue in sorted_issues:
            lines.append(
                "| {severity} | {type} | {file}:{line} | {message} | {suggestion} |".format(
                    severity=issue.get("severity", ""),
                    type=issue.get("type", ""),
                    file=issue.get("file", ""),
                    line=issue.get("line", ""),
                    message=str(issue.get("message", "")).replace("|", "\\|"),
                    suggestion=str(issue.get("suggestion", "")).replace("|", "\\|"),
                )
            )
    return "\n".join(lines) + "\n"


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--input", required=True)
    parser.add_argument("--summary", default="")
    args = parser.parse_args()

    result = load_result(args.input)
    issues = result.get("issues", [])
    skipped = bool(result.get("skipped"))
    blocking = (not skipped) and any(i.get("severity") == "high" for i in issues)

    summary = render_summary(result, blocking)
    print(summary)
    if args.summary:
        with open(args.summary, "a", encoding="utf-8") as f:
            f.write(summary)
    step_summary = os.getenv("GITHUB_STEP_SUMMARY")
    if step_summary:
        with open(step_summary, "a", encoding="utf-8") as f:
            f.write(summary)

    if blocking:
        print("::error::AI Code Review 发现 high 级别问题，阻断合并")
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
