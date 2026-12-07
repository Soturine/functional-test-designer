#!/usr/bin/env python3
"""Optional private source snapshots (FTD-I02).

A run records each selected source's SHA-256 (`sources.json` `content_digest`), which detects a
later edit but cannot bring the original back. On explicit request this module keeps a private,
content-addressed copy of the exact bytes the run read, inside the run folder, so an old run can be
re-verified and its original sources recovered after the working files change.

- Opt-in only (`capture`); nothing is copied by default and nothing is ever uploaded.
- A file whose current bytes no longer match the run's digest is refused: a snapshot of changed
  content would misrepresent what the run read.
- Secret-like files (environment files, keys, certificates, credential stores) are never copied,
  even when selected; they are recorded as EXCLUDED_SECRET_PATTERN.
- Retention is explicit (`--retention-days`); `prune` removes only expired snapshot files of this run.
- `restore` writes the original bytes to a new destination; it never overwrites a working source.
"""

from __future__ import annotations

import argparse
import json
import re
import shutil
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

SCRIPT_DIR = Path(__file__).resolve().parent
if str(SCRIPT_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPT_DIR))

from common import file_digest, read_json, write_json  # noqa: E402

FOLDER = "source-snapshots"
SCHEMA = "ftd-source-snapshots/1"
SECRET_NAMES = re.compile(
    r"(^|/)(\.env(\..*)?|\.npmrc|\.pypirc|\.netrc|id_(rsa|dsa|ecdsa|ed25519)(\.pub)?|credentials?(\.[a-z]+)?|"
    r"secrets?(\.[a-z]+)?|.*\.(pem|key|p12|pfx|jks|keystore|kdbx|ppk))$", re.I)


def _now() -> datetime:
    return datetime.now(timezone.utc).replace(microsecond=0)


def _iso(value: datetime) -> str:
    return value.isoformat().replace("+00:00", "Z")


def _context(run_dir: Path) -> tuple[Path, list[dict[str, Any]]]:
    run = read_json(Path(run_dir) / "run.json")
    records = read_json(Path(run_dir) / "sources.json")["records"]
    return Path(run["workspace"]), [r for r in records if r.get("content_digest") and r.get("path")]


def _index_path(run_dir: Path) -> Path:
    return Path(run_dir) / FOLDER / "index.json"


def load_index(run_dir: Path) -> dict[str, Any] | None:
    path = _index_path(run_dir)
    return read_json(path) if path.is_file() else None


def capture(run_dir: Path, *, retention_days: int | None = None) -> dict[str, Any]:
    run_dir = Path(run_dir).resolve()
    workspace, records = _context(run_dir)
    folder = run_dir / FOLDER
    now = _now()
    entries = []
    for record in records:
        path, digest = record["path"], record["content_digest"]
        source = workspace / path
        entry = {"path": path, "digest": digest}
        if SECRET_NAMES.search(path.replace("\\", "/")):
            entries.append({**entry, "status": "EXCLUDED_SECRET_PATTERN"})
            continue
        if not source.is_file():
            entries.append({**entry, "status": "MISSING_AT_CAPTURE"})
            continue
        if file_digest(source) != digest:
            entries.append({**entry, "status": "CHANGED_BEFORE_CAPTURE"})
            continue
        target = folder / "objects" / digest
        if not target.is_file():
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(source, target)
        entries.append({**entry, "status": "CAPTURED", "bytes": target.stat().st_size})
    index = {"schema": SCHEMA, "run_id": run_dir.name, "captured_at": _iso(now),
             "retention_until": _iso(now + timedelta(days=retention_days)) if retention_days else None,
             "private": True, "uploaded": False, "sources": entries}
    write_json(_index_path(run_dir), index)
    return {"index": str(_index_path(run_dir)), "captured": sum(e["status"] == "CAPTURED" for e in entries),
            "refused": [e for e in entries if e["status"] != "CAPTURED"]}


