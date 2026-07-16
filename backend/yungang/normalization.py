"""Entity normalization utilities for Yungang Cave 38 graph extraction."""

from __future__ import annotations

import logging
import re
from collections.abc import Iterable

from langchain_community.graphs.graph_document import GraphDocument, Node, Relationship

from .schema import allowed_node_labels, allowed_relationship_types


YUNGANG_NODE_LABELS = set(allowed_node_labels())
YUNGANG_RELATION_TYPES = set(allowed_relationship_types())

SPATIAL_COMPONENT_TERMS = ("窟门", "门楣", "龛楣", "龛柱", "龛顶", "龛外", "藻井", "柱", "梁", "斗拱", "宝帐")
WALL_SUBREGION_TERMS = (
    "上层",
    "中层",
    "下层",
    "上部",
    "中部",
    "下部",
    "龛下部",
    "左侧",
    "右侧",
    "东侧",
    "西侧",
    "南侧",
    "北侧",
    "正中",
    "中央",
    "两侧",
    "两端",
    "中心",
    "四周",
)


TYPE_ALIASES = {
    "cave": "洞窟",
    "cavern": "洞窟",
    "grotto": "洞窟",
    "洞窟": "洞窟",
    "窟": "洞窟",
    "wall": "壁面",
    "壁面": "壁面",
    "壁": "壁面",
    "ceiling": "窟顶",
    "窟顶": "窟顶",
    "顶壁": "窟顶",
    "region": "区域层级",
    "layer": "区域层级",
    "spatial_region": "区域层级",
    "区域": "区域层级",
    "区域层级": "区域层级",
    "层级": "区域层级",
    "局部区域": "区域层级",
    "niche": "佛龛",
    "龛": "佛龛",
    "佛龛": "佛龛",
    "佛传龛": "佛龛",
    "圆拱龛": "佛龛",
    "盝形龛": "佛龛",
    "屋形龛": "佛龛",
    "圆拱华绳龛": "佛龛",
    "天幕龛": "佛龛",
    "architecture": "区域层级",
    "architectural_element": "区域层级",
    "ornament": "区域层级",
    "decoration": "区域层级",
    "pattern": "区域层级",
    "motif": "区域层级",
    "feature": "区域层级",
    "characteristic": "区域层级",
    "建筑构件": "区域层级",
    "构件": "区域层级",
    "装饰": "区域层级",
    "纹样": "区域层级",
    "imageobject": "造像对象",
    "image_object": "造像对象",
    "statue": "造像对象",
    "figure": "造像对象",
    "buddha": "造像对象",
    "bodhisattva": "造像对象",
    "造像": "造像对象",
    "造像对象": "造像对象",
    "佛像": "造像对象",
    "佛": "造像对象",
    "菩萨": "造像对象",
    "attendant": "造像对象",
    "deity_attendant": "造像对象",
    "飞天": "造像对象",
    "神仙胁侍": "造像对象",
    "胁侍": "造像对象",
    "天王": "造像对象",
    "护法": "造像对象",
    "donor": "造像对象",
    "secular_figure": "造像对象",
    "供养人": "造像对象",
    "世俗人物": "造像对象",
    "乐人": "造像对象",
    "instrument": "乐器",
    "乐器": "乐器",
    "themestory": "题材故事",
    "theme_story": "题材故事",
    "story": "题材故事",
    "theme": "题材故事",
    "subject": "题材故事",
    "佛教题材": "题材故事",
    "题材": "题材故事",
    "题材故事": "题材故事",
    "narrative": "题材故事",
    "因缘故事": "题材故事",
    "本生故事": "题材故事",
    "历史人物": "历史人物",
    "historical_figure": "历史人物",
    "时代": "时代",
    "period": "时代",
    "dynasty": "时代",
    "textsource": "文献来源",
    "text_source": "文献来源",
    "佛经文献": "文献来源",
    "evidence": "文献来源",
    "source": "文献来源",
    "scripture": "文献来源",
    "文献证据": "文献来源",
    "文献来源": "文献来源",
}


