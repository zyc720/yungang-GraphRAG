"""Reusable extraction presets for the Yungang prototype."""

from __future__ import annotations

from dataclasses import dataclass

from .prompts import YUNGANG_EXTRACTION_INSTRUCTIONS
from .schema import (
    EVALUATION_KEYWORDS,
    NORMALIZATION_RULES,
    SEED_ENTITIES,
    allowed_node_labels,
    allowed_relationship_types,
    node_type_descriptions,
    relationship_type_descriptions,
)


@dataclass(frozen=True)
class ExtractionPreset:
    name: str
    allowed_nodes: tuple[str, ...]
    allowed_relationships: tuple[str, ...]
    node_type_descriptions: str
    relationship_type_descriptions: str
    normalization_rules: tuple[str, ...]
    seed_entities: tuple[dict[str, str], ...]
    extraction_prompt: str
    evaluation_keywords: tuple[str, ...]


DEFAULT_PRESET = ExtractionPreset(
    name="default",
    allowed_nodes=(),
    allowed_relationships=(),
    node_type_descriptions="",
    relationship_type_descriptions="",
    normalization_rules=(),
    seed_entities=(),
    extraction_prompt="",
    evaluation_keywords=(),
)


YUNGANG38_PRESET = ExtractionPreset(
    name="yungang38",
    allowed_nodes=allowed_node_labels(),
    allowed_relationships=allowed_relationship_types(),
    node_type_descriptions=node_type_descriptions(),
    relationship_type_descriptions=relationship_type_descriptions(),
    normalization_rules=NORMALIZATION_RULES,
    seed_entities=SEED_ENTITIES,
    extraction_prompt=YUNGANG_EXTRACTION_INSTRUCTIONS,
    evaluation_keywords=EVALUATION_KEYWORDS,
)


PRESETS: dict[str, ExtractionPreset] = {
    DEFAULT_PRESET.name: DEFAULT_PRESET,
    YUNGANG38_PRESET.name: YUNGANG38_PRESET,
}


def get_extraction_preset(name: str | None) -> ExtractionPreset:
    preset_name = (name or "default").strip().lower()
    return PRESETS.get(preset_name, DEFAULT_PRESET)


def get_yungang_cave38_preset() -> ExtractionPreset:
    return YUNGANG38_PRESET
