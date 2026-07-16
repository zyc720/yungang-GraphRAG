"""Attach local Yungang north-wall image paths to existing graph entities."""

from __future__ import annotations

import logging
import re
from dataclasses import dataclass
from pathlib import Path


IMAGE_PROPERTY = "image_path"
CROP_PROPERTY = "crop_path"
DEFAULT_LABELME_DOC = Path(__file__).resolve().parents[1] / "labelme_name.md"


@dataclass(frozen=True)
class NorthWallObject:
    number: int
    name: str
    label: str

    @property
    def image_path(self) -> str:
        return f"backend/images/yg38_{self.label}.jpg"

    @property
    def crop_path(self) -> str:
        return f"backend/crops/yg38_{self.label}.png"


# Explicit near-synonym table for existing graph node ids. This keeps image
# binding out of the LLM extraction prompt/schema and makes future review easy.
ENTITY_ALIASES_BY_OBJECT_NUMBER: dict[int, tuple[str, ...]] = {
    1: ("北壁上层", "北壁龛外上层", "北壁龛外上部"),
    2: ("北壁中层",),
    3: ("北壁下层", "北壁龛外下层"),
    4: ("北壁中层尖楣圆拱龛", "北壁中间佛龛", "北壁龛", "圆拱华绳龛"),
    5: ("北壁上层供养像", "供养像"),
    6: ("释迦佛、多宝佛", "释迦佛", "多宝佛"),
    7: ("龛楣禅定小坐佛", "九尊禅定小坐佛"),
    8: ("主龛胁侍菩萨", "二菩萨"),
    9: ("西侧倚坐佛", "倚坐佛像"),
    10: ("西侧胡跪童子",),
    11: ("西侧立菩萨",),
    12: ("释迦涅槃主像",),
    13: ("涅槃上层五弟子",),
    14: ("涅槃中层举哀弟子",),
    15: ("须跋陀罗造像", "梵志像"),
    16: ("涅槃下层六身伎乐", "六身伎乐", "六伎乐"),
    17: ("下层幢倒乐神", "幢倒乐神"),
    18: ("幢倒乐神旁伴奏伎乐", "伎乐"),
    19: ("乘象投胎菩萨及持伞侍从",),
    20: ("踰城出家太子及持伞侍从", "悉达太子"),
    21: ("下层男供养人、持香炉弟子、僮仆", "四身男供养人"),
    22: ("下层女供养人、托钵弟子、随侍", "三身女供养人"),
    23: ("释迦、多宝二佛并坐题材",),
    24: ("罗睺罗因缘故事",),
    25: ("释迦涅槃故事",),
    26: ("乘象投胎故事", "乘象投胎"),
    27: ("踰城出家故事", "踰城出家"),
    28: ("幢倒乐神 / 百戏世俗供养题材", "杂伎音乐"),
}


def parse_labelme_doc(path: Path = DEFAULT_LABELME_DOC) -> dict[int, NorthWallObject]:
    all_lines = path.read_text(encoding="utf-8").splitlines()
    lines: list[str] = []
    in_object_section = False
    for line in all_lines:
        if "28个对象命名方案" in line:
            in_object_section = True
            continue
        if in_object_section and line.startswith("# 二、"):
            break
        if in_object_section:
            lines.append(line)

    objects: dict[int, NorthWallObject] = {}
    for index, line in enumerate(lines):
        match = re.match(r"^\s*(\d{1,2})\.\s+(.+?)\s*$", line)
        if not match:
            continue

        number = int(match.group(1))
        if number < 1 or number > 28:
            continue

        label = None
        for next_line in lines[index + 1 : index + 5]:
            label_match = re.search(r"`([^`]+)`", next_line)
            if label_match:
                label = label_match.group(1).strip()
                break
        if not label:
            raise ValueError(f"Missing LabelMe label for object {number}: {match.group(2).strip()}")

        objects[number] = NorthWallObject(
            number=number,
            name=match.group(2).strip(),
            label=label,
        )

    missing = sorted(set(range(1, 29)) - set(objects))
    if missing:
        raise ValueError(f"Missing object numbers in {path}: {missing}")
    return objects


def build_image_path_rows(path: Path = DEFAULT_LABELME_DOC) -> list[dict[str, str]]:
    objects = parse_labelme_doc(path)
    rows: list[dict[str, str]] = []
    seen_entity_ids: dict[str, int] = {}

    for number, aliases in ENTITY_ALIASES_BY_OBJECT_NUMBER.items():
        obj = objects[number]
        for entity_id in aliases:
            previous = seen_entity_ids.get(entity_id)
            if previous and previous != number:
                raise ValueError(
                    f"Entity alias {entity_id!r} is assigned to both object "
                    f"{previous} and object {number}"
                )
            seen_entity_ids[entity_id] = number
            rows.append(
                {
                    "object_number": number,
                    "object_name": obj.name,
                    "entity_id": entity_id,
                    "image_path": obj.image_path,
                    "crop_path": obj.crop_path,
                }
            )
    return rows


def attach_north_wall_image_paths(graph, labelme_doc: Path = DEFAULT_LABELME_DOC) -> int:
    """Set image_path/crop_path on existing __Entity__ nodes.

    All __Entity__ nodes receive both properties. Matched north-wall entities get
    non-empty paths; unmatched entities keep empty strings.
    """
    from src.make_relationships import execute_graph_query

    rows = build_image_path_rows(labelme_doc)
    query = f"""
    MATCH (n:__Entity__)
    SET n.{IMAGE_PROPERTY} = '', n.{CROP_PROPERTY} = ''
    WITH count(n) AS total_entities
    UNWIND $rows AS row
    MATCH (n:__Entity__ {{id: row.entity_id}})
    SET n.{IMAGE_PROPERTY} = row.image_path,
        n.{CROP_PROPERTY} = row.crop_path
    RETURN total_entities, count(n) AS updated_nodes, collect(n.id) AS matched_entity_ids
    """
    result = execute_graph_query(graph, query, params={"rows": rows})
    updated_nodes = result[0].get("updated_nodes", 0) if result else 0
    logging.info(
        "Attached north-wall image paths to %s entity nodes. matched_entity_ids=%s",
        updated_nodes,
        result[0].get("matched_entity_ids", []) if result else [],
    )
    return updated_nodes