RELATION_ALIASES = {
    "belongs_to": "属于",
    "is_part_of": "属于",
    "属于": "属于",
    "contains": "包含",
    "has_part": "包含",
    "has_niche": "包含",
    "includes": "包含",
    "包含": "包含",
    "包括": "包含",
    "carved_with": "雕刻有",
    "has_carving": "雕刻有",
    "has_statue": "雕刻有",
    "雕刻有": "雕刻有",
    "located_on_wall": "位于",
    "located_in": "位于",
    "is_located_in": "位于",
    "位于": "位于",
    "位于壁面": "位于",
    "has_layer": "位于",
    "located_at_level": "位于",
    "位于层级": "位于",
    "spatial_relation": "相邻",
    "adjacent_to": "相邻",
    "左右相邻": "相邻",
    "相邻": "相邻",
    "symmetric_with": "对称",
    "对称": "对称",
    "两侧对称": "对称",
    "depicts": "表现题材",
    "represents": "表现题材",
    "shows": "表现题材",
    "表现": "表现题材",
    "描绘": "表现题材",
    "表现题材": "表现题材",
    "has_role_object": "题材包含对象",
    "theme_contains": "题材包含对象",
    "题材包含对象": "题材包含对象",
    "holds": "手持",
    "手持": "手持",
    "accompanies": "伴奏",
    "伴奏": "伴奏",
    "dedicated_to": "追荐对象",
    "memorial_for": "追荐对象",
    "追荐": "追荐对象",
    "追荐对象": "追荐对象",
    "为亡者造": "追荐对象",
    "excavated_in": "开凿于",
    "开凿于": "开凿于",
    "classified_as": "属于时代",
    "belongs_to_period": "属于时代",
    "属于时代": "属于时代",
    "based_on": "依据文献",
    "supported_by": "依据文献",
    "依据文献": "依据文献",
    "evidenced_by": "依据文献",
}


WALL_CANONICAL_IDS = {
    "北壁": "第38窟_北壁",
    "南壁": "第38窟_南壁",
    "东壁": "第38窟_东壁",
    "西壁": "第38窟_西壁",
    "窟顶": "第38窟_窟顶",
    "顶壁": "第38窟_窟顶",
}


def is_yungang_preset_nodes(allowed_nodes: str | Iterable[str] | None) -> bool:
    if allowed_nodes is None:
        return False
    if isinstance(allowed_nodes, str):
        labels = {item.strip() for item in allowed_nodes.split(",") if item.strip()}
    else:
        labels = {str(item).strip() for item in allowed_nodes if str(item).strip()}
    return {"洞窟", "壁面", "区域层级", "佛龛", "造像对象", "题材故事"}.issubset(labels)


