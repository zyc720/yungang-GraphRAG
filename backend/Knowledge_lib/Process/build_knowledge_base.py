#!/usr/bin/env python3
"""Build one enriched dictionary-entry JSONL table from the source Markdown.

The pipeline is deterministic: headings and entry text come from the source
document, while retrieval metadata is derived with explicit rules. It does not
call an LLM or rewrite the dictionary text.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import re
from collections import Counter
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Iterable

from schemas import DetailRag, DictionaryEntry, SourceRef


CATEGORY_ALIASES = {
    "寺院洞窟": "寺院洞窟",
    "历史": "历史",
    "佛教": "佛教",
    "窟龛形制": "窟龛形制",
    "佛教造像": "佛教造像",
    "佛经故事": "佛经故事",
    "装饰图案": "装饰图案",
    "音乐舞蹈": "音乐舞蹈",
    "石窟附属": "石窟附属",
    "石窟关联": "石窟关联",
    "碑文铭记": "碑文铭记",
    "保护管理": "保护管理",
    "考古文论": "考古文论",
    "历史人物": "历史人物",
    "访问·辞赋": "考察访问、词赋",
    "考察访问、词赋": "考察访问、词赋",
}

CATEGORY_ORDER = list(dict.fromkeys(CATEGORY_ALIASES.values()))
STOP_HEADINGS = {"云冈石窟编号洞窟现存佛教造像数量统计表", "词目笔画索引"}
OBSOLETE_OUTPUTS = {
    "evidence_spatial.jsonl",
    "evidence_theme.jsonl",
    "evidence_event.jsonl",
    "evidence_document.jsonl",
    "manifest.json",
}

IMAGE_RE = re.compile(r"^\s*!\[[^]]*]\([^)]*\)\s*(?:\\\s*)?$")
HEADING_RE = re.compile(r"^(#{1,6})\s+(.+?)\s*$")
PINYIN_SUFFIX_RE = re.compile(
    r"\s*\([^()]*[a-zA-Zāáǎàēéěèīíǐìōóǒòūúǔùüǖǘǚǜńňǹḿ]+[^()]*\)\s*$"
)
CAVE_RE = re.compile(r"第\s*(\d+(?:\s*-\s*\d+)?)\s*窟")
CAVE_TITLE_RE = re.compile(r"第(\d+)(?:-(\d+))?窟")
ALIAS_CLAUSE_RE = re.compile(r"(?:又名|亦称|也称|俗称|原名)[：:]?([^。；]+)")
QUOTED_NAME_RE = re.compile(r"[“\"]([^”\"]+)[”\"]")
RELATED_ENTRY_RE = re.compile(r"(?:参见|见)\s*[“\"]([^”\"]+)[”\"]\s*条")


@dataclass
class ParsedEntry:
    category: str
    title_raw: str
    title: str
    text: str
    line_start: int
    line_end: int


def compact_heading(value: str) -> str:
    return re.sub(r"\s+", "", value).strip()


def normalize_title(raw: str) -> str:
    title = PINYIN_SUFFIX_RE.sub("", raw).strip()
    title = re.sub(r"第\s*(\d+)\s*-\s*(\d+)\s*窟", r"第\1-\2窟", title)
    title = re.sub(r"第\s*(\d+)\s*窟", r"第\1窟", title)
    return re.sub(r"\s+", " ", title).strip()


def normalize_category_heading(raw: str) -> str | None:
    compact = compact_heading(raw).replace("辞赋", "词赋")
    for alias, canonical in CATEGORY_ALIASES.items():
        if compact == compact_heading(alias).replace("辞赋", "词赋"):
            return canonical
    return None


def clean_body(lines: list[str]) -> str:
    kept = [line.rstrip() for line in lines if not IMAGE_RE.match(line)]
    paragraphs: list[str] = []
    current: list[str] = []
    for line in kept:
        stripped = line.strip()
        if not stripped:
            if current:
                paragraphs.append("".join(current))
                current = []
            continue
        current.append(stripped.removesuffix("  "))
    if current:
        paragraphs.append("".join(current))
    return "\n\n".join(paragraphs).strip()


def find_body_start(lines: list[str]) -> int:
    history_positions = [
        i for i, line in enumerate(lines) if normalize_category_heading(line.lstrip("# ").strip()) == "历史"
    ]
    if not history_positions:
        raise ValueError("未找到正文分类“历史”")
    history = history_positions[-1]
    starts = [
        i
        for i, line in enumerate(lines[:history])
        if normalize_category_heading(line.lstrip("# ").strip()) == "寺院洞窟"
    ]
    if not starts:
        raise ValueError("未找到正文分类“寺院洞窟”")
    return starts[-1]


def parse_entries(source: Path) -> list[ParsedEntry]:
    lines = source.read_text(encoding="utf-8").splitlines()
    start = find_body_start(lines)
    entries: list[ParsedEntry] = []
    category: str | None = None
    title_raw: str | None = None
    body: list[str] = []
    entry_line_start = 0

    def flush(end_line: int) -> None:
        nonlocal title_raw, body
        if category and title_raw:
            text = clean_body(body)
            if text:
                entries.append(
                    ParsedEntry(
                        category=category,
                        title_raw=title_raw,
                        title=normalize_title(title_raw),
                        text=text,
                        line_start=entry_line_start,
                        line_end=end_line,
                    )
                )
        title_raw = None
        body = []

    for index in range(start, len(lines)):
        line = lines[index]
        heading = HEADING_RE.match(line)
        if heading:
            level, raw_heading = len(heading.group(1)), heading.group(2).strip()
            canonical_category = normalize_category_heading(raw_heading)
            if canonical_category:
                flush(index)
                category = canonical_category
                continue
            if normalize_title(raw_heading) in STOP_HEADINGS:
                flush(index)
                break
            if category and level == 2:
                flush(index)
                title_raw = raw_heading
                entry_line_start = index + 1
                continue
        if title_raw:
            body.append(line)
    else:
        flush(len(lines))

    return entries


def stable_id(prefix: str, *values: str) -> str:
    digest = hashlib.sha1("\x1f".join(values).encode("utf-8")).hexdigest()[:12].upper()
    return f"{prefix}-{digest}"


def unique(values: Iterable[str]) -> list[str]:
    return list(dict.fromkeys(value for value in values if value))


def chinese_number(value: int) -> str:
    digits = "零一二三四五六七八九"
    if value < 10:
        return digits[value]
    if value < 20:
        return "十" + (digits[value % 10] if value % 10 else "")
    if value < 100:
        return digits[value // 10] + "十" + (digits[value % 10] if value % 10 else "")
    return str(value)


def cave_ids_for(title: str, text: str) -> list[str]:
    return unique(normalize_title(match.group(0)) for match in CAVE_RE.finditer(f"{title}\n{text}"))


def aliases_for(title: str, text: str, is_cave_entry: bool) -> list[str]:
    aliases = [
        normalize_title(quoted.group(1))
        for clause in ALIAS_CLAUSE_RE.finditer(text)
        for quoted in QUOTED_NAME_RE.finditer(clause.group(1))
    ]
    if is_cave_entry:
        match = CAVE_TITLE_RE.fullmatch(title)
        if match:
            main_number = int(match.group(1))
            suffix = match.group(2)
            aliases.append(title.removeprefix("第"))
            if suffix is None:
                aliases.append(f"第{chinese_number(main_number)}窟")
    return unique(alias for alias in aliases if alias != title)


def related_entries_for(text: str) -> list[str]:
    return unique(normalize_title(match.group(1)) for match in RELATED_ENTRY_RE.finditer(text))


def detail_rag_for(cave_id: str) -> DetailRag:
    match = CAVE_TITLE_RE.fullmatch(cave_id)
    if not match:
        raise ValueError(f"无法识别洞窟编号：{cave_id}")
    main_cave = f"第{match.group(1)}窟"
    return DetailRag(
        status="available" if main_cave == "第38窟" else "planned",
        name=f"{main_cave}空间级RAG系统",
    )


def write_jsonl(path: Path, rows: Iterable[dict[str, Any]]) -> int:
    count = 0
    with path.open("w", encoding="utf-8") as handle:
        for row in rows:
            handle.write(json.dumps(row, ensure_ascii=False, separators=(",", ":")) + "\n")
            count += 1
    return count


def build(source: Path, output: Path) -> dict[str, Any]:
    entries = parse_entries(source)
    output.mkdir(parents=True, exist_ok=True)
    for filename in OBSOLETE_OUTPUTS:
        (output / filename).unlink(missing_ok=True)

    rows: list[dict[str, Any]] = []
    category_counts: Counter[str] = Counter()
    for entry in entries:
        entry_id = stable_id("YGD-ENTRY", entry.category, entry.title)
        is_cave_entry = CAVE_TITLE_RE.fullmatch(entry.title) is not None
        cave_ids = cave_ids_for(entry.title, entry.text)
        detail_rag = detail_rag_for(cave_ids[0]) if is_cave_entry else None
        model = DictionaryEntry(
            entry_id=entry_id,
            category=entry.category,
            entry_title=entry.title,
            aliases=aliases_for(entry.title, entry.text, is_cave_entry),
            hierarchy_path=["云冈石窟辞典", entry.category, entry.title],
            cave_ids=cave_ids,
            related_entries=related_entries_for(entry.text),
            is_cave_entry=is_cave_entry,
            detail_rag=detail_rag,
            text=entry.text,
            source=SourceRef(line_start=entry.line_start, line_end=entry.line_end),
        )
        rows.append(model.model_dump(mode="json", exclude_none=True))
        category_counts[entry.category] += 1

    count = write_jsonl(output / "dictionary_entries.jsonl", rows)
    return {
        "status": "ok",
        "schema_version": "2.0.0",
        "source": source.name,
        "source_sha256": hashlib.sha256(source.read_bytes()).hexdigest(),
        "output": "dictionary_entries.jsonl",
        "entries": count,
        "categories": CATEGORY_ORDER,
        "entry_counts_by_category": dict(category_counts),
    }


def main() -> None:
    process_dir = Path(__file__).resolve().parent
    knowledge_dir = process_dir.parent
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source", type=Path, default=knowledge_dir / "云冈石窟辞典.md")
    parser.add_argument("--output", type=Path, default=knowledge_dir / "output")
    args = parser.parse_args()
    result = build(args.source, args.output)
    print(json.dumps(result, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