def verify(run_dir: Path) -> dict[str, Any]:
    """Each source as the run recorded it: UNCHANGED, CHANGED or MISSING now, and whether the
    original bytes are RECOVERABLE from an intact snapshot."""
    run_dir = Path(run_dir).resolve()
    workspace, records = _context(run_dir)
    index = load_index(run_dir) or {"sources": []}
    snapshots = {e["path"]: e for e in index["sources"]}
    results = []
    for record in records:
        source = workspace / record["path"]
        current = ("MISSING" if not source.is_file()
                   else "UNCHANGED" if file_digest(source) == record["content_digest"] else "CHANGED")
        snap = snapshots.get(record["path"])
        stored = run_dir / FOLDER / "objects" / record["content_digest"]
        if snap is None or snap["status"] != "CAPTURED":
            recovery = snap["status"] if snap else "NO_SNAPSHOT"
        elif not stored.is_file():
            recovery = "SNAPSHOT_MISSING"
        elif file_digest(stored) != record["content_digest"]:
            recovery = "SNAPSHOT_CORRUPT"
        else:
            recovery = "RECOVERABLE"
        results.append({"path": record["path"], "current": current, "recovery": recovery})
    return {"run_id": run_dir.name, "sources": results,
            "changed": sum(r["current"] != "UNCHANGED" for r in results),
            "unrecoverable_changes": [r["path"] for r in results if r["current"] != "UNCHANGED" and r["recovery"] != "RECOVERABLE"]}


def restore(run_dir: Path, path: str, destination: Path) -> Path:
    run_dir = Path(run_dir).resolve()
    workspace, records = _context(run_dir)
    record = next((r for r in records if r["path"] == path), None)
    if record is None:
        raise ValueError(f"{path!r} is not a source of run {run_dir.name}")
    stored = run_dir / FOLDER / "objects" / record["content_digest"]
    if not stored.is_file() or file_digest(stored) != record["content_digest"]:
        raise ValueError(f"no intact snapshot of {path!r}; capture snapshots before the sources change")
    destination = Path(destination).resolve()
    if destination == (workspace / path).resolve() or destination.exists():
        raise ValueError("restore never overwrites a file; choose a new destination")
    destination.parent.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(stored, destination)
    return destination


def prune(run_dir: Path, *, now: datetime | None = None) -> dict[str, Any]:
    """Remove this run's snapshot objects once their retention date has passed. The index stays,
    marked EXPIRED, so verification reports the original as no longer recoverable."""
    run_dir = Path(run_dir).resolve()
    index = load_index(run_dir)
    if not index or not index.get("retention_until"):
        return {"pruned": 0, "reason": "no retention date was set"}
    if (now or _now()) < datetime.fromisoformat(index["retention_until"].replace("Z", "+00:00")):
        return {"pruned": 0, "reason": f"retained until {index['retention_until']}"}
    pruned = 0
    for entry in index["sources"]:
        stored = run_dir / FOLDER / "objects" / entry["digest"]
        if entry["status"] == "CAPTURED" and stored.is_file():
            stored.unlink()
            pruned += 1
        if entry["status"] == "CAPTURED":
            entry["status"] = "EXPIRED"
    write_json(_index_path(run_dir), index)
    return {"pruned": pruned}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("action", choices=("capture", "verify", "restore", "prune"))
    parser.add_argument("--run", required=True, type=Path)
    parser.add_argument("--retention-days", type=int)
    parser.add_argument("--path", help="with restore: the source path as the run recorded it")
    parser.add_argument("--to", type=Path, help="with restore: a new destination file")
    args = parser.parse_args(argv)
    try:
        if args.action == "capture":
            result: Any = capture(args.run, retention_days=args.retention_days)
        elif args.action == "verify":
            result = verify(args.run)
        elif args.action == "restore":
            if not (args.path and args.to):
                raise ValueError("restore needs --path and --to")
            result = {"restored": str(restore(args.run, args.path, args.to))}
        else:
            result = prune(args.run)
    except (ValueError, OSError, KeyError) as exc:
        print(json.dumps({"errors": [str(exc)]}, indent=2, ensure_ascii=False))
        return 1
    print(json.dumps(result, indent=2, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