def normalize_yungang_graph_documents(graph_documents: list[GraphDocument]) -> list[GraphDocument]:
    normalized_nodes = 0
    normalized_relationships = 0
    dropped_relationships = 0

    for graph_document in graph_documents:
        node_lookup: dict[tuple[str, str], Node] = {}
        for node in graph_document.nodes:
            original = (node.id, node.type)
            normalized = normalize_node(node)
            if normalized is None:
                continue
            node.id, node.type = normalized
            node_lookup[(node.id, node.type)] = node
            if original != (node.id, node.type):
                normalized_nodes += 1

        cleaned_relationships = []
        for relationship in graph_document.relationships:
            if not relationship.source or not relationship.target:
                dropped_relationships += 1
                continue

            original_rel = (
                relationship.source.id,
                relationship.source.type,
                relationship.type,
                relationship.target.id,
                relationship.target.type,
            )
            normalized_source = normalize_node(relationship.source)
            normalized_target = normalize_node(relationship.target)
            normalized_relation = normalize_relation_type(relationship.type)

            if normalized_source is None or normalized_target is None or not normalized_relation:
                dropped_relationships += 1
                continue

            relationship.source.id, relationship.source.type = normalized_source
            relationship.target.id, relationship.target.type = normalized_target
            relationship.type = normalized_relation

            if relationship.source.id == relationship.target.id and relationship.source.type == relationship.target.type:
                dropped_relationships += 1
                continue

            node_lookup[(relationship.source.id, relationship.source.type)] = relationship.source
            node_lookup[(relationship.target.id, relationship.target.type)] = relationship.target
            cleaned_relationships.append(relationship)

            if original_rel != (
                relationship.source.id,
                relationship.source.type,
                relationship.type,
                relationship.target.id,
                relationship.target.type,
            ):
                normalized_relationships += 1

        cleaned_relationships.extend(
            _infer_cave_anchor_relationships(graph_document, node_lookup, cleaned_relationships)
        )
        cleaned_relationships.extend(
            _infer_wall_subregion_anchor_relationships(graph_document, node_lookup, cleaned_relationships)
        )
        cleaned_relationships.extend(
            _infer_inscription_patron_relationships(graph_document, node_lookup, cleaned_relationships)
        )

        graph_document.nodes = list(node_lookup.values())
        graph_document.relationships = _deduplicate_relationships(cleaned_relationships)

    logging.info(
        "Yungang normalization completed: normalized_nodes=%d, normalized_relationships=%d, dropped_relationships=%d",
        normalized_nodes,
        normalized_relationships,
        dropped_relationships,
    )
    return graph_documents


# Patterns that should NEVER be classified as 文献来源, regardless of what the LLM says.
# These are checked after type normalization to catch LLM misclassifications.
_NON_TEXT_SOURCE_PATTERNS = (
    r"^图\s*\d+$",                          # 图1, 图2, 图 2 — figure captions
    r"云冈石窟群",                            # physical cave complex, not a text
    r"^西部窟群",                             # western cave cluster
    r"^第?\d+窟(_(北|南|东|西)壁)?$",         # standalone cave/wall ids: 第38窟, 第38窟_北壁
    r"^第?\d+窟_(窟顶)$",                     # 第38窟_窟顶
)

def _validate_and_fix_node_type(node_id: str, node_type: str) -> str | None:
    """Reject or fix node types that are clearly wrong for the given entity name.

    Only acts on names that match explicit blacklist patterns — does NOT
    apply a general "does this look like a text source?" heuristic, because
    titles like "第38窟的形制与雕刻艺术" don't contain obvious keywords.
    """
    if node_type == "文献来源":
        for pattern in _NON_TEXT_SOURCE_PATTERNS:
            if re.search(pattern, node_id):
                # Try to infer correct type instead. If nothing fits, drop the entity.
                inferred = infer_node_type_from_id(node_id)
                if inferred and inferred in YUNGANG_NODE_LABELS:
                    logging.info(
                        "Yungang type guard: '%s' was labeled 文献来源 but matches "
                        "non-text-source pattern '%s'; reclassifying to '%s'.",
                        node_id, pattern, inferred,
                    )
                    return inferred
                logging.info(
                    "Yungang type guard: '%s' was labeled 文献来源 but matches "
                    "non-text-source pattern '%s'; dropping entity.",
                    node_id, pattern,
                )
                return None
    return node_type


def normalize_node(node: Node) -> tuple[str, str] | None:
    node_id = normalize_entity_id(str(node.id).strip() if node.id is not None else "")
    node_type = normalize_node_type(str(node.type).strip() if node.type is not None else "", node_id)
    if not node_id or not node_type or node_type not in YUNGANG_NODE_LABELS:
        return None
    # Guard against known LLM type misclassifications
    corrected_type = _validate_and_fix_node_type(node_id, node_type)
    if corrected_type is None or corrected_type not in YUNGANG_NODE_LABELS:
        return None
    return node_id, corrected_type


