"""Create structure-aware retrieval chunks from structured section records.

The token count is a conservative character-based estimate until a target
embedding model and tokenizer are selected. This script is intentionally not
run as part of repository setup; choose parameters and run it explicitly.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import math
import re
import uuid
from collections import Counter
from dataclasses import dataclass
from datetime import datetime, timezone
from functools import lru_cache
from pathlib import Path
from typing import Any

from ..config import (
    CHUNK_CHARS_PER_TOKEN,
    CHUNK_MAX_TOKENS,
    CHUNK_MIN_TOKENS,
    CHUNKS_PATH,
    CHUNK_REPORT_PATH,
    MANIFEST_PATH,
    PROCESSED_DATA_DIR,
    STRUCTURED_SECTIONS_PATH,
    EMBEDDING_MODEL_NAME,
)
from .models import ChunkingConfig


LIST_ITEM = re.compile(r"^(\s*)(?:[-+*]|\d+[.)])\s+")
FENCE = re.compile(r"^\s*(```+|~~~+)")
TABLE_SEPARATOR = re.compile(r"^\s*\|?\s*:?-{3,}:?\s*(?:\|\s*:?-{3,}:?\s*)+\|?\s*$")
SENTENCE_BOUNDARY = re.compile(r"(?<=[.!?])\s+(?=[A-Z0-9\"'“(])")
_TOKENIZER: Any = None
_TOKENIZER_DESCRIPTION = "ceil(character count/4) approximation"


@dataclass(frozen=True)
class Atom:
    text: str
    kind: str
    line_start: int
    line_end: int
    oversize_reason: str | None = None


def read_jsonl(path: Path) -> list[dict]:
    records = []
    for line_number, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
        if not line.strip():
            continue
        try:
            record = json.loads(line)
        except json.JSONDecodeError as error:
            raise ValueError(f"{path}:{line_number}: {error}") from error
        if not isinstance(record, dict):
            raise ValueError(f"{path}:{line_number}: expected JSON object")
        records.append(record)
    return records


def atomic_write(path: Path, content: bytes) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_name(path.name + f".{uuid.uuid4().hex}.tmp")
    temporary.write_bytes(content)
    temporary.replace(path)


@lru_cache(maxsize=16384)
def estimate_tokens(text: str) -> int:
    """Count target-model tokens when configured; otherwise use a rough fallback."""
    if _TOKENIZER is not None:
        return len(_TOKENIZER(text, add_special_tokens=True, truncation=False)["input_ids"])
    return math.ceil(len(text) / CHUNK_CHARS_PER_TOKEN) if text else 0


def is_table_row(line: str) -> bool:
    return line.count("|") >= 2


def is_list_item(line: str) -> bool:
    return LIST_ITEM.match(line) is not None


def is_block_start(lines: list[str], index: int) -> str | None:
    line = lines[index]
    if FENCE.match(line):
        return "code"
    if is_table_row(line):
        return "table"
    if is_list_item(line):
        return "list"
    if line.lstrip().startswith(">"): 
        return "blockquote"
    return None


def collect_code(lines: list[str], start: int) -> tuple[list[str], int]:
    fence_match = FENCE.match(lines[start])
    fence_char = fence_match.group(1)[0]
    out = [lines[start]]
    index = start + 1
    while index < len(lines):
        out.append(lines[index])
        match = FENCE.match(lines[index])
        index += 1
        if match and match.group(1)[0] == fence_char:
            break
    return out, index


def collect_table(lines: list[str], start: int) -> tuple[list[str], int]:
    out = []
    index = start
    while index < len(lines) and lines[index].strip() and is_table_row(lines[index]):
        out.append(lines[index])
        index += 1
    return out, index


def collect_list(lines: list[str], start: int) -> tuple[list[str], int]:
    out = []
    index = start
    saw_item = False
    while index < len(lines):
        line = lines[index]
        if not line.strip():
            # Keep a blank line only when the next line continues a nested/list item.
            if index + 1 < len(lines) and (is_list_item(lines[index + 1]) or lines[index + 1].startswith((" ", "\t"))):
                out.append(line)
                index += 1
                continue
            break
        if is_list_item(line) or line.startswith((" ", "\t")):
            out.append(line)
            saw_item = saw_item or is_list_item(line)
            index += 1
            continue
        if not saw_item and index == start:
            out.append(line)
            index += 1
            continue
        break
    return out, max(index, start + 1)


def collect_blockquote(lines: list[str], start: int) -> tuple[list[str], int]:
    out = []
    index = start
    while index < len(lines) and lines[index].lstrip().startswith(">"):
        out.append(lines[index])
        index += 1
    return out, index


def parse_blocks(text: str, source_line_start: int) -> list[Atom]:
    lines = text.splitlines()
    atoms = []
    index = 0
    while index < len(lines):
        if not lines[index].strip():
            index += 1
            continue
        kind = is_block_start(lines, index)
        start = index
        if kind == "code":
            block_lines, index = collect_code(lines, index)
        elif kind == "table":
            block_lines, index = collect_table(lines, index)
        elif kind == "list":
            block_lines, index = collect_list(lines, index)
        elif kind == "blockquote":
            block_lines, index = collect_blockquote(lines, index)
        else:
            kind = "paragraph"
            block_lines = []
            while index < len(lines) and lines[index].strip() and is_block_start(lines, index) is None:
                block_lines.append(lines[index])
                index += 1
        block_text = "\n".join(block_lines).strip("\n")
        if block_text:
            atoms.append(
                Atom(
                    text=block_text,
                    kind=kind or "paragraph",
                    line_start=source_line_start + start,
                    line_end=source_line_start + start + len(block_lines) - 1,
                )
            )
    return atoms


def atom_cost(atom: Atom, prefix: str) -> int:
    return estimate_tokens(prefix + "\n\n" + atom.text)


def split_paragraph(atom: Atom, prefix: str, maximum: int) -> list[Atom]:
    sentences = [part.strip() for part in SENTENCE_BOUNDARY.split(atom.text) if part.strip()]
    if len(sentences) <= 1:
        return [Atom(atom.text, atom.kind, atom.line_start, atom.line_end, "long_paragraph")]
    result = []
    current = []
    for sentence in sentences:
        candidate = " ".join(current + [sentence])
        if current and estimate_tokens(prefix + "\n\n" + candidate) > maximum:
            result.append(Atom(" ".join(current), atom.kind, atom.line_start, atom.line_end))
            current = [sentence]
        else:
            current.append(sentence)
    if current:
        result.append(Atom(" ".join(current), atom.kind, atom.line_start, atom.line_end))
    if any(atom_cost(part, prefix) > maximum for part in result):
        return [Atom(atom.text, atom.kind, atom.line_start, atom.line_end, "long_sentence")]
    return result


def split_list(atom: Atom, prefix: str, maximum: int) -> list[Atom]:
    lines = atom.text.splitlines()
    starts = []
    indents = []
    for index, line in enumerate(lines):
        match = LIST_ITEM.match(line)
        if match:
            starts.append(index)
            indents.append(len(match.group(1).expandtabs(4)))
    if not starts:
        return [Atom(atom.text, atom.kind, atom.line_start, atom.line_end, "long_list")]
    base_indent = min(indents)
    top_level = [i for i in starts if len(LIST_ITEM.match(lines[i]).group(1).expandtabs(4)) == base_indent]
    result = []
    for item_index, line_start in enumerate(top_level):
        line_end = top_level[item_index + 1] if item_index + 1 < len(top_level) else len(lines)
        item_text = "\n".join(lines[line_start:line_end]).strip("\n")
        item = Atom(item_text, "list_item", atom.line_start + line_start, atom.line_start + line_end - 1)
        if atom_cost(item, prefix) > maximum:
            item = Atom(item.text, item.kind, item.line_start, item.line_end, "long_list_item")
        result.append(item)
    return result or [Atom(atom.text, atom.kind, atom.line_start, atom.line_end, "long_list")]


def split_table(atom: Atom, prefix: str, maximum: int) -> list[Atom]:
    lines = atom.text.splitlines()
    if len(lines) < 3:
        return [Atom(atom.text, atom.kind, atom.line_start, atom.line_end, "short_or_irregular_table")]
    header = lines[:2] if TABLE_SEPARATOR.match(lines[1]) else lines[:1]
    rows = lines[len(header):]
    result = []
    current = []
    for row_index, row in enumerate(rows):
        candidate_rows = current + [row]
        candidate = "\n".join(header + candidate_rows)
        if current and estimate_tokens(prefix + "\n\n" + candidate) > maximum:
            result.append(Atom("\n".join(header + current), "table", atom.line_start, atom.line_end))
            current = [row]
        else:
            current.append(row)
    if current:
        result.append(Atom("\n".join(header + current), "table", atom.line_start, atom.line_end))
    result = [
        Atom(part.text, part.kind, part.line_start, part.line_end, "wide_table_row")
        if atom_cost(part, prefix) > maximum
        else part
        for part in result
    ]
    return result


def split_oversize_atom(atom: Atom, prefix: str, maximum: int) -> list[Atom]:
    """Split any remaining indivisible block at whitespace/token-safe boundaries."""
    fragments: list[str] = []
    current_lines: list[str] = []

    def fits(text: str) -> bool:
        return estimate_tokens(prefix + "\n\n" + text) <= maximum

    def flush_lines() -> None:
        nonlocal current_lines
        if current_lines:
            fragments.append("\n".join(current_lines))
            current_lines = []

    for line in atom.text.splitlines() or [atom.text]:
        candidate = "\n".join(current_lines + [line])
        if fits(candidate):
            current_lines.append(line)
            continue
        flush_lines()
        if fits(line):
            current_lines = [line]
            continue

        words = line.split()
        word_group: list[str] = []
        for word in words:
            candidate = " ".join(word_group + [word])
            if fits(candidate):
                word_group.append(word)
                continue
            if word_group:
                fragments.append(" ".join(word_group))
                word_group = []
            if fits(word):
                word_group = [word]
                continue

            # Handle a pathological URL/token with no whitespace by cutting it
            # into the largest character slices that still fit the model limit.
            remaining = word
            while remaining:
                low, high, best = 1, len(remaining), 0
                while low <= high:
                    middle = (low + high) // 2
                    if fits(remaining[:middle]):
                        best = middle
                        low = middle + 1
                    else:
                        high = middle - 1
                if not best:
                    raise ValueError("Chunk context prefix alone exceeds the tokenizer limit")
                fragments.append(remaining[:best])
                remaining = remaining[best:]
        if word_group:
            fragments.append(" ".join(word_group))

    flush_lines()
    return [
        Atom(fragment, atom.kind, atom.line_start, atom.line_end)
        for fragment in fragments
        if fragment
    ]


def make_atoms(section: dict, prefix: str, maximum: int) -> list[Atom]:
    source_line_start = section.get("content_line_start")
    if source_line_start is None:
        source_line_start = section["line_start"] + (1 if section.get("heading") else 0)
    atoms = parse_blocks(section.get("markdown_content", ""), source_line_start)
    result = []
    for atom in atoms:
        if atom_cost(atom, prefix) <= maximum:
            result.append(atom)
        elif atom.kind == "table":
            result.extend(split_table(atom, prefix, maximum))
        elif atom.kind in {"list", "list_item"}:
            result.extend(split_list(atom, prefix, maximum))
        elif atom.kind == "paragraph":
            result.extend(split_paragraph(atom, prefix, maximum))
        else:
            # Keep code and quoted rule blocks intact when possible; mark an indivisible oversize block.
            result.append(Atom(atom.text, atom.kind, atom.line_start, atom.line_end, f"indivisible_{atom.kind}"))
    bounded: list[Atom] = []
    for atom in result:
        if atom_cost(atom, prefix) <= maximum:
            bounded.append(atom)
        else:
            bounded.extend(split_oversize_atom(atom, prefix, maximum))
    return bounded


def section_prefix(section: dict) -> str:
    path = section.get("heading_path") or []
    lines = [f"Game: {section.get('game_name', section['game_id'])}", f"Document: {section.get('title', section['doc_id'])}"]
    if path:
        lines.append("Section: " + " > ".join(path))
    return "\n".join(lines)


def join_atoms(atoms: list[Atom]) -> str:
    return "\n\n".join(atom.text for atom in atoms)


def pack_section(section: dict, source_file_path: str | None, doc_hash: str | None, maximum: int, overlap: int) -> list[dict]:
    prefix = section_prefix(section)
    atoms = make_atoms(section, prefix, maximum)
    chunks = []
    current: list[Atom] = []
    current_is_overlap = False
    current_overlap_lines: list[list[int]] = []

    def emit(items: list[Atom], has_overlap: bool = False, overlap_lines: list[list[int]] | None = None) -> dict:
        index = len(chunks) + 1
        markdown = join_atoms(items)
        full_text = prefix + "\n\n" + markdown if markdown else prefix
        markers = [
            marker
            for marker in section.get("heuristic_rule_markers", [])
            if min(atom.line_start for atom in items) <= marker.get("line", -1) <= max(atom.line_end for atom in items)
        ] if items else []
        features = sorted({item.kind for item in items if item.kind in {"list", "list_item", "table", "blockquote", "code"}})
        start_line = min((item.line_start for item in items), default=section.get("content_line_start"))
        end_line = max((item.line_end for item in items), default=section.get("content_line_end"))
        record = {
            "schema_version": 1,
            "chunk_id": f"{section['section_id']}::chunk{index:03d}",
            "section_id": section["section_id"],
            "doc_id": section["doc_id"],
            "game_id": section["game_id"],
            "game_name": section["game_name"],
            "title": section["title"],
            "doc_type": section["doc_type"],
            "section_type": section["section_type"],
            "heading": section.get("heading"),
            "heading_path": section.get("heading_path", []),
            "source_url": section["source_url"],
            "source_name": section["source_name"],
            "source_tier": section["source_tier"],
            "rights_status": section["rights_status"],
            "language": section["language"],
            "edition": section.get("edition"),
            "edition_id": section.get("edition_id", section.get("edition")),
            "expansion_id": section.get("expansion_id"),
            "expansion_ids": section.get("expansion_ids", [section["expansion_id"]] if section.get("expansion_id") else None),
            "source_file_path": source_file_path,
            "section_index": section["section_index"],
            "section_line_start": section["line_start"],
            "source_line_start": start_line,
            "source_line_end": end_line,
            "block_types": features,
            "heuristic_rule_markers": markers,
            "overlap_from_previous": has_overlap,
            "overlap_source_lines": overlap_lines or [],
            "token_estimate": estimate_tokens(full_text),
            "token_estimator": _TOKENIZER_DESCRIPTION,
            "max_tokens": maximum,
            "oversize": estimate_tokens(full_text) > maximum,
            "oversize_reasons": sorted({item.oversize_reason for item in items if item.oversize_reason}),
            "document_content_hash": doc_hash,
            "content_hash": hashlib.sha256(full_text.encode("utf-8")).hexdigest(),
            "text": full_text,
            "markdown_content": markdown,
        }
        chunks.append(record)
        return record

    def tail_overlap(previous: list[Atom], next_atom: Atom) -> list[Atom]:
        if overlap <= 0:
            return []
        selected: list[Atom] = []
        for atom in reversed(previous):
            candidate = [atom] + selected
            if estimate_tokens(prefix + "\n\n" + join_atoms(candidate)) > overlap:
                break
            selected = candidate
        while selected and estimate_tokens(prefix + "\n\n" + join_atoms(selected + [next_atom])) > maximum:
            selected.pop(0)
        return selected

    for atom in atoms:
        atom_alone_cost = atom_cost(atom, prefix)
        if atom_alone_cost > maximum:
            if current:
                emit(current, current_is_overlap, current_overlap_lines)
                previous = current
                current = []
                current_is_overlap = False
                current_overlap_lines = []
            emit([atom])
            continue
        if not current:
            current = [atom]
            continue
        candidate = current + [atom]
        if estimate_tokens(prefix + "\n\n" + join_atoms(candidate)) <= maximum:
            current.append(atom)
            continue
        previous = current
        emit(previous, current_is_overlap, current_overlap_lines)
        overlap_atoms = tail_overlap(previous, atom)
        current = overlap_atoms + [atom]
        current_is_overlap = bool(overlap_atoms)
        current_overlap_lines = [[item.line_start, item.line_end] for item in overlap_atoms]

    if current:
        emit(current, current_is_overlap, current_overlap_lines)
    return chunks


def main() -> int:
    global _TOKENIZER, _TOKENIZER_DESCRIPTION
    parser = argparse.ArgumentParser(description=__doc__)
    defaults = ChunkingConfig()
    parser.add_argument("--input", type=Path, default=STRUCTURED_SECTIONS_PATH)
    parser.add_argument("--manifest", type=Path, default=MANIFEST_PATH)
    parser.add_argument("--output", type=Path, default=CHUNKS_PATH)
    parser.add_argument("--report", type=Path, default=CHUNK_REPORT_PATH)
    parser.add_argument("--max-tokens", type=int, default=defaults.max_tokens)
    parser.add_argument("--overlap-tokens", type=int, default=defaults.overlap_tokens)
    args = parser.parse_args()
    if args.max_tokens < CHUNK_MIN_TOKENS or args.overlap_tokens < 0 or args.overlap_tokens >= args.max_tokens:
        raise SystemExit(f"Use --max-tokens >= {CHUNK_MIN_TOKENS} and 0 <= --overlap-tokens < --max-tokens")

    repo_root = Path(__file__).resolve().parents[3]
    sections_path = args.input.resolve()
    manifest_path = args.manifest.resolve()
    output_path = args.output.resolve()
    report_path = args.report.resolve()
    processed_root = PROCESSED_DATA_DIR.resolve()
    if not sections_path.is_file() or not manifest_path.is_file():
        raise FileNotFoundError("Run structure extraction first and ensure the active manifest exists.")
    if not output_path.is_relative_to(processed_root) or not report_path.is_relative_to(processed_root):
        raise ValueError("Chunk output and report must stay under data/processed")

    try:
        from transformers import AutoTokenizer
    except ImportError as exc:
        raise RuntimeError(
            "Install requirements.txt to chunk against the embedding model tokenizer."
        ) from exc
    _TOKENIZER = AutoTokenizer.from_pretrained(EMBEDDING_MODEL_NAME)
    # Keep validation untruncated and silence HF's warning for intentional
    # preflight checks; the model limit is enforced by our chunker below.
    _TOKENIZER.model_max_length = max(1_000_000, CHUNK_MAX_TOKENS)
    _TOKENIZER_DESCRIPTION = f"{EMBEDDING_MODEL_NAME} tokenizer"
    estimate_tokens.cache_clear()

    sections = read_jsonl(sections_path)
    manifest = read_jsonl(manifest_path)
    documents = {record["doc_id"]: record for record in manifest}
    chunks = []
    for section in sections:
        document = documents.get(section["doc_id"])
        if document is None:
            raise ValueError(f"Section references a document absent from manifest: {section['doc_id']}")
        chunks.extend(
            pack_section(
                section,
                document["file_path"],
                document["content_hash"],
                args.max_tokens,
                args.overlap_tokens,
            )
        )

    payload = "".join(json.dumps(chunk, ensure_ascii=False, separators=(",", ":")) + "\n" for chunk in chunks)
    atomic_write(output_path, payload.encode("utf-8"))
    report = {
        "schema_version": 1,
        "generated_at_utc": datetime.now(timezone.utc).isoformat(),
        "documents_in_manifest": len(manifest),
        "sections_read": len(sections),
        "chunks_written": len(chunks),
        "max_tokens": args.max_tokens,
        "overlap_tokens": args.overlap_tokens,
        "token_estimator": _TOKENIZER_DESCRIPTION,
        "chunks_over_limit": sum(chunk["oversize"] for chunk in chunks),
        "oversize_reasons": dict(Counter(reason for chunk in chunks for reason in chunk["oversize_reasons"])),
        "chunk_types": dict(Counter(chunk_type for chunk in chunks for chunk_type in chunk["block_types"])),
        "output_file": output_path.relative_to(repo_root).as_posix(),
        "notes": [
            "Chunks never cross source documents or extracted sections.",
            "Lists remain item-aligned where possible; tables repeat headers when split by rows.",
            "Any remaining long block is split to fit the model tokenizer; no chunk is intentionally truncated.",
        ],
    }
    atomic_write(report_path, (json.dumps(report, ensure_ascii=False, indent=2) + "\n").encode("utf-8"))
    print(f"sections={len(sections)} chunks={len(chunks)} output={output_path.relative_to(repo_root)}")
    print(f"oversize={report['chunks_over_limit']} report={report_path.relative_to(repo_root)}")
    return 0


if __name__ == "__main__":
    main()
