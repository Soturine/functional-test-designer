#!/usr/bin/env python3
"""Read-only environment check for an FTD installation (DGF-01, DGF-05).

It reports what the agent's `python` actually resolves to and whether FTD can run there:
interpreter path and version (3.11+), whether packages are isolated in a virtual environment, a
Windows Store alias instead of a real interpreter, the required and optional packages with their
versions, a skill path with spaces or non-ASCII characters, and whether a project's `/ftd-*`
command wrappers are missing or differ from the copies this skill ships. It never installs,
upgrades, removes or copies anything, and never touches a global interpreter: the suggested
commands are printed for a person to run.
"""
from __future__ import annotations

import argparse
import hashlib
import importlib.metadata
import importlib.util
import json
import sys
from pathlib import Path
from typing import Any

SKILL_ROOT = Path(__file__).resolve().parent.parent
MINIMUM = (3, 11)
REQUIRED = {"jsonschema": "jsonschema", "yaml": "PyYAML"}
OPTIONAL = {"pypdf": "pypdf"}
WRAPPER_FOLDERS = (".claude/commands", ".cursor/commands")


def _version(distribution: str) -> str | None:
    try:
        return importlib.metadata.version(distribution)
    except importlib.metadata.PackageNotFoundError:
        return None


def _packages(modules: dict[str, str]) -> dict[str, dict[str, Any]]:
    return {dist: {"importable": importlib.util.find_spec(module) is not None, "version": _version(dist)}
            for module, dist in modules.items()}


def _digest(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def wrappers(project: Path) -> dict[str, dict[str, list[str]]]:
    """Each shipped wrapper folder compared with the project's copy: missing, differing, matching."""
    report = {}
    for folder in WRAPPER_FOLDERS:
        shipped = sorted((SKILL_ROOT / folder).glob("ftd-*.md"))
        if not shipped:
            continue
        state: dict[str, list[str]] = {"missing": [], "differs": [], "matches": []}
        for source in shipped:
            target = project / folder / source.name
            key = "missing" if not target.is_file() else "matches" if _digest(target) == _digest(source) else "differs"
            state[key].append(source.name)
        report[folder] = state
    return report


def check(project: Path | None = None) -> dict[str, Any]:
    executable = Path(sys.executable)
    isolated = sys.prefix != sys.base_prefix
    findings: list[dict[str, str]] = []

    def add(level: str, code: str, detail: str) -> None:
        findings.append({"level": level, "code": code, "detail": detail})

    if sys.version_info[:2] < MINIMUM:
        add("ERROR", "PYTHON_TOO_OLD", f"FTD needs Python {MINIMUM[0]}.{MINIMUM[1]}+; this is {sys.version.split()[0]}")
    if "windowsapps" in str(executable).casefold():
        add("WARNING", "STORE_ALIAS", "the interpreter lives under WindowsApps (a Microsoft Store install or alias); "
                                      "prefer an interpreter from python.org or the `py` launcher in a virtual environment")
    if not isolated:
        add("WARNING", "NOT_ISOLATED", "packages would be installed for this whole interpreter; use a virtual environment")
    required = _packages(REQUIRED)
    for name, item in required.items():
        if not item["importable"]:
            add("ERROR", "MISSING_PACKAGE", f"{name} is not importable here; install requirements.txt in this environment")
    root = str(SKILL_ROOT)
    if " " in root:
        add("INFO", "PATH_HAS_SPACES", "the skill path has spaces: quote it in every command")
    if not root.isascii():
        add("INFO", "PATH_NOT_ASCII", "the skill path has non-ASCII characters: run Python with UTF-8 (`-X utf8`) "
                                      "if a console shows garbled names")
    copies = wrappers(project) if project else {}
    for folder, state in copies.items():
        if state["missing"] or state["differs"]:
            add("WARNING", "WRAPPERS_OUT_OF_DATE", f"{folder}: missing {state['missing']}, differs {state['differs']}; "
                                                   "copy them again from the skill")
    venv = ".venv-ftd"
    suggestions = {
        "windows_powershell": [f"py -3.11 -m venv {venv}",
                               f".\\{venv}\\Scripts\\python -m pip install -r \"{SKILL_ROOT / 'requirements.txt'}\"",
                               f".\\{venv}\\Scripts\\python \"{SKILL_ROOT / 'scripts' / 'doctor.py'}\""],
        "unix_shell": [f"python3.11 -m venv {venv}",
                       f"./{venv}/bin/python -m pip install -r '{SKILL_ROOT / 'requirements.txt'}'",
                       f"./{venv}/bin/python '{SKILL_ROOT / 'scripts' / 'doctor.py'}'"],
    }
    return {
        "status": "ERROR" if any(f["level"] == "ERROR" for f in findings) else "OK",
        "interpreter": {"executable": str(executable), "version": sys.version.split()[0],
                        "implementation": sys.implementation.name, "isolated": isolated, "prefix": sys.prefix},
        "skill_root": root, "required": required, "optional": _packages(OPTIONAL),
        "wrappers": copies, "findings": findings,
        "suggested_commands": suggestions, "changes_made": 0,
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Read-only FTD environment check (never installs anything)")
    parser.add_argument("--project", type=Path, help="a project whose /ftd-* command wrappers should be compared")
    args = parser.parse_args(argv)
    report = check(args.project.resolve() if args.project else None)
    print(json.dumps(report, indent=2, ensure_ascii=False))
    return 1 if report["status"] == "ERROR" else 0


if __name__ == "__main__":
    raise SystemExit(main())