def normalize_entity_id(value: str) -> str:
    text = _clean_text(value)
    if not text:
        return ""

    if re.fullmatch(r"(云冈石窟)?(云冈)?(第?三十八窟|第?38窟|38窟)", text):
        return "第38窟"

    text = re.sub(r"云冈石窟第?38窟", "第38窟", text)
    text = re.sub(r"云冈第?38窟", "第38窟", text)
    text = text.replace("第三十八窟", "第38窟").replace("三十八窟", "第38窟")
    text = text.replace("北璧", "北壁").replace("南璧", "南壁").replace("东璧", "东壁").replace("西璧", "西壁")
    text = text.replace("涅架", "涅槃").replace("释迎", "释迦")

    for wall_name, canonical in WALL_CANONICAL_IDS.items():
        if text == wall_name or text in {f"第38窟{wall_name}", f"第38窟_{wall_name}"}:
            return canonical
        if text.startswith(f"第38窟{wall_name}") and text != f"第38窟{wall_name}":
            return text.replace(f"第38窟{wall_name}", wall_name, 1)
        if text.startswith(f"第38窟_{wall_name}") and text != f"第38窟_{wall_name}":
            return text.replace(f"第38窟_{wall_name}", wall_name, 1).replace(f"{wall_name}_", wall_name, 1)

    return text


def normalize_node_type(node_type: str, node_id: str) -> str:
    normalized_type = TYPE_ALIASES.get(_clean_type_key(node_type), node_type)
    inferred_type = infer_node_type_from_id(node_id)
    if inferred_type:
        return inferred_type
    return normalized_type


def infer_node_type_from_id(node_id: str) -> str | None:
    explicit_story_terms = ("故事", "题材")
    story_terms = ("因缘", "本生", "佛本行", "降魔", "成道", "出家", "投胎", "净土", "说法")
    figure_terms = (
        "佛",
        "释迦",
        "多宝",
        "菩萨",
        "力士",
        "主尊",
        "主像",
        "造像",
        "供养像",
        "坐佛",
        "立佛",
        "倚坐佛",
        "小坐佛",
        "弟子",
        "童子",
        "供养人",
        "飞天",
        "胁侍",
        "天王",
        "护法",
        "伎乐",
        "乐神",
        "侍从",
        "僮仆",
        "天人",
        "化生",
        "舞人",
        "舞人像",
        "太子",
        "须跋陀罗",
        "龙",
    )
    if node_id == "第38窟":
        return "洞窟"
    if node_id == "第38窟_窟顶":
        return "窟顶"
    if node_id in WALL_CANONICAL_IDS.values():
        return "壁面"
    if any(term in node_id for term in explicit_story_terms):
        return "题材故事"
    if "龛" in node_id and not any(term in node_id for term in SPATIAL_COMPONENT_TERMS):
        return "佛龛"
    if any(term in node_id for term in figure_terms):
        return "造像对象"
    if any(term in node_id for term in story_terms):
        return "题材故事"
    if any(term in node_id for term in ("琵琶", "箜篌", "鼓", "笛", "乐器")):
        return "乐器"
    if any(wall_name in node_id for wall_name in WALL_CANONICAL_IDS) and any(
        term in node_id for term in WALL_SUBREGION_TERMS
    ):
        return "区域层级"
    if any(term in node_id for term in ("中心莲花区", "四周方格", "天人区", "龛下部", "下部", "上部", "中部")):
        return "区域层级"
    if any(term in node_id for term in SPATIAL_COMPONENT_TERMS):
        return "区域层级"
    if any(term in node_id for term in ("北魏", "太和", "和平", "5世纪", "时代", "时期")):
        return "时代"
    if any(term in node_id for term in ("经", "佛典", "文献", "法华", "佛本行集")):
        return "文献来源"
    return None


def normalize_relation_type(relation_type: str | None) -> str:
    if relation_type is None:
        return ""
    relation = str(relation_type).strip().replace(" ", "_").replace("-", "_")
    if not relation:
        return ""
    normalized = RELATION_ALIASES.get(_clean_type_key(relation), relation)
    if normalized not in YUNGANG_RELATION_TYPES:
        return ""
    return normalized


