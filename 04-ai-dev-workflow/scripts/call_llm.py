#!/usr/bin/env python3
"""调用 OpenAI 兼容的 Chat Completions 接口执行代码审查 / 单测生成。

只依赖标准库，便于在 GitHub Actions 中直接运行。

用法：
  python scripts/call_llm.py --prompt prompts/code-review.md --diff diff.txt --out review.json
"""
import argparse
import json
import os
import sys
import urllib.error
import urllib.request


def build_prompt(template_path: str, diff: str) -> str:
    with open(template_path, "r", encoding="utf-8") as f:
        template = f.read()
    return template.replace("{{DIFF}}", diff).replace("{{SOURCE_CODE}}", diff)


def call_llm(prompt: str, timeout: int = 60) -> str:
    base_url = os.getenv("LLM_BASE_URL", "").rstrip("/")
    api_key = os.getenv("LLM_API_KEY", "")
    model = os.getenv("LLM_MODEL", "qwen-plus")
    if not base_url:
        raise RuntimeError("LLM_BASE_URL is not configured")

    payload = {
        "model": model,
        "temperature": 0.1,
        "messages": [
            {"role": "system", "content": "你是严谨的 Java 代码评审员，只输出合法 JSON。"},
            {"role": "user", "content": prompt},
        ],
    }
    headers = {"Content-Type": "application/json"}
    if api_key:
        headers["Authorization"] = f"Bearer {api_key}"
    req = urllib.request.Request(
        f"{base_url}/chat/completions",
        data=json.dumps(payload).encode("utf-8"),
        headers=headers,
        method="POST",
    )
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        data = json.loads(resp.read().decode("utf-8"))
    return data["choices"][0]["message"]["content"]


def extract_json(text: str) -> dict:
    cleaned = text.strip().replace("```json", "").replace("```", "").strip()
    start = cleaned.find("{")
    end = cleaned.rfind("}")
    if start == -1 or end == -1:
        raise ValueError("model output is not JSON")
    return json.loads(cleaned[start : end + 1])


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--prompt", required=True)
    parser.add_argument("--diff", required=True)
    parser.add_argument("--out", required=True)
    parser.add_argument("--max-diff-chars", type=int, default=12000)
    args = parser.parse_args()

    with open(args.diff, "r", encoding="utf-8", errors="ignore") as f:
        diff = f.read()[: args.max_diff_chars]
    prompt = build_prompt(args.prompt, diff)

    try:
        content = call_llm(prompt)
        try:
            result = extract_json(content)
        except (ValueError, json.JSONDecodeError):
            # 非 JSON 输出（例如单测生成场景）：原样保存模型文本
            result = {"content": content, "summary": "raw text output"}
    except (RuntimeError, urllib.error.URLError, KeyError) as exc:
        # 模型不可用时降级为「仅提示不阻断」，不拖垮交付
        result = {"issues": [], "summary": f"AI review skipped: {exc}", "skipped": True}

    with open(args.out, "w", encoding="utf-8") as f:
        json.dump(result, f, ensure_ascii=False, indent=2)
    print(f"review result written to {args.out}: {result.get('summary')}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
