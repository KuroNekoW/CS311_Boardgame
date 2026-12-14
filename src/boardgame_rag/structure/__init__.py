"""Public API and data contracts for rule structure extraction."""

from .extractor import extract_document, main
from .models import StructureExtractionConfig, StructureSection

__all__ = ["StructureExtractionConfig", "StructureSection", "extract_document", "main"]