def _deduplicate_relationships(relationships: list[Relationship]) -> list[Relationship]:
    deduped = []
    seen = set()
    for rel in relationships:
        key = (rel.source.id, rel.source.type, rel.type, rel.target.id, rel.target.type)
        if key in seen:
            continue
        seen.add(key)
        deduped.append(rel)
    return deduped


def _infer_cave_anchor_relationships(
    graph_document: GraphDocument,
    node_lookup: dict[tuple[str, str], Node],
    relationships: list[Relationship],
) -> list[Relationship]:
    source_text = graph_document.source.page_content if graph_document.source else ""
    if not _has_cave38_context(source_text, node_lookup):
        return []

    cave = node_lookup.get(("第38窟", "洞窟"))
    if cave is None:
        cave = Node(id="第38窟", type="洞窟")
        node_lookup[(cave.id, cave.type)] = cave

    existing = {
        (rel.source.id, rel.source.type, rel.type, rel.target.id, rel.target.type)
        for rel in relationships
    }
    inferred_relationships = []
    for node in list(node_lookup.values()):
        if node.id == cave.id and node.type == cave.type:
            continue
        if node.type not in {"壁面", "窟顶", "区域层级"}:
            continue
        if node.type == "区域层级" and not _is_cave_level_region(str(node.id), source_text):
            continue
        key = (node.id, node.type, "属于", cave.id, cave.type)
        if key in existing:
            continue
        inferred_relationships.append(
            Relationship(
                source=node,
                target=cave,
                type="属于",
                properties={
                    "inferred_by": "yungang_cave_anchor",
                    "reason": "当前 chunk 描述第38窟空间，壁面、窟顶或洞窟级局部区域需锚定到第38窟主空间。",
                },
            )
        )
        existing.add(key)

    if inferred_relationships:
        logging.info("Yungang cave anchor inference added %d relationships", len(inferred_relationships))
    return inferred_relationships


def _infer_wall_subregion_anchor_relationships(
    graph_document: GraphDocument,
    node_lookup: dict[tuple[str, str], Node],
    relationships: list[Relationship],
) -> list[Relationship]:
    source_text = graph_document.source.page_content if graph_document.source else ""
    if not _has_cave38_context(source_text, node_lookup):
        return []

    existing = {
        (rel.source.id, rel.source.type, rel.type, rel.target.id, rel.target.type)
        for rel in relationships
    }
    inferred_relationships = []

    for node in list(node_lookup.values()):
        parent = _parent_space_for_node(str(node.id), str(node.type))
        if not parent:
            continue
        parent_id, parent_type = parent
        if node.id == parent_id and node.type == parent_type:
            continue

        parent_node = _ensure_node(node_lookup, parent_id, parent_type)
        relation_type = "属于" if node.type == "区域层级" else "位于"
        candidates = [
            Relationship(
                source=node,
                target=parent_node,
                type=relation_type,
                properties={
                    "inferred_by": "yungang_space_anchor",
                    "reason": "当前 chunk 描述壁面或窟顶局部方位，对象需锚定到所属上位空间。",
                },
            )
        ]

        if node.type in {"区域层级", "佛龛", "造像对象", "题材故事"}:
            candidates.append(
                Relationship(
                    source=parent_node,
                    target=node,
                    type="包含",
                    properties={
                        "inferred_by": "yungang_space_anchor",
                        "reason": "补充上位空间到对象的包含关系，便于 GraphRAG 从空间扩展到可截图对象。",
                    },
                )
            )

        cave = _ensure_node(node_lookup, "第38窟", "洞窟")
        if parent_type in {"壁面", "窟顶"}:
            candidates.append(
                Relationship(
                    source=parent_node,
                    target=cave,
                    type="属于",
                    properties={
                        "inferred_by": "yungang_space_anchor",
                        "reason": "第38窟壁面或窟顶属于第38窟主空间。",
                    },
                )
            )
        elif parent_type == "区域层级":
            grand_parent = _parent_space_for_node(parent_id, parent_type)
            if grand_parent:
                grand_parent_id, grand_parent_type = grand_parent
                grand_parent_node = _ensure_node(node_lookup, grand_parent_id, grand_parent_type)
                candidates.extend(
                    [
                        Relationship(
                            source=parent_node,
                            target=grand_parent_node,
                            type="属于",
                            properties={
                                "inferred_by": "yungang_space_anchor",
                                "reason": "区域层级需继续锚定到所属壁面或窟顶。",
                            },
                        ),
                        Relationship(
                            source=grand_parent_node,
                            target=parent_node,
                            type="包含",
                            properties={
                                "inferred_by": "yungang_space_anchor",
                                "reason": "补充壁面或窟顶到区域层级的包含关系，便于从空间扩展到局部对象。",
                            },
                        ),
                    ]
                )
                if grand_parent_type in {"壁面", "窟顶"}:
                    candidates.append(
                        Relationship(
                            source=grand_parent_node,
                            target=cave,
                            type="属于",
                            properties={
                                "inferred_by": "yungang_space_anchor",
                                "reason": "第38窟壁面或窟顶属于第38窟主空间。",
                            },
                        )
                    )

        for relationship in candidates:
            key = (
                relationship.source.id,
                relationship.source.type,
                relationship.type,
                relationship.target.id,
                relationship.target.type,
            )
            if key in existing:
                continue
            inferred_relationships.append(relationship)
            existing.add(key)

    if inferred_relationships:
        logging.info("Yungang spatial anchor inference added %d relationships", len(inferred_relationships))
    return inferred_relationships


