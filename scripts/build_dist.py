#!/usr/bin/env python3
"""Optional reproducible distributions of FTD (DGF-05). The full repository stays the reference
distribution; this only writes an extra artifact for people who want a smaller install.

    python scripts/build_dist.py runtime --output <dir>   # skill + wrappers, no docs/tests/history
    python scripts/build_dist.py plugin --output <dir>    # optional native Claude Code plugin (DGF-09)

`runtime` holds what the agent and the runtime read: SKILL.md, scripts, references, entrypoints,
schemas, the worked domain packs `references/stage-contracts.md` points to (they also let the
installed copy test itself with `benchmark.py packs`), the instructions template, the `/ftd-*`
wrappers, requirements, VERSION, LICENSE and ATTRIBUTION. Screenshots, history, examples and the
unit tests stay in the full distribution.

`plugin` lays the same runtime set out as a Claude Code plugin named `ftd`, plus a local
marketplace for it: `.claude-plugin/plugin.json`, the skill unchanged under
`skills/functional-test-designer/`, and one command per `/ftd-*` wrapper, renamed into the plugin
namespace (`/ftd-gen` becomes `/ftd:gen`). Each command is generated from the wrapper it replaces,
with its entry-point path written as `${CLAUDE_PLUGIN_ROOT}/skills/...`, which Claude Code
substitutes in command content. The skill, its scripts and its contracts are byte-identical to the
traditional install, so the core stays portable and provider-neutral; only the packaging differs.

The archive is reproducible: entries are sorted, timestamps fixed and permissions normalized, so
the same tree gives the same bytes. `DISTRIBUTION.json` inside it lists every file with its
SHA-256, the version, and what was left out. Nothing is downloaded, installed or published.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import re
import sys
import zipfile
from pathlib import Path
from typing import Any

SKILL_ROOT = Path(__file__).resolve().parent.parent
NAME = "functional-test-designer"
RUNTIME_FILES = ("SKILL.md", "VERSION", "LICENSE", "ATTRIBUTION.md", "requirements.txt", "docs/instructions.md")
RUNTIME_DIRS = ("scripts", "references", "entrypoints", "schemas", "benchmarks/domains",
                ".claude/commands", ".cursor/commands")
OMITTED = ("README.md", "README.pt-BR.md", "CHANGELOG.md", "AGENTS.md", "site", "docs (except docs/instructions.md)", "examples", "tests",
           "benchmarks (except benchmarks/domains)")
SKIPPED_PARTS = {"__pycache__", ".pytest_cache", ".mypy_cache"}
SKIPPED_SUFFIXES = {".pyc", ".pyo"}
FIXED_TIME = (1980, 1, 1, 0, 0, 0)


class DistError(Exception):
    pass


def version(root: Path = SKILL_ROOT) -> str:
    return (root / "VERSION").read_text(encoding="utf-8").strip()


def _wanted(path: Path, root: Path) -> bool:
    relative = path.relative_to(root)
    return (path.is_file() and not SKIPPED_PARTS & set(relative.parts)
            and path.suffix not in SKIPPED_SUFFIXES)


def runtime_files(root: Path = SKILL_ROOT) -> list[str]:
    """The runtime set as POSIX paths relative to the skill root, sorted."""
    files = []
    for name in RUNTIME_FILES:
        if not (root / name).is_file():
            raise DistError(f"runtime file {name} is missing")
        files.append(name)
    for folder in RUNTIME_DIRS:
        base = root / folder
        if not base.is_dir():
            raise DistError(f"runtime folder {folder} is missing")
        files.extend(p.relative_to(root).as_posix() for p in base.rglob("*") if _wanted(p, root))
    return sorted(set(files))


def _digest(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def manifest(kind: str, entries: dict[str, bytes], root: Path = SKILL_ROOT, **extra: Any) -> dict[str, Any]:
    return {"schema": "ftd-distribution/1", "kind": kind, "name": NAME, "version": version(root),
            "files": {name: {"sha256": _digest(data), "bytes": len(data)} for name, data in sorted(entries.items())},
            "omitted": list(OMITTED), "full_distribution": "the complete repository at the same version", **extra}


def write_zip(destination: Path, prefix: str, entries: dict[str, bytes]) -> Path:
    destination.parent.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(destination, "w", compression=zipfile.ZIP_DEFLATED, compresslevel=9) as archive:
        for name in sorted(entries):
            info = zipfile.ZipInfo(f"{prefix}/{name}", date_time=FIXED_TIME)
            info.compress_type = zipfile.ZIP_DEFLATED
            info.external_attr = 0o644 << 16
            info.create_system = 3  # the same bytes on every build platform
            archive.writestr(info, entries[name])
    return destination


def runtime_entries(root: Path = SKILL_ROOT) -> dict[str, bytes]:
    entries = {name: (root / name).read_bytes() for name in runtime_files(root)}
    entries["DISTRIBUTION.json"] = (json.dumps(manifest("runtime", entries, root), indent=2, ensure_ascii=False)
                                    + "\n").encode("utf-8")
    return entries


def build_runtime(output: Path, root: Path = SKILL_ROOT) -> dict[str, Any]:
    entries = runtime_entries(root)
    path = write_zip(Path(output) / f"{NAME}-runtime-{version(root)}.zip", NAME, entries)
    return {"kind": "runtime", "archive": str(path), "files": len(entries), "bytes": sum(map(len, entries.values())),
            "archive_bytes": path.stat().st_size, "sha256": _digest(path.read_bytes())}


PLUGIN = "ftd"
MARKETPLACE = "ftd-local"
SKILL_DIR = f"skills/{NAME}"
WRAPPERS = ".claude/commands"
ENTRYPOINT = re.compile(r"`entrypoints/([a-z-]+\.md)`")


def plugin_command(text: str) -> str:
    """A wrapper rewritten for the plugin: same frontmatter and instructions, the entry point at
    its installed path, and the skill named as the plugin exposes it."""
    if not ENTRYPOINT.search(text):
        raise DistError("a wrapper names no entrypoints/<intent>.md")
    text = ENTRYPOINT.sub(lambda m: f"`${{CLAUDE_PLUGIN_ROOT}}/{SKILL_DIR}/entrypoints/{m.group(1)}`", text)
    return text.replace("the functional-test-designer shared core", f"the `{PLUGIN}:{NAME}` skill (shared core)")


REPOSITORY = "https://github.com/Soturine/functional-test-designer"


def plugin_readme(commands: list[str], root: Path = SKILL_ROOT) -> str:
    rows = "\n".join(f"| `/{PLUGIN}:{c}` | `/ftd-{c}` |" for c in commands)
    return f"""# FTD plugin for Claude Code ({version(root)})

