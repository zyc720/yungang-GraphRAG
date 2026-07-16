"""Grounded answer generation for dictionary retrieval results."""

from __future__ import annotations

from typing import Protocol

from .models import RetrievalResult


SYSTEM_PROMPT = """你是云冈石窟辞典问答助手。
只能依据提供的《云冈石窟辞典》词条回答，不得补写检索上下文中没有的信息。
回答应先概括结论，再说明关键内容，并使用“[词条：词条名]”标明依据。
如果材料不足，要明确说明当前只能提供辞典范围内的信息。
不要把单窟空间级RAG系统尚未提供的空间细节当作已知事实。
"""


class AnswerGenerator(Protocol):
    def generate(self, query: str, context: str) -> str: ...


class OpenAICompatibleGenerator:
    def __init__(self, model: str, base_url: str | None = None, api_key: str | None = None):
        try:
            from openai import OpenAI
        except ImportError as exc:
            raise RuntimeError("生成答案需要安装openai Python客户端") from exc
        options = {}
        if base_url:
            options["base_url"] = base_url
        if api_key:
            options["api_key"] = api_key
        self.client = OpenAI(**options)
        self.model = model

    def generate(self, query: str, context: str) -> str:
        response = self.client.chat.completions.create(
            model=self.model,
            temperature=0,
            messages=[
                {"role": "system", "content": SYSTEM_PROMPT},
                {
                    "role": "user",
                    "content": f"用户问题：{query}\n\n以下是检索到的辞典材料：\n{context}",
                },
            ],
        )
        content = response.choices[0].message.content
        if not content:
            raise RuntimeError("生成模型返回了空答案")
        return content.strip()


def build_context(result: RetrievalResult, max_chars_per_hit: int = 1400) -> str:
    blocks: list[str] = []
    for index, hit in enumerate(result.hits, 1):
        source = hit.source
        source_label = source.get("book", "云冈石窟辞典")
        if source.get("line_start"):
            source_label += f"，Markdown第{source['line_start']}-{source.get('line_end', source['line_start'])}行"
        blocks.append(
            f"材料{index}\n"
            f"分类：{hit.category}\n"
            f"词条：{hit.entry_title}\n"
            f"来源：{source_label}\n"
            f"正文：{hit.text[:max_chars_per_hit]}"
        )
    return "\n\n".join(blocks)


def extractive_fallback(result: RetrievalResult) -> str:
    if not result.hits:
        return "当前词条表中没有检索到足以回答该问题的相关内容。"
    sections = ["根据《云冈石窟辞典》，检索到以下相关信息："]
    for index, hit in enumerate(result.hits[:3], 1):
        excerpt = hit.text if len(hit.text) <= 500 else hit.text[:500].rstrip() + "……"
        sections.append(f"{index}. [词条：{hit.entry_title}] {excerpt}")
    return "\n\n".join(sections)