def _infer_inscription_patron_relationships(
    graph_document: GraphDocument,
    node_lookup: dict[tuple[str, str], Node],
    relationships: list[Relationship],
) -> list[Relationship]:
    source_text = graph_document.source.page_content if graph_document.source else ""
    normalized_text = _clean_text(source_text)
    if not _has_cave38_context(source_text, node_lookup):
        return []
    if "吴天恩" not in normalized_text or not re.search(r"为亡息.*吴天恩.*造像并窟", normalized_text):
        return []

    cave = _ensure_node(node_lookup, "第38窟", "洞窟")
    dedicatee = _ensure_node(node_lookup, "吴天恩", "历史人物")
    inscription = _ensure_node(node_lookup, "《吴氏忠伟为亡息冠军将军华□侯吴天恩造像并窟》铭记", "文献来源")

    candidates = [
        Relationship(
            source=cave,
            target=dedicatee,
            type="追荐对象",
            properties={
                "inferred_by": "yungang_inscription_pattern",
                "reason": "题记中的“为亡息...吴天恩造像并窟”表明吴天恩是该窟/造像的追荐对象。",
            },
        ),
        Relationship(
            source=cave,
            target=inscription,
            type="依据文献",
            properties={
                "inferred_by": "yungang_inscription_pattern",
                "reason": "门楣上方镌刻的造像并窟铭记是该关系的文本依据。",
            },
        ),
        Relationship(
            source=dedicatee,
            target=inscription,
            type="依据文献",
            properties={
                "inferred_by": "yungang_inscription_pattern",
                "reason": "吴天恩姓名见于门楣题记。",
            },
        ),
    ]

    existing = {
        (rel.source.id, rel.source.type, rel.type, rel.target.id, rel.target.type)
        for rel in relationships
    }
    inferred_relationships = []
    for relationship in candidates:
        key = (
            relationship.source.id,
            relationship.source.type,
            relationship.type,
            relationship.target.id,
            relationship.target.type,
        )
        if key in existing:
            continue
        inferred_relationships.append(relationship)
        existing.add(key)

    if inferred_relationships:
        logging.info("Yungang inscription inference added %d relationships", len(inferred_relationships))
    return inferred_relationships


