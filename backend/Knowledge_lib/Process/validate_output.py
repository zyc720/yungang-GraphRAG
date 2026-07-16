#!/usr/bin/env python3
"""Validate the generated dictionary-entry JSONL table."""

from __future__ import annotations

import argparse
import json
from collections import Counter
from pathlib import Path

from schemas import DictionaryEntry


OUTPUT_NAME = "dictionary_entries.jsonl"


def read_jsonl(path: Path):
    with path.open(encoding="utf-8") as handle:
        for line_number, line in enumerate(handle, 1):
            if line.strip():
                yield line_number, json.loads(line)


def validate(output: Path) -> dict:
    jsonl_files = sorted(path.name for path in output.glob("*.jsonl"))
    if jsonl_files != [OUTPUT_NAME]:
        raise ValueError(f"output目录应只包含{OUTPUT_NAME}，实际为：{jsonl_files}")

    ids: set[str] = set()
    titles: set[tuple[str, str]] = set()
    category_counts: Counter[str] = Counter()
    cave_entries = 0
    entries_with_cave_ids = 0
    entries_with_related_entries = 0

    for line_number, raw in read_jsonl(output / OUTPUT_NAME):
        entry = DictionaryEntry.model_validate(raw)
        if entry.entry_id in ids:
            raise ValueError(f"{OUTPUT_NAME}:{line_number}: duplicate entry_id")
        ids.add(entry.entry_id)

        title_key = (entry.category, entry.entry_title)
        if title_key in titles:
            raise ValueError(f"{OUTPUT_NAME}:{line_number}: duplicate category/title")
        titles.add(title_key)

        if len(entry.aliases) != len(set(entry.aliases)):
            raise ValueError(f"{OUTPUT_NAME}:{line_number}: duplicate alias")
        if len(entry.cave_ids) != len(set(entry.cave_ids)):
            raise ValueError(f"{OUTPUT_NAME}:{line_number}: duplicate cave_id")
        if len(entry.related_entries) != len(set(entry.related_entries)):
            raise ValueError(f"{OUTPUT_NAME}:{line_number}: duplicate related entry")

        category_counts[entry.category] += 1
        cave_entries += int(entry.is_cave_entry)
        entries_with_cave_ids += int(bool(entry.cave_ids))
        entries_with_related_entries += int(bool(entry.related_entries))

    return {
        "status": "ok",
        "entries": len(ids),
        "categories": len(category_counts),
        "cave_entries": cave_entries,
        "entries_with_cave_ids": entries_with_cave_ids,
        "entries_with_related_entries": entries_with_related_entries,
        "files": [OUTPUT_NAME],
    }


def main() -> None:
    default_output = Path(__file__).resolve().parent.parent / "output"
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=default_output)
    args = parser.parse_args()
    result = validate(args.output)
    print(json.dumps(result, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
