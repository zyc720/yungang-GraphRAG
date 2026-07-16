"""Maintenance helpers for keeping the Yungang graph inside its whitelist."""

from __future__ import annotations

from typing import Any

from .normalization import normalize_node_type, normalize_relation_type
from .schema import allowed_node_labels, allowed_relationship_types


BASE_ENTITY_LABEL = "__Entity__"


def cleanup_yungang_schema_drift(graph) -> dict[str, Any]:
    """Canonicalize existing Yungang entity labels and relationships.

    The importer for image paths must not create schema elements, but historical
    extractions may have left English labels or relation types in the graph.
    This helper maps known aliases back to the active Yungang whitelist and
    deletes entity-entity relationships that cannot be mapped safely.
    """

    relation_result = _cleanup_relationship_types(graph)
    label_result = _cleanup_node_labels(graph)
    spatial_result = cleanup_yungang_spatial_relationships(graph)
    remaining_result = _count_remaining_schema_drift(graph)
    return {
        "relationships": relation_result,
        "labels": label_result,
        "spatial_relationships": spatial_result,
        "remaining": remaining_result,
    }


def cleanup_yungang_spatial_relationships(graph) -> dict[str, Any]:
    """Delete known spatially impossible relationships in Cave 38 north wall.

    Some historical extractions attached the central round-arched niche to
    北壁上层 because the PDF chunk mentions upper-level decoration and the
    central niche in adjacent sentences. The niche is a middle/central object,
    while 北壁上层 should only carry upper-level donor images.
    """

    rows = graph.query(
        """
        MATCH (a:__Entity__)-[r]->(b:__Entity__)
        WHERE type(r) IN ["位于", "属于", "包含", "雕刻有"]
          AND (
            (
              b.id = "北壁上层"
              AND (
                a.id CONTAINS "北壁正中"
                OR a.id CONTAINS "北壁中层"
                OR a.id CONTAINS "中间佛龛"
                OR a.id CONTAINS "圆拱华绳龛"
                OR a.id CONTAINS "圆拱龛"
                OR a.id CONTAINS "华绳龛"
              )
            )
            OR (
              a.id = "北壁上层"
              AND (
                b.id CONTAINS "北壁正中"
                OR b.id CONTAINS "北壁中层"
                OR b.id CONTAINS "中间佛龛"
                OR b.id CONTAINS "圆拱华绳龛"
                OR b.id CONTAINS "圆拱龛"
                OR b.id CONTAINS "华绳龛"
              )
            )
          )
        WITH collect(r) AS rels, count(r) AS deleted_count
        FOREACH (rel IN rels | DELETE rel)
        RETURN deleted_count
        """
    )
    deleted_count = int(rows[0].get("deleted_count", 0) if rows else 0)
    return {"deleted_north_wall_upper_central_niche_edges": deleted_count}


def _cleanup_relationship_types(graph) -> dict[str, Any]:
    allowed = set(allowed_relationship_types())
    rows = graph.query(
        """
        MATCH (:__Entity__)-[r]->(:__Entity__)
        RETURN type(r) AS relation_type, count(r) AS count
        """
    )

    converted: dict[str, dict[str, Any]] = {}
    deleted: dict[str, int] = {}
    kept: dict[str, int] = {}
    for row in rows:
        relation_type = row.get("relation_type", "")
        count = int(row.get("count", 0) or 0)
        if relation_type in allowed:
            kept[relation_type] = count
            continue

        canonical_type = normalize_relation_type(relation_type)
        if canonical_type in allowed:
            converted_count = _convert_relationship_type(graph, relation_type, canonical_type)
            converted[relation_type] = {"to": canonical_type, "count": converted_count}
        else:
            deleted[relation_type] = _delete_entity_relationship_type(graph, relation_type)

    return {
        "kept": kept,
        "converted": converted,
        "deleted": deleted,
    }


