"""Normalize the checked-in board-game corpus in a repeatable, auditable way.

Run without --apply to preview. The script keeps excluded source files under
data/processed/quarantine and records their original manifest entries.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import re
import shutil
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import urlparse


REPAIRS = (
    ("\u00e2\u20ac\u00a6", "\u2026"),  # UTF-8 ellipsis decoded as Windows-1252
    ("fianc\u00c3\u00a9e", "fianc\u00e9e"),
    ("Faer\u00c3\u00bbn", "Faer\u00fbn"),
    ("na\u00c3\u00afvet\u00c3\u00a9", "na\u00efvet\u00e9"),
    ("\u00c3  la carte", "\u00e0 la carte"),
    ("Le\u00c3\u00b3n", "Le\u00f3n"),
    ("\u00c2\u00a3", "\u00a3"),
)

EXCLUDE = {
    "dominion__variants": (
        "Contains only a short list of links, not the variant rule text needed to ground an answer.",
    ),
    "catan__index": (
        "Contains 12 U+FFFD replacement characters in six titles; the source page is also corrupted, so the text cannot be restored without guessing.",
    ),
    "stone-age__index": (
        "Contains an unrecoverable mojibake sequence in an alternate game title; exclude the index rather than guess the original title.",
    ),
}


def read_jsonl(path: Path) -> list[dict]:
    records = []
    for line_number, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
        if not line.strip():
            continue
        try:
            value = json.loads(line)
        except json.JSONDecodeError as error:
            raise ValueError(f"{path}:{line_number}: {error}") from error
        if not isinstance(value, dict):
            raise ValueError(f"{path}:{line_number}: expected a JSON object")
        records.append(value)
    return records


def write_jsonl(path: Path, records: list[dict], apply: bool) -> None:
    payload = "".join(
        json.dumps(record, ensure_ascii=False, separators=(",", ":")) + "\n"
        for record in records
    )
    if apply:
        atomic_write(path, payload)


def atomic_write(path: Path, payload: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_name(path.name + ".tmp")
    temporary.write_text(payload, encoding="utf-8", newline="\n")
    temporary.replace(path)


def body_text(markdown: str, path: Path) -> str:
    if not markdown.startswith("---\n") and not markdown.startswith("---\r\n"):
        raise ValueError(f"Missing YAML front matter: {path}")
    parts = markdown.split("---", 2)
    if len(parts) != 3:
        raise ValueError(f"Malformed YAML front matter: {path}")
    return parts[2].strip()


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--apply", action="store_true", help="write normalized data")
    args = parser.parse_args()

    repo_root = Path(__file__).resolve().parents[1]
    data_root = repo_root / "data"
    processed = data_root / "processed"
    manifest_path = processed / "manifest.jsonl"
    games_path = processed / "games_metadata.jsonl"
    excluded_path = processed / "excluded_docs.jsonl"

    report = json.loads((processed / "crawl_report.json").read_text(encoding="utf-8"))
    output_dir = (repo_root / report["output_dir"]).resolve()
    if output_dir != data_root.resolve():
        raise ValueError(f"Unexpected crawl output_dir: {report['output_dir']!r}")

    manifest = read_jsonl(manifest_path)
    games = read_jsonl(games_path)
    excluded = read_jsonl(excluded_path) if excluded_path.exists() else []
    seen_excluded_ids = {record.get("doc_id") for record in excluded}
    for record in excluded:
        if not record.get("quarantine_file_path") and record.get("original_file_path"):
            original_path = Path(record["original_file_path"])
            quarantine_relative = Path("processed/quarantine/docs") / original_path.parts[-2] / original_path.name
            if (data_root / quarantine_relative).is_file():
                record["quarantine_file_path"] = quarantine_relative.as_posix()

    doc_ids = [record.get("doc_id") for record in manifest]
    if len(doc_ids) != len(set(doc_ids)):
        raise ValueError("Duplicate doc_id in manifest")
    game_ids = {record.get("game_id") for record in games}
    if len(game_ids) != len(games):
        raise ValueError("Duplicate game_id in games metadata")

    active_records = []
    excluded_count = 0
    repaired_total = 0
    missing_count = 0
    today = datetime.now(timezone.utc).date().isoformat()

    for original in manifest:
        record = dict(original)
        doc_id = record["doc_id"]
        relative_path = Path(record["file_path"])
        source_path = (output_dir / relative_path).resolve()
        if output_dir not in source_path.parents:
            raise ValueError(f"Document path escapes data root: {record['file_path']}")

        reason = EXCLUDE.get(doc_id, (None,))[0]
        if not source_path.is_file():
            reason = "Manifest record points to a missing document file."
            missing_count += 1

        if reason:
            quarantine_relative = Path("processed/quarantine/docs") / relative_path.parts[-2] / relative_path.name
            quarantine_path = data_root / quarantine_relative
            source_exists = source_path.is_file()
            if args.apply and source_exists:
                quarantine_path.parent.mkdir(parents=True, exist_ok=True)
                if quarantine_path.exists():
                    raise FileExistsError(f"Refusing to overwrite {quarantine_path}")
                shutil.move(str(source_path), str(quarantine_path))
            if doc_id not in seen_excluded_ids:
                excluded.append(
                    {
                        "schema_version": 1,
                        "doc_id": doc_id,
                        "game_id": record.get("game_id"),
                        "title": record.get("title"),
                        "source_url": record.get("source_url"),
                        "excluded_at": today,
                        "exclusion_reason": reason,
                        "original_file_path": relative_path.as_posix(),
                        "quarantine_file_path": quarantine_relative.as_posix() if source_exists else None,
                        "original_record": original,
                    }
                )
            seen_excluded_ids.add(doc_id)
            excluded_count += 1
            continue

        if record.get("game_id") not in game_ids:
            raise ValueError(f"No game metadata for {doc_id}")

        raw = source_path.read_text(encoding="utf-8")
        markdown = raw.replace("\r\n", "\n").replace("\r", "\n")
        for before, after in REPAIRS:
            count = markdown.count(before)
            if count:
                markdown = markdown.replace(before, after)
                repaired_total += count
        if "\ufffd" in markdown:
            raise ValueError(f"Unclassified replacement character in {doc_id}")
        if not markdown.endswith("\n"):
            markdown += "\n"
        body = body_text(markdown, source_path)
        if args.apply:
            atomic_write(source_path, markdown)

        record["schema_version"] = 1
        record["file_path"] = relative_path.as_posix()
        record["source_name"] = urlparse(record["source_url"]).hostname or "unknown"
        record["source_tier"] = "secondary_reference"
        record["rights_status"] = record.get("rights_status", "pending_review")
        for field in ("edition", "expansion_id", "published_at", "retrieved_at", "section", "page"):
            record.setdefault(field, None)
        record["content_hash"] = hashlib.sha256(markdown.encode("utf-8")).hexdigest()
        record["char_count"] = len(body)
        record["word_count"] = len(body.split())
        record["heading_count"] = sum(bool(re.match(r"^#{1,6}\s+", line)) for line in body.splitlines())
        active_records.append(record)

    normalized_games = []
    for original in games:
        record = dict(original)
        aliases = record.get("alternate_names")
        if isinstance(aliases, str):
            record["alternate_names"] = [name.strip() for name in aliases.split(",") if name.strip()]
        elif aliases is None:
            record["alternate_names"] = []
        record["official_site"] = record.get("official_site") or None
        year = record.get("year")
        if isinstance(year, str) and year.isdigit():
            record["year"] = int(year)
        record["schema_version"] = 1
        normalized_games.append(record)

    if args.apply:
        write_jsonl(manifest_path, active_records, True)
        write_jsonl(games_path, normalized_games, True)
        write_jsonl(excluded_path, excluded, True)

    print(
        f"mode={'apply' if args.apply else 'preview'}; "
        f"active_docs={len(active_records)}; newly_excluded={excluded_count}; "
        f"missing_files={missing_count}; text_repairs={repaired_total}; "
        f"games={len(normalized_games)}; excluded_registry={len(excluded)}"
    )
    if not args.apply:
        print("No files changed. Re-run with --apply to write the normalization.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
