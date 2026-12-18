#!/usr/bin/env python3
"""Mechanical preflight of a source selection, before any reading (section R.3).

It inventories what the selectors resolve to: files, bytes and formats per selector; files two
selectors both reach (each is still owned and read once); identical content under different paths;
files the existing catalog cache will probably spare from a new reading; and files no reader can
use. It hashes bytes and reads metadata only. It never interprets content, decides roles or
authority, marks anything read, or replaces the native reading stage: `start` re-checks every cache
entry strictly, and a forecast here is only a forecast.
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any

SCRIPT_DIR = Path(__file__).resolve().parent
if str(SCRIPT_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPT_DIR))

import reading  # noqa: E402
import sources  # noqa: E402
from common import file_digest, read_json  # noqa: E402

TEXT_BYTES_PER_TOKEN = 4  # ESTIMATE for text formats only; PDFs, images and documents are not estimated


def _cache_candidate(artifact_root: Path | None, path: str, digest: str, role: str) -> bool:
    if artifact_root is None:
        return False
    cached = reading._cache_path(artifact_root, reading.source_key(path))
    if not cached.is_file():
        return False
    try:
        entry = read_json(cached)
    except Exception:
        return False
    return (entry.get("content_digest") == digest and entry.get("role") == role
            and entry.get("status") == "CATALOGED" and entry.get("reading_policy") == reading.READING_POLICY)


def preflight(workspace: Path, selections: list[dict[str, str]], artifact_root: Path | None = None) -> dict[str, Any]:
    workspace = Path(workspace).resolve()
    owned = sources.selector_ownership(workspace, selections)
    reach: dict[str, list[str]] = {}
    for item in selections:
        for path in sources.resolve_selected_scope(workspace, [item["path"]])["resolved_scope_paths"]:
            reach.setdefault(path, []).append(item["path"])
    files, by_digest, by_format = [], {}, {}
    for selector in owned:
        for path in selector["files"]:
            absolute = workspace / path
            size = absolute.stat().st_size
            fmt = sources.source_format(path)
            digest = file_digest(absolute)
            record = {"path": path, "selector": selector["path"], "role": selector["role"], "format": fmt,
                      "bytes": size, "content_digest": digest,
                      "cache_candidate": _cache_candidate(artifact_root, path, digest, selector["role"])}
            files.append(record)
            by_digest.setdefault(digest, []).append(record)
            totals = by_format.setdefault(fmt, {"files": 0, "bytes": 0})
            totals["files"] += 1
            totals["bytes"] += size
    duplicates = [{"content_digest": digest, "paths": [r["path"] for r in group],
                   "roles": sorted({r["role"] for r in group})}
                  for digest, group in by_digest.items() if len(group) > 1]
    text_bytes = sum(r["bytes"] for r in files if r["format"] == "text")
    return {
        "schema": "ftd-preflight/1", "workspace": str(workspace), "read": "metadata and bytes hashed; no content interpreted",
        "selectors": [{"path": s["path"], "role": s["role"], "files": len(s["files"]),
                       "bytes": sum(r["bytes"] for r in files if r["selector"] == s["path"])} for s in owned],
        "totals": {"files": len(files), "bytes": sum(r["bytes"] for r in files), "by_format": by_format},
        "overlaps": [{"path": path, "selectors": names, "owned_by": next(r["selector"] for r in files if r["path"] == path)}
                     for path, names in sorted(reach.items()) if len(names) > 1],
        "duplicate_content": duplicates,
        "cache_candidates": [r["path"] for r in files if r["cache_candidate"]],
        "unsupported": [r["path"] for r in files if r["format"] == "other"],
        "estimate": {"text_tokens_approx": -(-text_bytes // TEXT_BYTES_PER_TOKEN),
                     "basis": f"ESTIMATE: text bytes / {TEXT_BYTES_PER_TOKEN}; PDFs, images and documents not estimated",
                     "files_to_read_after_cache": len(files) - sum(r["cache_candidate"] for r in files)},
        "files": files,
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Mechanical preflight of a source selection (reads no content)")
    parser.add_argument("--workspace", type=Path, default=Path("."))
    parser.add_argument("--source", action="append", required=True, metavar="PATH=ROLE",
                        help="a selector and its role, as for pipeline.py start (repeatable)")
    parser.add_argument("--artifact-root", type=Path, help="the artifact root whose catalog cache would be reused")
    args = parser.parse_args(argv)
    selections = []
    for item in args.source:
        path, sep, role = item.rpartition("=")
        if not sep:
            parser.error(f"--source expects PATH=ROLE, got {item!r}")
        selections.append({"path": path, "role": role.strip().upper()})
    try:
        result = preflight(args.workspace, selections, args.artifact_root)
    except (sources.ScopeError, OSError) as exc:
        print(json.dumps({"errors": [str(exc)]}, indent=2))
        return 1
    print(json.dumps({k: v for k, v in result.items() if k != "files"}, indent=2, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