Functional Test Designer designs traceable, executable functional Test Cases from the requirements,
documents, code and tests you select, in any domain. It writes offline HTML, Markdown and JSON and a
local Azure DevOps Test Plans package; it publishes to Azure only when you explicitly ask and approve.

This plugin is an optional packaging of the same portable skill. The skill, its scripts and its
contracts are identical to the traditional install from the repository, which stays supported.

## Install

~~~text
/plugin marketplace add <folder holding this marketplace>
/plugin install {PLUGIN}@{MARKETPLACE}
~~~

Python 3.11+ with the packages in `skills/{NAME}/requirements.txt` is required, preferably in a
virtual environment. `skills/{NAME}/scripts/doctor.py` checks the interpreter without changing it.

## Commands

The plugin namespaces every command:

| Plugin | Traditional install |
| --- | --- |
{rows}

The skill itself is `{PLUGIN}:{NAME}`; plain requests such as "generate the test cases for this PRD"
also select it. Full documentation, examples and history: {REPOSITORY}
"""


def plugin_entries(root: Path = SKILL_ROOT) -> dict[str, bytes]:
    files = [name for name in runtime_files(root) if not name.startswith((".claude/", ".cursor/"))]
    entries = {f"{SKILL_DIR}/{name}": (root / name).read_bytes() for name in files}
    commands = sorted((root / WRAPPERS).glob("ftd-*.md"))
    if not commands:
        raise DistError("no /ftd-* wrappers to turn into plugin commands")
    for wrapper in commands:
        name = wrapper.name.removeprefix("ftd-")
        entries[f"commands/{name}"] = plugin_command(wrapper.read_text(encoding="utf-8")).encode("utf-8")
    entries[".claude-plugin/plugin.json"] = (json.dumps({
        "name": PLUGIN, "version": version(root),
        "description": "Functional Test Designer: traceable, executable functional test cases from the sources you "
                       "select. Optional packaging of the same portable skill.",
        "author": {"name": "Soturine", "url": REPOSITORY}, "repository": REPOSITORY, "homepage": REPOSITORY,
        "license": "MIT", "keywords": ["testing", "test-design", "qa", "test-cases"],
    }, indent=2) + "\n").encode("utf-8")
    entries["README.md"] = plugin_readme([c.name.removeprefix("ftd-")[:-3] for c in commands], root).encode("utf-8")
    entries["DISTRIBUTION.json"] = (json.dumps(manifest("plugin", entries, root, plugin=PLUGIN,
                                                        commands=[f"/{PLUGIN}:{c.name.removeprefix('ftd-')[:-3]}"
                                                                  for c in commands],
                                                        skill=f"{PLUGIN}:{NAME}"), indent=2) + "\n").encode("utf-8")
    return entries


def marketplace(root: Path = SKILL_ROOT) -> bytes:
    return (json.dumps({"name": MARKETPLACE, "owner": {"name": "Functional Test Designer"},
                        "description": "Local marketplace for the optional FTD plugin",
                        "plugins": [{"name": PLUGIN, "source": f"./plugins/{PLUGIN}", "version": version(root),
                                     "description": "Functional Test Designer as a Claude Code plugin"}]},
                       indent=2) + "\n").encode("utf-8")


def write_tree(destination: Path, entries: dict[str, bytes]) -> Path:
    if destination.exists() and any(destination.iterdir()):
        raise DistError(f"{destination} is not empty; choose a new folder")
    for name, data in entries.items():
        target = destination / name
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(data)
    return destination


def build_plugin(output: Path, root: Path = SKILL_ROOT) -> dict[str, Any]:
    """A marketplace folder holding the plugin, ready for `/plugin marketplace add <folder>`, and
    the same tree as a reproducible zip."""
    entries = plugin_entries(root)
    tree = {".claude-plugin/marketplace.json": marketplace(root),
            **{f"plugins/{PLUGIN}/{name}": data for name, data in entries.items()}}
    folder = write_tree(Path(output) / f"{MARKETPLACE}", tree)
    path = write_zip(Path(output) / f"{NAME}-plugin-{version(root)}.zip", MARKETPLACE, tree)
    return {"kind": "plugin", "marketplace": str(folder), "archive": str(path), "plugin": PLUGIN,
            "install": [f"/plugin marketplace add {folder}", f"/plugin install {PLUGIN}@{MARKETPLACE}"],
            "files": len(tree), "bytes": sum(map(len, tree.values())), "archive_bytes": path.stat().st_size,
            "sha256": _digest(path.read_bytes())}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Build an optional, reproducible FTD distribution (writes local files only)")
    commands = parser.add_subparsers(dest="command", required=True)
    runtime = commands.add_parser("runtime", help="skill, runtime and wrappers without docs, history or tests")
    runtime.add_argument("--output", type=Path, required=True, help="folder for the archive")
    plugin = commands.add_parser("plugin", help="optional Claude Code plugin `ftd` and a local marketplace for it")
    plugin.add_argument("--output", type=Path, required=True, help="folder for the marketplace and the archive")
    args = parser.parse_args(argv)
    try:
        result = (build_runtime if args.command == "runtime" else build_plugin)(args.output)
    except DistError as error:
        print(f"build_dist: {error}", file=sys.stderr)
        return 1
    print(json.dumps(result, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
