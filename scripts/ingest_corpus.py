"""Import a local, schema-v1 document bundle into the active corpus.

The command is preview-only unless --apply is supplied. Changed documents
require --replace-changed, and previous versions are archived before updates.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import re
import shutil
import sys
import uuid
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import urlparse

from normalize_corpus import REPAIRS


DOC_TYPES = {
    "base_rules", "overview", "expansion", "variant_mode",
    "tips_strategy", "expansion_index", "faq_errata",
}
SOURCE_TIERS = {
    "publisher_official", "official_organized_play",
    "secondary_reference", "community", "unknown",
}
RIGHTS_STATUSES = {"approved", "pending_review", "restricted", "unknown"}
GAME_SLUG = re.compile(r"^[a-z0-9]+(?:-[a-z0-9]+)*$")
DOC_SLUG = re.compile(r"^[a-z0-9]+(?:-[a-z0-9]+)*(?:__[a-z0-9]+(?:-[a-z0-9]+)*)+$")


class IngestError(Exception):
    pass


def read_json(path: Path) -> dict:
    try:
        value = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as error:
        raise IngestError(f"Cannot read {path}: {error}") from error
    if not isinstance(value, dict):
        raise IngestError(f"Expected a JSON object in {path}")
    return value


def read_jsonl(path: Path, required: bool = True) -> list[dict]:
    if not path.exists() and not required:
        return []
    records = []
    try:
        lines = path.read_text(encoding="utf-8").splitlines()
    except OSError as error:
        raise IngestError(f"Cannot read {path}: {error}") from error
    for line_number, line in enumerate(lines, 1):
        if not line.strip():
            continue
        try:
            value = json.loads(line)
        except json.JSONDecodeError as error:
            raise IngestError(f"{path}:{line_number}: invalid JSON: {error}") from error
        if not isinstance(value, dict):
            raise IngestError(f"{path}:{line_number}: expected a JSON object")
        records.append(value)
    return records


def jsonl_text(records: list[dict]) -> str:
    return "".join(json.dumps(item, ensure_ascii=False, separators=(",", ":")) + "\n" for item in records)


def atomic_write(path: Path, content: bytes) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_name(path.name + f".{uuid.uuid4().hex}.tmp")
    temporary.write_bytes(content)
    temporary.replace(path)


def write_jsonl(path: Path, records: list[dict]) -> None:
    atomic_write(path, jsonl_text(records).encode("utf-8"))


def resolve_inside(root: Path, relative: str, label: str) -> Path:
    candidate = Path(relative)
    if candidate.is_absolute():
        raise IngestError(f"{label} must be a relative path: {relative}")
    resolved = (root / candidate).resolve()
    if not resolved.is_relative_to(root.resolve()):
        raise IngestError(f"{label} escapes its root: {relative}")
    return resolved


def parse_frontmatter(markdown: str, path: Path) -> dict[str, str]:
    if not markdown.startswith("---\n"):
        raise IngestError(f"{path}: Markdown must start with YAML front matter")
    pieces = markdown.split("---", 2)
    if len(pieces) != 3:
        raise IngestError(f"{path}: malformed YAML front matter")
    values = {}
    for line in pieces[1].strip().splitlines():
        if ": " not in line:
            continue
        key, value = line.split(": ", 1)
        value = value.strip()
        if value.startswith('"') and value.endswith('"'):
            try:
                value = json.loads(value)
            except json.JSONDecodeError:
                value = value[1:-1]
        values[key] = value
    return values


def normalize_markdown(source: Path, record: dict) -> tuple[bytes, dict]:
    try:
        markdown = source.read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError) as error:
        raise IngestError(f"Cannot read UTF-8 Markdown {source}: {error}") from error
    markdown = markdown.replace("\r\n", "\n").replace("\r", "\n")
    for before, after in REPAIRS:
        markdown = markdown.replace(before, after)
    if "\ufffd" in markdown:
        raise IngestError(f"{record['doc_id']}: replacement character found; repair or quarantine the document first")
    if not markdown.endswith("\n"):
        markdown += "\n"
    frontmatter = parse_frontmatter(markdown, source)
    for field in ("doc_id", "game_id", "game_name", "doc_type", "title", "source_url"):
        if str(frontmatter.get(field, "")) != str(record.get(field, "")):
            raise IngestError(f"{record['doc_id']}: front matter {field!r} does not match manifest")
    body = markdown.split("---", 2)[2].strip()
    if not body:
        raise IngestError(f"{record['doc_id']}: document body is empty")
    return markdown.encode("utf-8"), {
        "content_hash": hashlib.sha256(markdown.encode("utf-8")).hexdigest(),
        "char_count": len(body),
        "word_count": len(body.split()),
        "heading_count": sum(bool(re.match(r"^#{1,6}\s+", line)) for line in body.splitlines()),
    }


def validate_game(record: dict, path: Path) -> None:
    required = {"schema_version", "game_id", "game_name", "alternate_names", "official_site", "published_by", "year"}
    missing = required - record.keys()
    if missing:
        raise IngestError(f"{path}: missing game fields {sorted(missing)}")
    if record["schema_version"] != 1 or not GAME_SLUG.fullmatch(str(record["game_id"])):
        raise IngestError(f"{path}: invalid schema_version or game_id")
    if not str(record["game_name"]).strip():
        raise IngestError(f"{path}: game_name cannot be empty")
    if not isinstance(record["alternate_names"], list) or not all(isinstance(x, str) for x in record["alternate_names"]):
        raise IngestError(f"{path}: alternate_names must be an array of strings")
    if record["year"] is not None and (not isinstance(record["year"], int) or isinstance(record["year"], bool)):
        raise IngestError(f"{path}: year must be an integer or null")
    if record["official_site"] is not None:
        parsed = urlparse(str(record["official_site"]))
        if parsed.scheme not in {"http", "https"} or not parsed.netloc:
            raise IngestError(f"{path}: official_site must be an HTTP(S) URL or null")


def validate_document(record: dict, bundle: Path, games: dict[str, dict]) -> tuple[dict, bytes]:
    required = {
        "schema_version", "doc_id", "game_id", "game_name", "doc_type", "title",
        "language", "source_url", "source_name", "source_tier", "rights_status",
        "file_path", "discovered_via", "edition", "expansion_id", "published_at",
        "retrieved_at", "section", "page",
    }
    missing = required - record.keys()
    if missing:
        raise IngestError(f"{record.get('doc_id', '<unknown>')}: missing fields {sorted(missing)}")
    doc_id, game_id = str(record["doc_id"]), str(record["game_id"])
    if record["schema_version"] != 1 or not DOC_SLUG.fullmatch(doc_id) or not GAME_SLUG.fullmatch(game_id):
        raise IngestError(f"{doc_id}: invalid schema_version, doc_id, or game_id")
    for field in ("game_name", "title", "language", "source_name", "discovered_via"):
        if not str(record.get(field, "")).strip():
            raise IngestError(f"{doc_id}: {field} cannot be empty")
    if not doc_id.startswith(game_id + "__"):
        raise IngestError(f"{doc_id}: doc_id must begin with its game_id and '__'")
    if record["doc_type"] not in DOC_TYPES:
        raise IngestError(f"{doc_id}: unsupported doc_type {record['doc_type']!r}")
    if record["source_tier"] not in SOURCE_TIERS or record["rights_status"] not in RIGHTS_STATUSES:
        raise IngestError(f"{doc_id}: invalid source_tier or rights_status")
    if game_id not in games:
        raise IngestError(f"{doc_id}: provide metadata for game_id {game_id!r} in games_metadata.jsonl")
    if str(record["game_name"]) != str(games[game_id]["game_name"]):
        raise IngestError(f"{doc_id}: game_name does not match the game metadata")
    source_url = urlparse(str(record["source_url"]))
    if source_url.scheme not in {"http", "https"} or not source_url.netloc:
        raise IngestError(f"{doc_id}: source_url must be HTTP(S)")
    source_file = resolve_inside(bundle, str(record["file_path"]), f"{doc_id} file_path")
    if not source_file.is_file():
        raise IngestError(f"{doc_id}: source document does not exist: {source_file}")
    content, metrics = normalize_markdown(source_file, record)
    normalized = dict(record)
    normalized["file_path"] = f"processed/docs/{game_id}/{doc_id}.md"
    normalized["source_name"] = str(record["source_name"]).strip()
    normalized.update(metrics)
    for field in ("edition", "expansion_id", "published_at", "retrieved_at", "section", "page"):
        normalized.setdefault(field, None)
    if not normalized["source_name"]:
        raise IngestError(f"{doc_id}: source_name is required")
    return normalized, content


def stable(value: dict) -> str:
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"))


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source", required=True, type=Path, help="local bundle with manifest.jsonl, games_metadata.jsonl, and docs/")
    parser.add_argument("--apply", action="store_true", help="write changes; otherwise only preview")
    parser.add_argument("--replace-changed", action="store_true", help="archive and replace existing documents with the same doc_id")
    parser.add_argument("--update-game-metadata", action="store_true", help="allow changed metadata for existing games")
    parser.add_argument("--allow-duplicate-content", action="store_true", help="allow identical text under separate document IDs")
    parser.add_argument("--restore-excluded", action="store_true", help="allow a quarantined document ID to re-enter after correction")
    args = parser.parse_args()

    repo_root = Path(__file__).resolve().parents[1]
    processed = repo_root / "data" / "processed"
    bundle = args.source.resolve()
    if not bundle.is_dir():
        raise IngestError(f"Source bundle is not a directory: {bundle}")
    if bundle == processed.resolve() or processed.resolve() in bundle.parents:
        raise IngestError("Source bundle must be outside data/processed")

    report = read_json(processed / "crawl_report.json")
    data_root = (repo_root / report["output_dir"]).resolve()
    if data_root != (repo_root / "data").resolve():
        raise IngestError(f"Unexpected output_dir in crawl report: {report['output_dir']!r}")

    incoming_games_list = read_jsonl(bundle / "games_metadata.jsonl")
    incoming_docs_list = read_jsonl(bundle / "manifest.jsonl")
    if not incoming_docs_list and not incoming_games_list:
        raise IngestError("Bundle has no game metadata or document records")

    current_games_list = read_jsonl(processed / "games_metadata.jsonl")
    current_docs_list = read_jsonl(processed / "manifest.jsonl")
    excluded_list = read_jsonl(processed / "excluded_docs.jsonl", required=False)
    log_path = processed / "ingestion_log.jsonl"
    log_list = read_jsonl(log_path, required=False)

    incoming_games = {}
    for record in incoming_games_list:
        validate_game(record, bundle / "games_metadata.jsonl")
        game_id = record["game_id"]
        if game_id in incoming_games:
            raise IngestError(f"Duplicate game_id in bundle: {game_id}")
        incoming_games[game_id] = record

    current_games = {record["game_id"]: record for record in current_games_list}
    merged_games = dict(current_games)
    game_changes: list[tuple[str, dict | None, dict]] = []
    conflicts: list[str] = []
    for game_id, record in incoming_games.items():
        old = current_games.get(game_id)
        if old is None:
            merged_games[game_id] = record
            game_changes.append((game_id, None, record))
        elif stable(old) != stable(record):
            if not args.update_game_metadata:
                conflicts.append(f"game metadata changed for {game_id}; pass --update-game-metadata to accept")
            elif old.get("game_name") != record.get("game_name"):
                conflicts.append(f"game_name change for {game_id} requires a coordinated document migration; ingest does not rename games")
            else:
                merged_games[game_id] = record
                game_changes.append((game_id, old, record))

    current_docs = {record["doc_id"]: record for record in current_docs_list}
    current_urls = {record["source_url"]: record["doc_id"] for record in current_docs_list}
    current_hashes: dict[str, list[str]] = {}
    for record in current_docs_list:
        current_hashes.setdefault(record["content_hash"], []).append(record["doc_id"])
    excluded_by_id = {record["doc_id"]: record for record in excluded_list}
    staged_docs: dict[str, tuple[dict, bytes, dict | None, str, list[str], dict | None]] = {}
    incoming_ids: set[str] = set()
    batch_urls: dict[str, str] = {}
    batch_hashes: dict[str, str] = {}

    for input_record in incoming_docs_list:
        record, content = validate_document(input_record, bundle, merged_games)
        doc_id = record["doc_id"]
        if doc_id in incoming_ids:
            raise IngestError(f"Duplicate doc_id in bundle: {doc_id}")
        incoming_ids.add(doc_id)
        if record["source_url"] in batch_urls and batch_urls[record["source_url"]] != doc_id:
            conflicts.append(f"source_url appears under multiple IDs: {record['source_url']}")
        batch_urls[record["source_url"]] = doc_id

        batch_duplicate = batch_hashes.get(record["content_hash"])
        if batch_duplicate and batch_duplicate != doc_id and not args.allow_duplicate_content:
            conflicts.append(f"{doc_id} duplicates content in this bundle under {batch_duplicate}; review or pass --allow-duplicate-content")
        batch_hashes[record["content_hash"]] = doc_id

        url_owner = current_urls.get(record["source_url"])
        if url_owner and url_owner != doc_id:
            conflicts.append(f"source_url already belongs to {url_owner}: {record['source_url']}")

        excluded_record = excluded_by_id.get(doc_id)
        if excluded_record and not args.restore_excluded:
            conflicts.append(f"{doc_id} is quarantined; repair it and pass --restore-excluded to reintroduce it")

        old = current_docs.get(doc_id)
        old_hash = old.get("content_hash") if old else None
        duplicate_ids = [x for x in current_hashes.get(record["content_hash"], []) if x != doc_id]
        if duplicate_ids and not args.allow_duplicate_content:
            conflicts.append(f"{doc_id} duplicates content in {', '.join(duplicate_ids)}; review or pass --allow-duplicate-content")

        target = data_root / record["file_path"]
        if old is None and target.exists():
            conflicts.append(f"untracked destination already exists for {doc_id}: {target}")
        change = "add"
        if old is not None:
            comparable = dict(record)
            comparable["authority_level"] = old.get("authority_level") if "authority_level" in old else comparable.get("authority_level")
            if stable(old) == stable(comparable):
                change = "unchanged"
            else:
                change = "update"
                if not args.replace_changed:
                    conflicts.append(f"{doc_id} changed; pass --replace-changed to archive and update it")
        if excluded_record:
            change = "restore"
        staged_docs[doc_id] = (record, content, old, change, duplicate_ids, excluded_record)

    if conflicts:
        if args.apply:
            event = {
                "timestamp_utc": datetime.now(timezone.utc).isoformat(),
                "operation": "rejected_batch",
                "bundle": bundle.name,
                "details": conflicts,
            }
            write_jsonl(log_path, log_list + [event])
        for item in conflicts:
            print(f"CONFLICT: {item}")
        print("No corpus documents or metadata were changed.")
        return 2

    plan = []
    events = []
    now = datetime.now(timezone.utc).isoformat()
    for doc_id, (record, content, old, change, duplicate_ids, excluded_record) in staged_docs.items():
        if change == "unchanged":
            plan.append(f"unchanged {doc_id}")
        else:
            plan.append(f"{change} {doc_id}")
        events.append(
            {
                "timestamp_utc": now,
                "operation": change,
                "bundle": bundle.name,
                "doc_id": doc_id,
                "game_id": record["game_id"],
                "source_url": record["source_url"],
                "old_hash": old.get("content_hash") if old else None,
                "new_hash": record["content_hash"],
                "duplicate_content_with": duplicate_ids,
                "restored_from_quarantine": excluded_record.get("exclusion_reason") if excluded_record else None,
            }
        )
    for game_id, old, new in game_changes:
        plan.append(f"{'add-game' if old is None else 'update-game'} {game_id}")
        events.append(
            {
                "timestamp_utc": now,
                "operation": "add_game" if old is None else "update_game",
                "bundle": bundle.name,
                "game_id": game_id,
                "old_metadata_hash": hashlib.sha256(stable(old).encode()).hexdigest() if old else None,
                "new_metadata_hash": hashlib.sha256(stable(new).encode()).hexdigest(),
            }
        )

    print(f"mode={'apply' if args.apply else 'preview'}; documents={len(staged_docs)}; games_changed={len(game_changes)}")
    for item in plan:
        print(f"  {item}")
    if not args.apply:
        print("No files changed. Re-run with --apply to commit this batch.")
        return 0

    new_docs = dict(current_docs)
    for doc_id, (record, _content, _old, _change, _duplicates, _excluded) in staged_docs.items():
        if _change != "unchanged":
            new_docs[doc_id] = record
    new_excluded = [record for record in excluded_list if record["doc_id"] not in incoming_ids]
    snapshots: dict[Path, bytes | None] = {}
    try:
        for doc_id, (record, content, old, change, _duplicates, _excluded) in staged_docs.items():
            if change == "unchanged":
                continue
            target = data_root / record["file_path"]
            snapshots[target] = target.read_bytes() if target.exists() else None
            if change == "update" and old is not None:
                old_path = data_root / old["file_path"]
                if not old_path.is_file():
                    raise IngestError(f"Existing manifest path is missing for {doc_id}: {old_path}")
                old_bytes = old_path.read_bytes()
                history_dir = processed / "history" / doc_id
                history_markdown = history_dir / f"{old['content_hash']}.md"
                history_record = history_dir / f"{old['content_hash']}.json"
                if not history_markdown.exists():
                    atomic_write(history_markdown, old_bytes)
                if not history_record.exists():
                    atomic_write(history_record, (json.dumps(old, ensure_ascii=False, indent=2) + "\n").encode("utf-8"))
                if old_path != target:
                    snapshots[old_path] = old_bytes
                    old_path.unlink()
            atomic_write(target, content)

        for game_id, old, _new in game_changes:
            if old is not None:
                archive = processed / "history" / "games" / game_id / f"{hashlib.sha256(stable(old).encode()).hexdigest()}.json"
                if not archive.exists():
                    atomic_write(archive, (json.dumps(old, ensure_ascii=False, indent=2) + "\n").encode("utf-8"))

        for name, records in (
            ("manifest.jsonl", list(new_docs.values())),
            ("games_metadata.jsonl", list(merged_games.values())),
            ("excluded_docs.jsonl", new_excluded),
            ("ingestion_log.jsonl", log_list + events),
        ):
            path = processed / name
            snapshots[path] = path.read_bytes() if path.exists() else None
            write_jsonl(path, records)
    except Exception:
        for path, original in snapshots.items():
            if original is None:
                path.unlink(missing_ok=True)
            else:
                atomic_write(path, original)
        raise

    print(f"Applied successfully; log appended to {log_path.relative_to(repo_root)}")
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except IngestError as error:
        print(f"INGEST ERROR: {error}", file=sys.stderr)
        raise SystemExit(2)
