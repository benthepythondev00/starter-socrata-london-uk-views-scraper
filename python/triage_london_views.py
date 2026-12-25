#!/usr/bin/env python3
"""Offline ingestion-readiness triage CLI for Socrata London UK Views Scraper exports.

Reads a saved JSON export from https://apify.com/benthepythondev/socrata-london-uk-views-scraper
without credentials or network calls, preserves all identifiers as strings, deduplicates
by dataset `id`, scores each view from 0 to 100 across the Actor's real export fields,
and classifies every valid record as `ready` or `review` against `--min-score`.
"""
from __future__ import annotations

import argparse
import csv
import json
import pathlib
import sys
from typing import Any
from urllib.parse import urlparse

ACTOR_URL = "https://apify.com/benthepythondev/socrata-london-uk-views-scraper"
DEFAULT_MIN_SCORE = 75

ID_FIELDS = ("id", "organization_id", "groups_id", "resources_id")
TEXT_FIELDS = (
    "name",
    "organization_name",
    "groups_name",
    "resources_name",
    "title",
    "organization_title",
    "groups_title",
    "url",
    "description",
    "resources_description",
    "source",
    "scraped_at",
)
CSV_COLUMNS = (
    "id",
    "decision",
    "readiness_score",
    "blockers",
    "missing_fields",
    "title",
    "name",
    "organization_id",
    "organization_title",
    "groups_id",
    "groups_title",
    "resources_id",
    "resources_name",
    "url",
    "source",
    "scraped_at",
)


def preserve_id(value: Any) -> str | None:
    """Return an identifier as a trimmed string without numeric coercion, or None."""
    if value is None or isinstance(value, (bool, dict, list)):
        return None
    text = str(value).strip()
    return text or None


def clean_text(value: Any) -> str | None:
    """Return a trimmed string for non-empty scalar text values, else None."""
    if value is None or isinstance(value, (bool, dict, list)):
        return None
    text = " ".join(str(value).split())
    return text or None


def is_valid_http_url(value: str | None) -> bool:
    if not value:
        return False
    parsed = urlparse(value)
    return parsed.scheme in {"http", "https"} and bool(parsed.netloc) and "." in parsed.netloc


def normalize_row(raw: Any) -> dict[str, str | None] | None:
    """Normalize one raw export row while preserving every identifier as a string."""
    if not isinstance(raw, dict):
        return None
    row: dict[str, str | None] = {}
    for field in ID_FIELDS:
        row[field] = preserve_id(raw.get(field))
    for field in TEXT_FIELDS:
        row[field] = clean_text(raw.get(field))
    return row


def score_row(row: dict[str, str | None], min_score: int = DEFAULT_MIN_SCORE) -> dict[str, Any]:
    """Compute the deterministic 0-100 readiness score and `ready`/`review` decision."""
    score = 0
    missing_fields: list[str] = []
    blockers: list[str] = []

    if row["id"]:
        score += 15
    else:
        missing_fields.append("id")
        blockers.append("missing_id")

    if row["title"] or row["name"]:
        score += 15
    else:
        missing_fields.append("title_or_name")

    if is_valid_http_url(row["url"]):
        score += 20
    else:
        missing_fields.append("url")
        blockers.append("missing_url" if not row["url"] else "invalid_url")

    if row["resources_id"]:
        score += 15
    else:
        missing_fields.append("resources_id")
        blockers.append("missing_resources_id")

    if row["organization_id"] and (row["organization_title"] or row["organization_name"]):
        score += 15
    else:
        missing_fields.append("organization")

    if row["groups_id"] and (row["groups_title"] or row["groups_name"]):
        score += 10
    else:
        missing_fields.append("group")

    if row["resources_name"] or row["description"] or row["resources_description"]:
        score += 10
    else:
        missing_fields.append("context_description")

    decision = "ready" if (not blockers and score >= min_score) else "review"

    return {
        "id": row["id"],
        "organization_id": row["organization_id"],
        "groups_id": row["groups_id"],
        "resources_id": row["resources_id"],
        "name": row["name"],
        "organization_name": row["organization_name"],
        "groups_name": row["groups_name"],
        "resources_name": row["resources_name"],
        "title": row["title"],
        "organization_title": row["organization_title"],
        "groups_title": row["groups_title"],
        "url": row["url"],
        "description": row["description"],
        "resources_description": row["resources_description"],
        "source": row["source"],
        "scraped_at": row["scraped_at"],
        "readiness_score": score,
        "decision": decision,
        "blockers": blockers,
        "missing_fields": missing_fields,
    }


def matches_filter(record: dict[str, Any], needle: str | None, fields: tuple[str, ...]) -> bool:
    if not needle:
        return True
    target = needle.strip().lower()
    if not target:
        return True
    for field in fields:
        value = record.get(field)
        if value and target in str(value).lower():
            return True
    return False


