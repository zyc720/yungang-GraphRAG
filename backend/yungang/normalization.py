"""Entity normalization utilities for Yungang Cave 38 graph extraction."""

from __future__ import annotations

import logging
import re
from collections.abc import Iterable

from langchain_community.graphs.graph_document import GraphDocument, Node, Relationship

from .schema import allowed_node_labels, allowed_relationship_types


YUNGANG_NODE_LABELS = set(allowed_node_labels())
YUNGANG_RELATION_TYPES = set(allowed_relationship_types())

ARCHITECTURAL_ANCHOR_TERMS = ("窟门", "门楣", "龛楣", "藻井", "柱", "梁", "斗拱", "宝帐")
WALL_SUBREGION_TERMS = ("上部", "中部", "下部", "左侧", "右侧", "东侧", "西侧", "南侧", "北侧")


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
    "niche": "佛龛",
    "龛": "佛龛",
    "佛龛": "佛龛",
    "architecture": "建筑构件",
    "architectural_element": "建筑构件",
    "ornament": "建筑构件",
    "decoration": "建筑构件",
    "pattern": "建筑构件",
    "motif": "建筑构件",
    "feature": "建筑构件",
    "characteristic": "建筑构件",
    "建筑构件": "建筑构件",
    "构件": "建筑构件",
    "装饰": "建筑构件",
    "纹样": "建筑构件",
    "statue": "佛像",
    "figure": "佛像",
    "buddha": "佛像",
    "bodhisattva": "佛像",
    "造像": "佛像",
    "佛像": "佛像",
    "佛": "佛像",
    "菩萨": "佛像",
    "attendant": "神仙胁侍",
    "deity_attendant": "神仙胁侍",
    "飞天": "神仙胁侍",
    "神仙胁侍": "神仙胁侍",
    "胁侍": "神仙胁侍",
    "天王": "神仙胁侍",
    "护法": "神仙胁侍",
    "donor": "世俗人物",
    "secular_figure": "世俗人物",
    "供养人": "世俗人物",
    "世俗人物": "世俗人物",
    "乐人": "世俗人物",
    "instrument": "乐器",
    "乐器": "乐器",
    "story": "佛教题材",
    "theme": "佛教题材",
    "subject": "佛教题材",
    "佛教题材": "佛教题材",
    "题材": "佛教题材",
    "narrative": "因缘故事",
    "因缘故事": "因缘故事",
    "本生故事": "因缘故事",
    "历史人物": "历史人物",
    "historical_figure": "历史人物",
    "时代": "时代",
    "period": "时代",
    "dynasty": "时代",
    "佛经文献": "佛经文献",
    "evidence": "佛经文献",
    "source": "佛经文献",
    "scripture": "佛经文献",
    "文献证据": "佛经文献",
}


