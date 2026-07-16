"""Chinese tokenization and deterministic long-entry chunking."""

from __future__ import annotations

import re


CAVE_RE = re.compile(r"(?:第\s*)?(\d+(?:\s*-\s*\d+)?)\s*窟")
CHINESE_CAVE_RE = re.compile(r"第([一二三四五六七八九十]{1,3})窟")
TOKEN_SEGMENT_RE = re.compile(r"[A-Za-z0-9]+|[\u3400-\u9fff]+")
SENTENCE_RE = re.compile(r".+?(?:[。！？；]|$)", re.S)


def normalize_cave_id(value: str) -> str:
    match = CAVE_RE.fullmatch(value.strip())
    if not match:
        return value.strip()
    number = re.sub(r"\s+", "", match.group(1))
    return f"第{number}窟"


def chinese_number_to_int(value: str) -> int:
    digits = {"一": 1, "二": 2, "三": 3, "四": 4, "五": 5, "六": 6, "七": 7, "八": 8, "九": 9}
    if value == "十":
        return 10
    if "十" in value:
        tens, ones = value.split("十", 1)
        return (digits.get(tens, 1) * 10) + digits.get(ones, 0)
    return digits[value]


def cave_ids_in(value: str) -> list[str]:
    positioned: list[tuple[int, str]] = [
        (match.start(), normalize_cave_id(match.group(0))) for match in CAVE_RE.finditer(value)
    ]
    positioned.extend(
        (match.start(), f"第{chinese_number_to_int(match.group(1))}窟")
        for match in CHINESE_CAVE_RE.finditer(value)
    )
    return list(dict.fromkeys(cave_id for _, cave_id in sorted(positioned)))


def tokenize(value: str) -> list[str]:
    tokens: list[str] = []
    for segment in TOKEN_SEGMENT_RE.findall(value.lower()):
        if segment.isascii():
            tokens.append(segment)
            continue
        characters = list(segment)
        tokens.extend(characters)
        tokens.extend("".join(characters[index : index + 2]) for index in range(len(characters) - 1))
    return tokens


def split_long_text(text: str, max_chars: int, overlap_chars: int) -> list[str]:
    if len(text) <= max_chars:
        return [text]

    sentences = [match.group(0).strip() for match in SENTENCE_RE.finditer(text) if match.group(0).strip()]
    chunks: list[str] = []
    current = ""
    for sentence in sentences:
        if len(sentence) > max_chars:
            if current:
                chunks.append(current)
                current = ""
            start = 0
            step = max_chars - overlap_chars
            while start < len(sentence):
                chunks.append(sentence[start : start + max_chars])
                start += step
            continue
        if current and len(current) + len(sentence) > max_chars:
            chunks.append(current)
            allowed_overlap = min(overlap_chars, max_chars - len(sentence))
            overlap = current[-allowed_overlap:] if allowed_overlap else ""
            current = overlap + sentence
        else:
            current += sentence
    if current:
        chunks.append(current)
    return list(dict.fromkeys(chunk for chunk in chunks if chunk))