def _cleanup_node_labels(graph) -> dict[str, Any]:
    allowed = set(allowed_node_labels())
    rows = graph.query(
        """
        MATCH (n:__Entity__)
        RETURN elementId(n) AS element_id, n.id AS id, labels(n) AS labels
        """
    )

    touched_nodes = 0
    added_labels: dict[str, int] = {}
    removed_labels: dict[str, int] = {}
    for row in rows:
        labels = set(row.get("labels") or [])
        entity_id = str(row.get("id") or "")
        to_remove = sorted(label for label in labels if label not in allowed and label != BASE_ENTITY_LABEL)
        to_add = sorted(
            {
                normalize_node_type(label, entity_id)
                for label in to_remove
                if normalize_node_type(label, entity_id) in allowed
            }
            - labels
        )

        if not to_remove and not to_add:
            continue

        _update_node_labels(graph, row["element_id"], to_add, to_remove)
        touched_nodes += 1
        for label in to_add:
            added_labels[label] = added_labels.get(label, 0) + 1
        for label in to_remove:
            removed_labels[label] = removed_labels.get(label, 0) + 1

    return {
        "touched_nodes": touched_nodes,
        "added": added_labels,
        "removed": removed_labels,
    }


def _count_remaining_schema_drift(graph) -> dict[str, Any]:
    allowed_relations = list(allowed_relationship_types())
    allowed_labels = list(allowed_node_labels())
    relationship_rows = graph.query(
        """
        MATCH (:__Entity__)-[r]->(:__Entity__)
        WHERE NOT type(r) IN $allowed_relations
        RETURN type(r) AS relation_type, count(r) AS count
        ORDER BY count DESC, relation_type
        """,
        {"allowed_relations": allowed_relations},
    )
    label_rows = graph.query(
        """
        MATCH (n:__Entity__)
        UNWIND labels(n) AS label
        WITH label, count(*) AS count
        WHERE label <> "__Entity__" AND NOT label IN $allowed_labels
        RETURN label, count
        ORDER BY count DESC, label
        """,
        {"allowed_labels": allowed_labels},
    )
    return {
        "non_whitelist_entity_relationships": relationship_rows,
        "non_whitelist_entity_labels": label_rows,
    }


def _convert_relationship_type(graph, old_type: str, new_type: str) -> int:
    query = f"""
        MATCH (a:__Entity__)-[r:{_quote_relationship_type(old_type)}]->(b:__Entity__)
        WITH collect({{source: a, rel: r, target: b, props: properties(r)}}) AS rels, count(r) AS converted_count
        UNWIND rels AS item
        CALL apoc.merge.relationship(item.source, $new_type, {{}}, item.props, item.target, {{}}) YIELD rel
        DELETE item.rel
        RETURN converted_count
        """
    rows = graph.query(query, {"new_type": new_type})
    return int(rows[0].get("converted_count", 0) if rows else 0)


def _delete_entity_relationship_type(graph, relation_type: str) -> int:
    query = f"""
        MATCH (:__Entity__)-[r:{_quote_relationship_type(relation_type)}]->(:__Entity__)
        WITH collect(r) AS rels, count(r) AS deleted_count
        FOREACH (rel IN rels | DELETE rel)
        RETURN deleted_count
        """
    rows = graph.query(query)
    return int(rows[0].get("deleted_count", 0) if rows else 0)


def _update_node_labels(graph, element_id: str, labels_to_add: list[str], labels_to_remove: list[str]) -> None:
    graph.query(
        """
        MATCH (n:__Entity__)
        WHERE elementId(n) = $element_id
        CALL apoc.create.addLabels(n, $labels_to_add) YIELD node AS added_node
        CALL apoc.create.removeLabels(added_node, $labels_to_remove) YIELD node
        RETURN elementId(node) AS element_id
        """,
        {
            "element_id": element_id,
            "labels_to_add": labels_to_add,
            "labels_to_remove": labels_to_remove,
        },
    )


def _quote_relationship_type(relation_type: str) -> str:
    return "`" + relation_type.replace("`", "``") + "`"