RELATION_ALIASES = {
    "belongs_to": "属于",
    "is_part_of": "属于",
    "属于": "属于",
    "contains": "雕刻有",
    "has_part": "雕刻有",
    "has_niche": "雕刻有",
    "has_statue": "雕刻有",
    "includes": "雕刻有",
    "包含": "雕刻有",
    "包括": "雕刻有",
    "carved_with": "雕刻有",
    "has_carving": "雕刻有",
    "雕刻有": "雕刻有",
    "located_on_wall": "位于壁面",
    "located_in": "位于壁面",
    "is_located_in": "位于壁面",
    "位于": "位于壁面",
    "位于壁面": "位于壁面",
    "has_layer": "位于层级",
    "located_at_level": "位于层级",
    "位于层级": "位于层级",
    "spatial_relation": "左右相邻",
    "adjacent_to": "左右相邻",
    "左右相邻": "左右相邻",
    "depicts": "表现题材",
    "represents": "表现题材",
    "shows": "表现题材",
    "表现": "表现题材",
    "描绘": "表现题材",
    "表现题材": "表现题材",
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
    return {"洞窟", "壁面", "佛龛", "佛像", "佛教题材"}.issubset(labels)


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


def normalize_node(node: Node) -> tuple[str, str] | None:
    node_id = normalize_entity_id(str(node.id).strip() if node.id is not None else "")
    node_type = normalize_node_type(str(node.type).strip() if node.type is not None else "", node_id)
    if not node_id or not node_type or node_type not in YUNGANG_NODE_LABELS:
        return None
    return node_id, node_type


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
        if wall_name in text and any(term in text for term in WALL_SUBREGION_TERMS):
            suffix_terms = [term for term in WALL_SUBREGION_TERMS if term in text]
            suffix = "_".join(suffix_terms)
            return f"{canonical}_{suffix}"

    return text


def normalize_node_type(node_type: str, node_id: str) -> str:
    normalized_type = TYPE_ALIASES.get(_clean_type_key(node_type), node_type)
    inferred_type = infer_node_type_from_id(node_id)
    if inferred_type:
        return inferred_type
    return normalized_type


def infer_node_type_from_id(node_id: str) -> str | None:
    if node_id == "第38窟":
        return "洞窟"
    if node_id == "第38窟_窟顶":
        return "窟顶"
    if node_id in WALL_CANONICAL_IDS.values():
        return "壁面"
    if any(wall_id in node_id for wall_id in WALL_CANONICAL_IDS.values()) and any(
        term in node_id for term in WALL_SUBREGION_TERMS
    ):
        return "壁面"
    if any(term in node_id for term in ARCHITECTURAL_ANCHOR_TERMS + ("华绳", "纹", "莲花", "音乐树")):
        return "建筑构件"
    if "龛" in node_id:
        return "佛龛"
    if any(term in node_id for term in ("因缘", "本生")):
        return "因缘故事"
    if any(term in node_id for term in ("佛本行", "涅槃", "降魔", "成道", "出家", "投胎", "故事", "题材", "净土", "说法")):
        return "佛教题材"
    if any(term in node_id for term in ("琵琶", "箜篌", "鼓", "笛", "乐器")):
        return "乐器"
    if any(term in node_id for term in ("飞天", "胁侍", "天王", "护法", "伎乐天")):
        return "神仙胁侍"
    if any(term in node_id for term in ("供养人", "乐人", "工匠")):
        return "世俗人物"
    if any(term in node_id for term in ("佛", "菩萨", "力士", "主尊", "弟子")):
        return "佛像"
    if any(term in node_id for term in ("北魏", "太和", "和平", "5世纪", "时代", "时期")):
        return "时代"
    if any(term in node_id for term in ("经", "佛典", "文献", "法华", "佛本行集")):
        return "佛经文献"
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
        if node.type != "建筑构件":
            continue
        if not _is_cave_level_architectural_component(str(node.id), source_text):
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
                    "reason": "当前 chunk 描述第38窟洞窟形制，建筑构件需锚定到第38窟主空间。",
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

    cave = _ensure_node(node_lookup, "第38窟", "洞窟")
    existing = {
        (rel.source.id, rel.source.type, rel.type, rel.target.id, rel.target.type)
        for rel in relationships
    }
    inferred_relationships = []

    for node in list(node_lookup.values()):
        parent_wall_id = _parent_wall_for_subregion(str(node.id))
        if node.type != "壁面" or not parent_wall_id:
            continue

        parent_wall = _ensure_node(node_lookup, parent_wall_id, "壁面")
        for relationship in (
            Relationship(
                source=node,
                target=parent_wall,
                type="属于",
                properties={
                    "inferred_by": "yungang_wall_subregion_anchor",
                    "reason": "当前 chunk 描述壁面局部方位，局部区域需锚定到所属壁面。",
                },
            ),
            Relationship(
                source=parent_wall,
                target=cave,
                type="属于",
                properties={
                    "inferred_by": "yungang_wall_subregion_anchor",
                    "reason": "第38窟壁面属于第38窟主空间。",
                },
            ),
        ):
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
        logging.info("Yungang wall subregion anchor inference added %d relationships", len(inferred_relationships))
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
    inscription = _ensure_node(node_lookup, "《吴氏忠伟为亡息冠军将军华□侯吴天恩造像并窟》铭记", "佛经文献")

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
    node = node_lookup.get((node_id, node_type))
    if node is None:
        node = Node(id=node_id, type=node_type)
        node_lookup[(node.id, node.type)] = node
    return node


def _parent_wall_for_subregion(node_id: str) -> str | None:
    for wall_id in WALL_CANONICAL_IDS.values():
        if node_id.startswith(f"{wall_id}_"):
            return wall_id
    return None


def _has_cave38_context(source_text: str, node_lookup: dict[tuple[str, str], Node]) -> bool:
    if ("第38窟", "洞窟") in node_lookup:
        return True
    if any(str(node_id).startswith("第38窟_") for node_id, _ in node_lookup):
        return True
    return bool(re.search(r"(云冈)?第?\s*38\s*窟|第三十八窟|三十八窟|该窟|造像并窟", source_text or ""))


def _is_cave_level_architectural_component(node_id: str, source_text: str) -> bool:
    if node_id.startswith("第38窟_"):
        return True
    if any(term in node_id for term in ARCHITECTURAL_ANCHOR_TERMS):
        return True
    if node_id and node_id in source_text and any(term in node_id for term in ("门", "楣", "藻井", "柱", "梁")):
        return True
    return False


def _clean_text(value: str) -> str:
    return re.sub(r"\s+", "", value.strip().strip("`\"'“”‘’《》<>，,。；;：:"))


def _clean_type_key(value: str) -> str:
    return _clean_text(value).replace(" ", "_").replace("-", "_").lower()
