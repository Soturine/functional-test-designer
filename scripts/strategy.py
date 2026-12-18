#!/usr/bin/env python3
"""Strategy projection (sections Q.3 and R.3): what a reconciled run already knows about its
selection, written as reusable guidance for the next area, with no new model analysis.

The case it serves: a large portfolio (hundreds of specification, acceptance and task items) is
analyzed once to plan the work, and then the same analysis is done again for the next area, or
written by hand into a strategy file before FTD reads everything once more. This command derives
that plan mechanically from records the run has already accepted:
- the selectors, their roles and their files, with digests and how each was read;
- which file defines each authority identifier, and which files only reference it;
- the open identifier conflicts;
- references to files outside the selection;
- an instructions skeleton to edit for the next run.

It is guidance, never authority and never a reading. Every fact names the run, and every file names
its digest. A later run reads and re-checks everything by digest; unchanged files reuse their catalogs
through the reading cache, not through this file. Nothing here is interpreted, summarized or decided:
it copies accepted records, and it never edits the run (a VALIDATED run is frozen).

    python scripts/strategy.py --run <run-dir> [--output <dir>]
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

from common import file_digest, read_json, write_json  # noqa: E402

SCHEMA = "ftd-strategy-projection/1"
NOTICE = ("Guidance derived mechanically from the accepted reading records of one run. It is not functional "
          "authority and not a reading: a later run reads every selected file again under its own contract, "
          "reuses a catalog only when the bytes, role and reading policy still match, and the main model still "
          "decides claims, oracles and conflicts.")


class ProjectionError(ValueError):
    """The run has no reconciled reading to project."""


def build(run_dir: Path) -> dict[str, Any]:
    run_dir = Path(run_dir)
    reconciliation_path = run_dir / "reading" / "reconciliation.json"
    if not reconciliation_path.is_file():
        raise ProjectionError(f"{run_dir} has no reconciled reading yet: reconcile the reading stage first")
    run = read_json(run_dir / "run.json")
    reconciliation = read_json(reconciliation_path)
    sources = read_json(run_dir / "reading" / "source-catalog.json")["sources"]
    authority = read_json(run_dir / "sources.json").get("authority_index", []) \
        if (run_dir / "sources.json").is_file() else []
    referenced: dict[str, set[str]] = {}
    for item in reconciliation.get("identifier_references", []):
        referenced.setdefault(str(item["identifier"]), set()).add(str(item["source"]))
    selectors = []
    files_by_selector: dict[str | None, list[dict[str, Any]]] = {}
    for source in sources:
        files_by_selector.setdefault(source.get("selector_id"), []).append(source)
    for selector in sorted(reconciliation.get("selectors", []), key=lambda s: s.get("path", "")):
        files = files_by_selector.get(selector["selector_id"], [])
        selectors.append({"path": selector["path"], "role": selector["role"], "files": [
            {k: s[k] for k in ("path", "content_digest", "reading_status", "same_content_as") if s.get(k)}
            for s in sorted(files, key=lambda s: s["path"])]})
    return {
        "schema": SCHEMA,
        "notice": NOTICE,
        "derived_from": {
            "run_id": run["run_id"], "selection_fingerprint": run.get("selection_fingerprint"),
            "reading_policy": reconciliation.get("reading_policy"),
            "records": {name: file_digest(run_dir / name) for name in
                        ("run.json", "sources.json", "reading/reconciliation.json", "reading/source-catalog.json")
                        if (run_dir / name).is_file()},
        },
        "profile": run.get("profile"),
        "selectors": selectors,
        "authority_identifiers": [
            {"identifier": item["identifier"], "title": item.get("title") or "", "defined_in": item.get("source", ""),
             "referenced_by": sorted(referenced.get(str(item["identifier"]), ()))}
            for item in sorted(authority, key=lambda i: (str(i.get("source", "")), str(i["identifier"])))],
        "open_identifier_conflicts": reconciliation.get("identifier_conflicts", []),
        "references_outside_selection": sorted(
            {(r["source"], str(r["target"])) for r in reconciliation.get("cross_references", [])
             if not r.get("selected") and r.get("target")}),
        "failed_or_partial": [{"path": s["path"], "reading_status": s["reading_status"]} for s in sources
                              if s.get("reading_status") in {"FAILED", "PARTIAL", "UNSUPPORTED"}],
    }


def as_markdown(projection: dict[str, Any]) -> str:
    origin = projection["derived_from"]
    lines = [f"# Strategy projection of run `{origin['run_id']}`", "", f"> {projection['notice']}", "",
             f"Selection fingerprint `{origin['selection_fingerprint']}` · reading policy "
             f"`{origin['reading_policy']}`.", "", "## Selection", ""]
    for selector in projection["selectors"]:
        lines.append(f"- `{selector['path']}` ({selector['role']}), {len(selector['files'])} file(s)")
        for item in selector["files"]:
            shared = f", same content as `{item['same_content_as']}`" if item.get("same_content_as") else ""
            lines.append(f"  - `{item['path']}` · {item.get('reading_status', '?')} · "
                         f"`{item['content_digest'][:12]}`{shared}")
    if projection["authority_identifiers"]:
        lines += ["", "## Authority identifiers", "", "| Identifier | Defined in | Referenced by | Title |",
                  "| --- | --- | --- | --- |"]
        for item in projection["authority_identifiers"]:
            title = item["title"].replace("|", "\\|")
            lines.append(f"| {item['identifier']} | `{item['defined_in']}` | "
                         f"{', '.join(f'`{r}`' for r in item['referenced_by']) or '—'} | {title} |")
    sections = (("Open identifier conflicts (for the main model; never resolved here)",
                 [f"- {c['identifier']}: " + "; ".join(f"`{s['source']}`" for s in c.get("statements", []))
                  for c in projection["open_identifier_conflicts"]]),
                ("References to files outside the selection (not followed)",
                 [f"- `{source}` → `{target}`" for source, target in projection["references_outside_selection"]]),
                ("Files not completely read", [f"- `{f['path']}`: {f['reading_status']}"
                                               for f in projection["failed_or_partial"]]))
    for title, items in sections:
        if items:
            lines += ["", f"## {title}", "", *items]
    lines += ["", "## Instructions skeleton for the next run", "",
              "Edit the selection for the next area; unchanged files will reuse their catalogs.", "", "```text",
              "Fontes / Sources:"]
    lines += [f"- {s['path']} ({s['role']})" for s in projection["selectors"]]
    lines += ["```", ""]
    return "\n".join(lines)


def write(run_dir: Path, output: Path | None = None) -> dict[str, str]:
    projection = build(run_dir)
    run_dir = Path(run_dir).resolve()
    folder = Path(output) if output else run_dir.parent.parent / "strategy"
    stem = folder / f"{projection['derived_from']['run_id']}"
    write_json(stem.with_suffix(".json"), projection)
    stem.with_suffix(".md").write_text(as_markdown(projection), encoding="utf-8", newline="\n")
    return {"json": str(stem.with_suffix(".json")), "markdown": str(stem.with_suffix(".md"))}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Write the strategy projection of a reconciled run (guidance only)")
    parser.add_argument("--run", required=True)
    parser.add_argument("--output", help="folder; default <artifact-root>/.ftd/strategy")
    args = parser.parse_args(argv)
    try:
        paths = write(Path(args.run), Path(args.output) if args.output else None)
    except (ProjectionError, OSError, KeyError) as exc:
        print(json.dumps({"error": str(exc)}))
        return 1
    print(json.dumps(paths))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