def triage_rows(
    raw_rows: list[Any],
    *,
    min_score: int = DEFAULT_MIN_SCORE,
    organization: str | None = None,
    group: str | None = None,
    decision_filter: str = "all",
) -> dict[str, Any]:
    """Deduplicate, score, filter, and summarize exported London Datastore rows."""
    if not 0 <= min_score <= 100:
        raise ValueError("min_score must be between 0 and 100")
    if decision_filter not in {"all", "ready", "review"}:
        raise ValueError("decision_filter must be 'all', 'ready', or 'review'")

    by_id: dict[str, dict[str, Any]] = {}
    id_order: list[str] = []
    duplicate_ids: list[str] = []
    duplicates_removed = 0
    invalid_rows: list[dict[str, Any]] = []

    for index, raw in enumerate(raw_rows):
        normalized = normalize_row(raw)
        if normalized is None:
            invalid_rows.append({"index": index, "reason": "non_object_row"})
            continue
        if not normalized["id"]:
            invalid_rows.append({"index": index, "reason": "missing_id"})
            continue

        scored = score_row(normalized, min_score=min_score)
        row_id = scored["id"]
        if row_id in by_id:
            duplicates_removed += 1
            if row_id not in duplicate_ids:
                duplicate_ids.append(row_id)
            existing = by_id[row_id]
            # Keep the higher-scoring record; tie-break by keeping the earlier row.
            if scored["readiness_score"] > existing["readiness_score"] or (
                scored["readiness_score"] == existing["readiness_score"]
                and len(scored["blockers"]) < len(existing["blockers"])
            ):
                by_id[row_id] = scored
        else:
            by_id[row_id] = scored
            id_order.append(row_id)

    deduped = [by_id[row_id] for row_id in id_order]

    filtered: list[dict[str, Any]] = []
    for record in deduped:
        if not matches_filter(
            record, organization, ("organization_id", "organization_name", "organization_title")
        ):
            continue
        if not matches_filter(record, group, ("groups_id", "groups_name", "groups_title")):
            continue
        if decision_filter != "all" and record["decision"] != decision_filter:
            continue
        filtered.append(record)

    # Sort deterministically: ready first, then highest score, then string ID ascending.
    filtered.sort(key=lambda item: (0 if item["decision"] == "ready" else 1, -item["readiness_score"], item["id"]))

    ready_count = sum(1 for item in filtered if item["decision"] == "ready")
    review_count = sum(1 for item in filtered if item["decision"] == "review")

    return {
        "actor_url": ACTOR_URL,
        "min_score": min_score,
        "total_input_rows": len(raw_rows),
        "unique_rows": len(deduped),
        "duplicates_removed": duplicates_removed,
        "duplicate_ids": duplicate_ids,
        "invalid_row_count": len(invalid_rows),
        "invalid_rows": invalid_rows,
        "matched_rows": len(filtered),
        "ready_count": ready_count,
        "review_count": review_count,
        "records": filtered,
    }


def load_export(path: pathlib.Path) -> list[Any]:
    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError as exc:
        raise ValueError(f"Input file not found: {path}") from exc
    except json.JSONDecodeError as exc:
        raise ValueError(f"Malformed JSON in {path}: {exc.msg} at line {exc.lineno}") from exc

    if isinstance(payload, list):
        return payload
    if isinstance(payload, dict) and isinstance(payload.get("items"), list):
        return payload["items"]
    raise ValueError("Export JSON must be a JSON array of rows or an object with an 'items' array")


def write_csv(path: pathlib.Path, records: list[dict[str, Any]]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=CSV_COLUMNS)
        writer.writeheader()
        for record in records:
            row = {col: record.get(col) for col in CSV_COLUMNS}
            row["blockers"] = ";".join(record.get("blockers") or [])
            row["missing_fields"] = ";".join(record.get("missing_fields") or [])
            writer.writerow(row)


def format_summary(report: dict[str, Any]) -> str:
    lines = [
        f"Socrata London UK Views Triage (min_score={report['min_score']})",
        f"Input rows: {report['total_input_rows']} | Unique: {report['unique_rows']} | "
        f"Duplicates removed: {report['duplicates_removed']} | Invalid: {report['invalid_row_count']}",
        f"Matched: {report['matched_rows']} | Ready: {report['ready_count']} | Review: {report['review_count']}",
    ]
    for record in report["records"]:
        blockers = ",".join(record["blockers"]) if record["blockers"] else "none"
        lines.append(
            f"- [{record['decision'].upper()} {record['readiness_score']:3d}] "
            f"id={record['id']} | title={record['title'] or record['name'] or 'untitled'} | blockers={blockers}"
        )
    return "\n".join(lines)


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description=(
            "Offline ingestion-readiness triage CLI for Socrata London UK Views Scraper exports "
            f"({ACTOR_URL})."
        )
    )
    parser.add_argument("--input", required=True, help="Path to a saved JSON export file")
    parser.add_argument(
        "--min-score",
        type=int,
        default=DEFAULT_MIN_SCORE,
        help=f"Minimum readiness score (0-100) required for decision='ready' (default: {DEFAULT_MIN_SCORE})",
    )
    parser.add_argument("--organization", default=None, help="Filter by organization id, name, or title")
    parser.add_argument("--group", default=None, help="Filter by group id, name, or title")
    parser.add_argument(
        "--decision",
        choices=("all", "ready", "review"),
        default="all",
        help="Return all triaged rows, only ready rows, or only review rows (default: all)",
    )
    parser.add_argument(
        "--format",
        choices=("json", "summary"),
        default="json",
        help="Stdout format (default: json)",
    )
    parser.add_argument("--output", default=None, help="Optional path to write the JSON report")
    parser.add_argument("--csv", default=None, help="Optional path to write a flat CSV table")
    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    try:
        raw_rows = load_export(pathlib.Path(args.input))
        report = triage_rows(
            raw_rows,
            min_score=args.min_score,
            organization=args.organization,
            group=args.group,
            decision_filter=args.decision,
        )
    except ValueError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2

    if args.output:
        out_path = pathlib.Path(args.output)
        out_path.parent.mkdir(parents=True, exist_ok=True)
        out_path.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")

    if args.csv:
        write_csv(pathlib.Path(args.csv), report["records"])

    if args.format == "summary":
        print(format_summary(report))
    else:
        print(json.dumps(report, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