def _ensure_node(node_lookup: dict[tuple[str, str], Node], node_id: str, node_type: str) -> Node:
    normalized_id = normalize_entity_id(node_id)
    normalized_type = normalize_node_type(node_type, normalized_id)
    if normalized_type not in YUNGANG_NODE_LABELS:
        normalized_type = node_type
    node = node_lookup.get((normalized_id, normalized_type))
    if node is None:
        node = Node(id=normalized_id, type=normalized_type)
        node_lookup[(node.id, node.type)] = node
    return node


def _parent_space_for_node(node_id: str, node_type: str) -> tuple[str, str] | None:
    if node_type == "区域层级":
        return _parent_space_for_region(node_id)
    if node_type in {"佛龛", "造像对象", "题材故事"}:
        region_id = _region_anchor_from_name(node_id)
        if region_id and region_id != node_id:
            return region_id, "区域层级"
        return _parent_space_for_region(node_id)
    return None


def _parent_space_for_region(node_id: str) -> tuple[str, str] | None:
    for wall_name in ("北壁", "南壁", "东壁", "西壁"):
        if node_id.startswith(wall_name):
            return WALL_CANONICAL_IDS[wall_name], "壁面"
    if node_id.startswith("窟顶") and node_id != "第38窟_窟顶":
        return WALL_CANONICAL_IDS["窟顶"], "窟顶"
    for wall_name, wall_id in WALL_CANONICAL_IDS.items():
        if node_id.startswith(f"{wall_id}_") and node_id != wall_id:
            parent_type = "窟顶" if wall_name in {"窟顶", "顶壁"} else "壁面"
            return wall_id, parent_type
    return None


def _region_anchor_from_name(node_id: str) -> str | None:
    for wall_name in ("北壁", "南壁", "东壁", "西壁"):
        if not node_id.startswith(wall_name):
            continue
        rest = node_id[len(wall_name) :]
        side = ""
        for side_term in ("东侧", "西侧", "南侧", "北侧", "左侧", "右侧", "正中", "中央", "两侧", "两端"):
            if rest.startswith(side_term):
                side = side_term
                rest = rest[len(side_term) :]
                break
        for level_term in ("龛下部", "上层", "中层", "下层", "上部", "中部", "下部"):
            if rest.startswith(level_term):
                return f"{wall_name}{side}{level_term}"
        if side:
            return f"{wall_name}{side}"

    if node_id.startswith("窟顶"):
        rest = node_id[len("窟顶") :]
        for region_term in (
            "中心莲花区",
            "四周方格伎乐区",
            "四周方格区",
            "东侧天人区",
            "西侧天人区",
            "中心",
            "正中",
            "四周",
            "东侧",
            "西侧",
        ):
            region_id = f"窟顶{region_term}"
            if rest.startswith(region_term) and node_id != region_id:
                return region_id
    return None


def _has_cave38_context(source_text: str, node_lookup: dict[tuple[str, str], Node]) -> bool:
    if ("第38窟", "洞窟") in node_lookup:
        return True
    if any(str(node_id).startswith("第38窟_") for node_id, _ in node_lookup):
        return True
    if any(str(node_id).startswith(("北壁", "南壁", "东壁", "西壁", "窟顶")) for node_id, _ in node_lookup):
        return True
    return bool(re.search(r"(云冈)?第?\s*38\s*窟|第三十八窟|三十八窟|该窟|造像并窟", source_text or ""))


def _is_cave_level_region(node_id: str, source_text: str) -> bool:
    if _parent_space_for_region(node_id):
        return False
    if node_id.startswith("第38窟_"):
        return True
    if any(term in node_id for term in SPATIAL_COMPONENT_TERMS):
        return True
    if node_id and node_id in source_text and any(term in node_id for term in ("门", "楣", "藻井", "柱", "梁")):
        return True
    return False


def _clean_text(value: str) -> str:
    return re.sub(r"\s+", "", value.strip().strip("`\"'“”‘’《》<>，,。；;：:"))


def _clean_type_key(value: str) -> str:
    return _clean_text(value).replace(" ", "_").replace("-", "_").lower()
