"""Data contracts for extracted rule sections."""

from typing import TypedDict


class StructureSection(TypedDict, total=False):
    schema_version: int
    section_id: str
    doc_id: str
    game_id: str
    heading: str | None
    heading_path: list[str]
    section_type: str
    content_line_start: int
    content_line_end: int
    markdown_content: str
    heuristic_rule_markers: list[dict]


class StructureExtractionConfig(TypedDict):
    input_manifest: str
    output_sections: str
    output_report: str
