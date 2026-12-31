#!/usr/bin/env python3
"""Selected-source handling: scope lock, one record per physical source, text reading,
authority identifier/title index, static Test Asset discovery and evidence references.

Scope rules: a selected file authorizes only that file; a selected directory is
recursive only below itself; nothing outside the selection is followed or read.
"""

from __future__ import annotations

import ast
import glob
import json
import re
from pathlib import Path, PurePosixPath
from typing import Any, Iterable

from common import detect_language, file_digest, normalize, normalize_identifier, write_text_atomic


IGNORED_DIRECTORIES = {
    ".git", ".venv", "venv", "node_modules", "dist", "build", "coverage", "__pycache__",
    ".cache", ".ftd",
}
TEXT_EXTENSIONS = {
    ".md", ".txt", ".rst", ".py", ".js", ".ts", ".tsx", ".jsx", ".html", ".htm", ".json",
    ".yaml", ".yml", ".toml", ".ini", ".cfg", ".sql", ".xml", ".csv", ".feature", ".java",
    ".cs", ".go", ".rb", ".php", ".kt", ".swift", ".sh", ".css", ".scss", ".vue",
    ".log",  # PM-24: execution, migration and restoration logs are evidence like any text
}
BINARY_EXTENSIONS = {
    ".png", ".jpg", ".jpeg", ".gif", ".ico", ".webp", ".gz", ".zip", ".exe", ".dll", ".pyc",
    ".woff", ".woff2", ".ttf", ".mp4", ".mp3",
}
IMAGE_EXTENSIONS = {".png", ".jpg", ".jpeg", ".gif", ".webp"}
# Office/OpenDocument originals: the runtime extracts no text from them; a host that can open
# them natively reads them, otherwise the reader reports it (FAILED) or the user transcribes.
DOCUMENT_EXTENSIONS = {".docx", ".xlsx", ".pptx", ".odt", ".ods", ".odp", ".doc", ".xls", ".ppt"}
# Formats whose meaning can lie beyond any runtime text (layout, tables, figures, scans):
# they are always offered to a reader, who declares how it read them.
NATIVE_FORMATS = {"pdf", "image", "document"}
# Native-first: readers open the ORIGINAL with the host's own tools. Extracted text is the snapshot
# used to verify excerpt lines and the fallback when the host cannot open the format; it is never
# proof that a document was read completely.
NATIVE_READING = {
    "text": "open the original file; the snapshot text is identical",
    "pdf": "open the original PDF natively, page by page (figures, tables, layout, diagrams); "
           "the pypdf text layer, when present, only verifies excerpt lines",
    "image": "look at the original with native vision; record what it shows as visual_facts "
             "(and a transcription when it is functional authority)",
    "document": "open the original natively if the host can; if it cannot, report FAILED with the reason "
                "(the runtime extracts no text from this format)",
    "other": "open the original natively if the host can; otherwise report it",
}
EXTRACTED_LAYER = {
    "text": "decoded text, identical to the original",
    "pdf": "PDF text layer only: no layout, figures, drawn diagrams or scanned pages",
    "image": "none",
    "document": "none",
    "other": "none",
}
# What the runtime snapshot of a file is: the whole original, only a PDF text layer, a
# user-supplied transcription, or nothing at all.
SNAPSHOT_KINDS = ("FULL_TEXT", "TEXT_LAYER", "TRANSCRIPTION", "NONE")


# PM-24: a byte-order mark names the encoding; without one, UTF-8 and then Latin-1 (as before).
_BOMS = ((b"\xff\xfe\x00\x00", "utf-32", "UTF-32 text"), (b"\x00\x00\xfe\xff", "utf-32", "UTF-32 text"),
         (b"\xff\xfe", "utf-16", "UTF-16 text"), (b"\xfe\xff", "utf-16", "UTF-16 text"))


def _universal_newlines(text: str) -> str:
    return text.replace("\r\n", "\n").replace("\r", "\n")  # what Path.read_text always did


def decode_text(raw: bytes) -> tuple[str | None, str]:
    """(text, how it was decoded), or (None, why not). UTF-8 without a mark decodes exactly as it
    always did. NUL bytes without a mark are binary or UTF-16 without a mark: refused, never
    turned into Latin-1 text that would look read."""
    for mark, codec, label in _BOMS:
        if raw.startswith(mark):
            try:
                return _universal_newlines(raw.decode(codec)), label
            except UnicodeDecodeError:
                return None, f"{label} with an invalid byte sequence: not decoded"
    try:
        return _universal_newlines(raw.decode("utf-8")), "UTF-8 text"
    except UnicodeDecodeError:
        pass
    if b"\x00" in raw:
        return None, "NUL bytes without a byte-order mark (binary, or UTF-16 without a mark): not decoded"
    return _universal_newlines(raw.decode("latin-1")), "Latin-1 text"


def source_format(path: Path | str) -> str:
    suffix = Path(path).suffix.casefold()
    if suffix == ".pdf":
        return "pdf"
    if suffix in IMAGE_EXTENSIONS:
        return "image"
    if suffix in DOCUMENT_EXTENSIONS:
        return "document"
    if suffix in TEXT_EXTENSIONS or not suffix:
        return "text"
    return "other"


def snapshot_kind(fmt: str, status: str) -> str:
    if status == "TRANSCRIBED":
        return "TRANSCRIPTION"
    if status == "READ":
        return "TEXT_LAYER" if fmt == "pdf" else "FULL_TEXT"
    return "NONE"


ROLES = {
    "FUNCTIONAL_AUTHORITY": "NORMATIVE",
    "IMPLEMENTATION_EVIDENCE": "IMPLEMENTATION",
    "TECHNICAL_CONTEXT": "SUPPORTING",
    "TEST_ASSET": "QA_ASSET",
}
IDENTIFIER_KINDS = (
    (("RNF", "NFR"), "NON_FUNCTIONAL"),
    (("RF", "FR", "REQ", "UR", "US"), "FUNCTIONAL_REQUIREMENT"),
    (("RN", "BR", "RB"), "BUSINESS_RULE"),
    (("CU", "UC"), "USE_CASE"),
    (("FA", "AF"), "ALTERNATIVE_FLOW"),
    (("FE", "EF", "EX"), "EXCEPTION_FLOW"),
    (("CA", "AC"), "ACCEPTANCE_CRITERION"),
)
DEFAULT_IDENTIFIER = r"[A-Z]{2,5}[-_]?\d{1,4}(?:\.\d+)*"
# Names of published standards with the shape of an identifier. `6. SHA-256 of each file` is an item of
# a list, not a requirement. Only exact names: `SHA-12` may be somebody's requirement.
_STANDARD_NAME = re.compile(
    r"(?:SHA-?(?:1|224|256|384|512)|UTF-?(?:7|8|16|32)|AES-?(?:128|192|256)|ISO-?(?:8601|9001|27001))", re.IGNORECASE)
_DEFINITION_PREFIX = r"^\s*(?:[#>*\-•●▪◦·]+\s*)?(?:\d+(?:\.\d+)*\.?\s+)?"
# A full stop closes the identifier only before a space or closing emphasis (`RF-01. Title`,
# `**RF-01.** Title`), so `RF-01.1` stays one identifier.
_TITLE_SEPARATOR = r"\s*(?:[-–—:|)]\s*|\.(?=\s|\*\*)\s*|\s+)"
# One capital letter and a number (`R1`, `F12`): too common to index by default, enough to suggest.
_SHORT_IDENTIFIER = r"[A-Z]\d{1,3}(?:\.\d+)*"
# `### Requirement: Session expiry` (OpenSpec) states a requirement by its name, without a code. A
# change folder groups them under `## REMOVED Requirements` and the like.
_NAMED_REQUIREMENT = re.compile(r"^#{2,6}\s+(?:requirement|requisito)\s*:\s*(?P<title>\S.*?)\s*#*$", re.IGNORECASE)
_CHANGE_SECTION = re.compile(r"^#{1,5}\s+(?P<change>ADDED|MODIFIED|REMOVED|RENAMED)\s+Requirements\b")
_OPEN_MARKER = re.compile(r"\[NEEDS CLARIFICATION(?::\s*(?P<text>[^\]]*))?\]", re.IGNORECASE)
_STRUCTURAL_ITEM = re.compile(r"^\s*(?:[•●▪◦·*\-]\s+|\d{1,2}[.)]\s+\S)")


class ScopeError(ValueError):
    """A selection cannot be resolved safely and uniquely."""


# --- scope --------------------------------------------------------------------------

def _within(path: Path, parent: Path) -> bool:
    try:
        path.relative_to(parent)
        return True
    except ValueError:
        return False


def _ignored(path: Path, workspace: Path) -> bool:
    try:
        parts = path.relative_to(workspace).parts
    except ValueError:
        return False
    return any(part in IGNORED_DIRECTORIES for part in parts)


def _safe(path: Path, boundary: Path, label: str) -> Path:
    resolved = path.resolve()
    if not _within(resolved, boundary):
        raise ScopeError(f"{label} escapes the allowed boundary: {path}")
    return resolved


def _expand(path: Path, workspace: Path, resolved: Path) -> list[Path]:
    """Resolved files under one checked selector match (`resolved` is `path` already resolved
    inside the boundary): each discovered path is resolved once and stays inside it."""
    if resolved.is_file():
        return [resolved]
    if not resolved.is_dir():
        return []
    files = []
    for candidate in path.rglob("*"):
        if _ignored(candidate, workspace) or not candidate.is_file():
            continue
        found = _safe(candidate, workspace, "discovered path")
        if not _within(found, resolved):
            raise ScopeError(f"discovered path escapes selected directory: {candidate}")
        files.append(found)
    return files


def resolve_selected_scope(workspace: Path, selectors: list[str]) -> dict[str, list[str]]:
    """Resolve file, directory, unique basename and explicit-glob selectors inside workspace."""
    workspace = Path(workspace).resolve()
    if not workspace.is_dir():
        raise ScopeError(f"workspace is not a directory: {workspace}")
    if not selectors:
        raise ScopeError("at least one explicit source selector is required")
    roots: list[Path] = []
    files: list[Path] = []
    for raw in selectors:
        selector = str(raw).strip()
        if not selector:
            raise ScopeError("source selectors cannot be empty")
        requested = Path(selector) if Path(selector).is_absolute() else workspace / selector
        if glob.has_magic(selector):
            if Path(selector).is_absolute():
                raise ScopeError("absolute glob selectors are not supported")
            prefix = selector.split("*", 1)[0].split("?", 1)[0].split("[", 1)[0]
            _safe(workspace / (prefix or "."), workspace, "glob selector")
            matches = [Path(value) for value in glob.glob(str(workspace / selector), recursive=True)]
            matches = [path for path in matches if not _ignored(path, workspace)]
        else:
            _safe(requested, workspace, "selected path")
            if requested.exists():
                matches = [requested]
            elif len(Path(selector).parts) == 1:
                matches = [
                    path for path in workspace.rglob(selector) if not _ignored(path, workspace)
                ]
                if len(matches) > 1:
                    options = ", ".join(sorted(path.relative_to(workspace).as_posix() for path in matches))
                    raise ScopeError(f"ambiguous source name {selector!r}; choose one of: {options}")
            else:
                matches = []
        if not matches:
            raise ScopeError(f"selected source was not found: {selector}")
        for match in matches:
            resolved = _safe(match, workspace, "selected path")
            roots.append(resolved)
            files.extend(_expand(match, workspace, resolved))
    unique_roots = sorted(set(roots), key=str)
    unique_files = sorted(set(files), key=str)
    return {
        "selected_scope_roots": [path.relative_to(workspace).as_posix() for path in unique_roots],
        "resolved_scope_paths": [path.relative_to(workspace).as_posix() for path in unique_files],
    }


def resolve_artifact_root(
    *, skill_root: Path, source_root: Path, artifact_root: Path | None,
    allow_source_root: bool = False,
) -> Path:
    """Require an explicit destination that is neither the skill root nor the source root."""
    if artifact_root is None:
        raise ScopeError("artifact root is ambiguous; obtain an explicit user path before writing")
    resolved = Path(artifact_root).resolve()
    if resolved == Path(skill_root).resolve():
        raise ScopeError("artifact root must not be the skill root")
    if resolved == Path(source_root).resolve() and not allow_source_root:
        raise ScopeError(
            "artifact root must not be the source root unless the user explicitly requests it"
        )
    return resolved


def selector_ownership(workspace: Path, sources: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Each user-declared selector with the physical files it owns. One physical file has
    exactly one owner: when selectors overlap, the most specific (deepest) root wins, then
    the first declared; a file is never owned — or read — twice."""
    workspace = Path(workspace).resolve()
    declared = []
    for order, item in enumerate(sources):
        selector = str(item.get("path", "")).strip()
        scope = resolve_selected_scope(workspace, [selector])
        depth = max((len(Path(root).parts) for root in scope["selected_scope_roots"]), default=0)
        declared.append({"order": order, "path": selector, "role": str(item.get("role", "")).strip().upper(),
                         "depth": depth, "candidates": scope["resolved_scope_paths"]})
    owner: dict[str, dict[str, Any]] = {}
    for entry in sorted(declared, key=lambda e: (-e["depth"], e["order"])):
        for path in entry["candidates"]:
            owner.setdefault(path, entry)
    return [{"path": e["path"], "role": e["role"], "order": e["order"],
             "files": sorted(p for p, o in owner.items() if o is e)} for e in declared]


def assign_roles(workspace: Path, sources: list[dict[str, Any]]) -> dict[str, Any]:
    """Resolve each role-tagged selector; one physical file keeps exactly one role."""
    if not sources:
        raise ScopeError("at least one selected source with an explicit role is required")
    roles: dict[str, str] = {}
    scope_roots: set[str] = set()
    for item in sources:
        selector = str(item.get("path", "")).strip()
        role = str(item.get("role", "")).strip().upper()
        if role not in ROLES:
            raise ScopeError(f"selected source {selector or '<missing>'} requires a role in {sorted(ROLES)}")
        resolved = resolve_selected_scope(workspace, [selector])
        scope_roots.update(resolved["selected_scope_roots"])
        for path in resolved["resolved_scope_paths"]:
            if roles.get(path, role) != role:
                raise ScopeError(f"{path} was selected with two roles: {roles[path]} and {role}")
            roles[path] = role
    # The union of the per-selector resolutions, in resolve_selected_scope's own order.
    base = Path(workspace).resolve()
    scope = {"selected_scope_roots": sorted(scope_roots, key=lambda rel: str(base / rel)),
             "resolved_scope_paths": sorted(roles, key=lambda rel: str(base / rel))}
    if not any(role == "FUNCTIONAL_AUTHORITY" for role in roles.values()):
        raise ScopeError("at least one selected source must be FUNCTIONAL_AUTHORITY")
    return {**scope, "roles": roles}


# --- reading ------------------------------------------------------------------------

def _read(path: Path) -> tuple[str | None, str, str, dict[str, Any]]:
    """Return (text, status, reason, meta) without executing or importing anything."""
    suffix = path.suffix.casefold()
    if suffix in BINARY_EXTENSIONS:
        return None, "METADATA_ONLY", "binary media is not text evidence", {}
    if suffix == ".pdf":
        try:
            from pypdf import PdfReader  # optional dependency
        except ImportError:
            return None, "NEEDS_TRANSCRIPTION", "pypdf is not installed: no text layer was extracted", {}
        try:
            reader = PdfReader(str(path))
            pages = len(reader.pages)
            text = "\n".join((page.extract_text() or "") for page in reader.pages)
        except Exception as exc:  # malformed PDFs must be reported, not guessed
            return None, "FAILED", f"PDF text extraction failed: {type(exc).__name__}", {}
        if not text.strip():
            return None, "NEEDS_TRANSCRIPTION", "PDF has no extractable text layer", {"page_count": pages}
        return (text, "READ", "PDF text layer extracted with pypdf (excerpt verification and fallback)",
                {"page_count": pages})
    if suffix in TEXT_EXTENSIONS or not suffix:
        try:
            raw = path.read_bytes()
        except OSError as exc:
            return None, "FAILED", f"read failed: {type(exc).__name__}", {}
        text, how = decode_text(raw)
        if text is None:
            return None, "FAILED", how, {}
        return text, "READ", how, {}
    return None, "UNSUPPORTED", f"unsupported format {suffix}", {}


def read_text(path: Path) -> tuple[str | None, str, str]:
    """Return (text, status, reason) without executing or importing anything."""
    text, status, reason, _ = _read(path)
    return text, status, reason


def _extract(path: Path, digest: str, text_cache: Path | None) -> tuple[str | None, str, str, dict[str, Any]]:
    """Text extraction keyed by content digest: an unchanged source (e.g. a large PDF)
    is never re-extracted for a new run; a changed one always is."""
    cached = text_cache / f"{digest}.json" if text_cache else None
    if cached and cached.is_file():
        entry = json.loads(cached.read_text(encoding="utf-8"))
        return entry["text"], entry["status"], entry["reason"], entry.get("meta") or {}
    text, status, reason, meta = _read(path)
    if cached and status == "READ":
        # shared by every run of the root: never leave half an entry for the next run to read
        write_text_atomic(cached, json.dumps({"text": text, "status": status, "reason": reason, "meta": meta}))
    return text, status, reason, meta


def build_source_records(
    workspace: Path, roles: dict[str, str], transcriptions: dict[str, Path] | None = None,
    text_cache: Path | None = None,
) -> tuple[list[dict[str, Any]], dict[str, str]]:
    """One record per physical source plus the readable text of every source.

    A transcription supplied for a source the runtime cannot read is recorded as such;
    it never replaces a source the runtime could read itself.
    """
    transcriptions = transcriptions or {}
    records: list[dict[str, Any]] = []
    texts: dict[str, str] = {}
    for relative, role in sorted(roles.items()):
        path = (Path(workspace) / relative).resolve()
        digest = file_digest(path)
        text, status, reason, meta = _extract(path, digest, text_cache)
        fmt = source_format(path)
        record: dict[str, Any] = {
            "path": relative, "role": role, "authority": ROLES[role], "status": status,
            "reason": reason, "content_digest": digest,
            "size_bytes": path.stat().st_size,
            "format": fmt, "native_reading": NATIVE_READING[fmt], "extracted_layer": EXTRACTED_LAYER[fmt],
        }
        if meta.get("page_count"):
            record["page_count"] = int(meta["page_count"])
        if text is None and relative in transcriptions:
            transcript = Path(transcriptions[relative])
            text = transcript.read_text(encoding="utf-8")
            record.update({
                "status": "TRANSCRIBED", "reason": "model-supplied transcription of unreadable source",
                "transcription_digest": file_digest(transcript),
            })
        if text is not None:
            texts[relative] = text
        record["snapshot"] = snapshot_kind(fmt, record["status"])
        records.append(record)
    unused = sorted(set(transcriptions) - set(roles))
    if unused:
        raise ScopeError("transcriptions reference unselected sources: " + ", ".join(unused))
    # Authority the runtime cannot extract is not rejected when its format is one a host reader
    # can open natively (PDF, image, office document): the reading stage must then account for
    # it and transcribe it before Design (reading.py). Anything else still needs a transcription.
    authority_unreadable = [
        item["path"] for item in records
        if item["role"] == "FUNCTIONAL_AUTHORITY" and item["status"] in {"NEEDS_TRANSCRIPTION", "FAILED"}
        and item["format"] not in NATIVE_FORMATS
    ]
    if authority_unreadable:
        raise ScopeError(
            "Functional authority must be readable or transcribed before design: "
            + ", ".join(authority_unreadable)
        )
    if not any(item["role"] == "FUNCTIONAL_AUTHORITY" and (item["path"] in texts or item["format"] in NATIVE_FORMATS)
               for item in records):
        raise ScopeError("no selected Functional Authority source contains readable text or a natively readable original")
    return records, texts


# --- authority identifiers ----------------------------------------------------------

def identifier_kind(identifier: str) -> str:
    prefix = re.match(r"[A-Za-z]+", identifier)
    head = prefix.group(0).upper() if prefix else ""
    for prefixes, kind in IDENTIFIER_KINDS:
        if head in prefixes:
            return kind
    return "GENERIC"


def _clean_title(raw: str) -> str:
    title = raw.strip().strip("*_#").strip()
    head, colon, _ = title.partition(":")
    if colon and len(head.split()) <= 10:
        title = head
    return re.sub(r"\s+", " ", title).strip(" .;-–—")


def _table_definitions(lines: list[str], path: str, identifier: str) -> list[dict[str, Any]]:
    """Rows of a Markdown table whose first cell is one identifier (`| BR-1 | Rule |`).

    A row whose next cell is empty or starts with another identifier is a traceability matrix:
    it cites, it does not define. A column that classifies the rows (`| BR-1 | P1 | Rule |`) is
    not the title: the title is the first cell after it.
    """
    exact, cites = re.compile(identifier), re.compile(rf"(?:{identifier})(?!\w)")
    tables: list[list[tuple[int, list[str]]]] = [[]]
    for number, line in enumerate(lines):
        if not line.lstrip().startswith("|"):
            if tables[-1]:
                tables.append([])
            continue
        cells = [cell.strip() for cell in re.split(r"(?<!\\)\|", line.strip().strip("|"))]
        if len(cells) > 1 and exact.fullmatch(cells[0].strip("*`_ ")):
            tables[-1].append((number, cells))
    rows = []
    for table in tables:
        for number, cells in table:
            title = next((cell for column, cell in enumerate(cells[1:], 1) if not _classifies(table, column)), cells[1])
            if not re.match(r"[*`_ ]*[^\W\d_]", title) or any(cites.match(cell.lstrip("*`_ ")) for cell in (cells[1], title)):
                continue
            raw_id = cells[0].strip("*`_ ")
            sentences = sum(len(part.split()) >= 6 for cell in cells[1:] for part in re.split(r"(?<=[.;!?])\s+", cell))
            rows.append({
                "identifier": raw_id, "kind": identifier_kind(raw_id), "title": _clean_title(title),
                "source": path, "line": number + 1, "excerpt": lines[number].strip()[:1200],
                "structural_items": sentences, "_table": True,
            })
    return rows


def _classifies(table: list[tuple[int, list[str]]], column: int) -> bool:
    """Whether a column labels the rows (priority, status) instead of naming them.

    Every cell is a single word, and either one repeats or all are short codes such as `P1`.
    """
    values = [cells[column].strip("*`_ ") for _, cells in table if column < len(cells)]
    if not all(re.fullmatch(r"[^\W\d_]\w*", value) for value in values):
        return False
    return len(set(values)) < len(values) or all(re.fullmatch(r"[A-Z]{1,2}\d", value) for value in values)


def extract_identifiers(text: str, path: str, pattern: str | None = None) -> list[dict[str, Any]]:
    """Index identifier definitions (`REQ-12 - Title`) with official titles and excerpts."""
    return [{key: value for key, value in entry.items() if key != "_table"}
            for entry in _definitions(text, path, pattern)]


def _heading_levels(lines: list[str]) -> list[int]:
    """The Markdown heading level of each line (0: not a heading); fenced code has none."""
    levels, fenced = [], False
    for line in lines:
        if re.match(r"\s*(```|~~~)", line):
            fenced = not fenced
        heading = None if fenced else re.match(r"(#{1,6})\s", line)
        levels.append(len(heading[1]) if heading else 0)
    return levels


def _section_end(levels: list[int], number: int, limit: int) -> int:
    """Where the section holding line `number` ends: the next heading of its level or above."""
    level = next((levels[index] for index in range(number, -1, -1) if levels[index]), 0)
    return next((index for index in range(number + 1, limit) if 0 < levels[index] <= level), limit)


def _standard_names(identifiers: list[str]) -> set[str]:
    """The names of standards among them, unless the source numbers its own rules with that prefix."""
    def prefix(identifier: str) -> str:
        return re.match(r"[A-Za-z]+", identifier)[0].upper()

    standards = {i for i in identifiers if _STANDARD_NAME.fullmatch(i)}
    own = {prefix(i) for i in identifiers if i not in standards}
    return {i for i in standards if prefix(i) not in own}


def _definitions(text: str, path: str, pattern: str | None) -> list[dict[str, Any]]:
    """The definitions of one source; `_table` marks those found only in a table row.

    Only a line that starts with the identifier followed by a title is a definition; an
    identifier merely mentioned inside prose (`... (REQ-4)`) is a reference, not a unit. A table
    row defines an identifier only when no such line does.
    """
    identifier = pattern or DEFAULT_IDENTIFIER
    # Emphasis around the identifier is markup, not part of it (`- **FR-001**: System MUST ...`,
    # the Spec Kit form, or `**FR-001:** ...`).
    definition = re.compile(
        _DEFINITION_PREFIX + rf"(?:\*\*)?(?P<id>{identifier})(?![\w.]*\w)(?:\*\*)?" + _TITLE_SEPARATOR
        + r"(?:\*\*)?\s*(?P<title>[^\W\d_][^\n]{1,200})$"
    )
    lines = text.splitlines()
    starts: list[tuple[int, str, str]] = []
    for number, line in enumerate(lines):
        match = definition.match(line)
        if match and not re.match(r"^[,;]", match.group("title")):
            starts.append((number, match.group("id"), _clean_title(match.group("title"))))
    rows = _table_definitions(lines, path, identifier)
    if not pattern:
        standards = _standard_names([raw_id for _, raw_id, _ in starts] + [row["identifier"] for row in rows])
        starts = [start for start in starts if start[1] not in standards]
        rows = [row for row in rows if row["identifier"] not in standards]
    by_key: dict[str, list[dict[str, Any]]] = {}
    levels = _heading_levels(lines)
    for position, (number, raw_id, title) in enumerate(starts):
        end = starts[position + 1][0] if position + 1 < len(starts) else min(len(lines), number + 40)
        end = _section_end(levels, number, end)  # the next section's text is not this requirement's
        body = " ".join(value.strip() for value in lines[number:end] if value.strip())
        # A definition packed between other definitions (a table of contents) names the
        # title; the occurrence that stands alone carries the content.
        neighbours = [
            starts[index][0] for index in (position - 1, position + 1) if 0 <= index < len(starts)
        ]
        listing = any(
            not any(value.strip() for value in lines[min(other, number) + 1:max(other, number)])
            for other in neighbours
        )
        # Bullets and numbered items inside a definition are structural units the
        # design must reconcile; they are counted, never interpreted.
        items = sum(bool(_STRUCTURAL_ITEM.match(value)) for value in lines[number + 1:end])
        prose = " ".join(value.strip() for value in lines[number + 1:end] if value.strip())
        sentences = sum(len(part.split()) >= 6 for part in re.split(r"(?<=[.;!?])\s+", prose))
        items = max(items, sentences)
        by_key.setdefault(normalize_identifier(raw_id), []).append({
            "identifier": raw_id, "kind": identifier_kind(raw_id), "title": title,
            "source": path, "line": number + 1, "excerpt": body[:1200], "structural_items": items,
            "_listing": listing,
        })
    chosen = []
    for occurrences in by_key.values():
        entry = next((item for item in occurrences if not item["_listing"]), occurrences[0])
        entry["title"] = entry["title"] or occurrences[0]["title"]
        chosen.append({key: value for key, value in entry.items() if key != "_listing"})
    defined = set(by_key)
    for entry in rows:
        key = normalize_identifier(entry["identifier"])
        if key not in defined:
            defined.add(key)
            chosen.append(entry)
    return sorted(chosen, key=lambda item: (item["source"], item["line"]))


def index_authority(
    records: list[dict[str, Any]], texts: dict[str, str], pattern: str | None = None,
) -> list[dict[str, Any]]:
    """Identifiers defined in functional authority, one entry per definition.

    Portfolios restart numbering per document (every Spec Kit feature has its own FR-001), so
    an identifier defined in more than one authority source is not one requirement: each
    definition is kept, source-qualified (`001-checkout/FR-001`), with `local_identifier`
    holding the text the source prints. An identifier defined once keeps its plain form.

    A table row whose identifier another source defines outside a table may summarize that rule or
    be a rule of its own; the text cannot always tell, so it is never dropped on a guess. It keeps
    its place, qualified and marked `identity: TABLE_ROW_REPEATS_IDENTIFIER`, and the design agent
    covers it or disposes of it with a reason. Only a row that repeats the same title in a source
    that names the defining one is taken as its summary.
    """
    found: list[dict[str, Any]] = []
    for record in records:
        if record["role"] != "FUNCTIONAL_AUTHORITY" or record["path"] not in texts:
            continue
        found.extend(_definitions(texts[record["path"]], record["path"], pattern))
    outside: dict[str, list[dict[str, Any]]] = {}
    for entry in found:
        if not entry.get("_table"):
            outside.setdefault(normalize_identifier(entry["identifier"]), []).append(entry)
    certain, doubtful = [], []
    for entry in found:
        elsewhere = outside.get(normalize_identifier(entry["identifier"]), []) if entry.pop("_table", False) else []
        if not elsewhere:
            certain.append(entry)
        elif not any(_summarizes(entry, other, texts[entry["source"]]) for other in elsewhere):
            doubtful.append(entry)
    owners: dict[str, set[str]] = {}
    for entry in certain:
        owners.setdefault(normalize_identifier(entry["identifier"]), set()).add(entry["source"])
    repeated = {key for key, paths in owners.items() if len(paths) > 1}
    doubts = {id(entry) for entry in doubtful}
    involved = repeated | {normalize_identifier(entry["identifier"]) for entry in doubtful}
    qualifiers = source_qualifiers(sorted({e["source"] for e in [*certain, *doubtful]
                                           if normalize_identifier(e["identifier"]) in involved}))
    entries: dict[str, dict[str, Any]] = {}
    for entry in sorted([*certain, *doubtful], key=lambda e: (e["source"], e["line"])):
        doubt = id(entry) in doubts
        if doubt or normalize_identifier(entry["identifier"]) in repeated:
            entry = {**entry, "identifier": f"{qualifiers[entry['source']]}/{entry['identifier']}",
                     "local_identifier": entry["identifier"],
                     **({"identity": "TABLE_ROW_REPEATS_IDENTIFIER"} if doubt else {})}
        entries.setdefault(normalize_identifier(entry["identifier"]), entry)
    return list(entries.values())


def _summarizes(row: dict[str, Any], definition: dict[str, Any], text: str) -> bool:
    """The row repeats the definition's title and its source names the defining file."""
    path = definition["source"].replace("\\", "/")
    return titles_match(row["title"], definition["title"]) and (path in text or path.rpartition("/")[2] in text)


def _named_requirements(text: str) -> list[dict[str, Any]]:
    """Requirements a source states by name instead of by code, with the change its section declares."""
    lines = text.splitlines()
    levels = _heading_levels(lines)
    found, change, depth = [], None, 0
    for number, line in enumerate(lines):
        if not levels[number]:
            continue
        section = _CHANGE_SECTION.match(line)
        if section or levels[number] <= depth:
            change, depth = (section["change"], levels[number]) if section else (None, 0)
        if named := _NAMED_REQUIREMENT.match(line):
            found.append({"title": named["title"], "line": number + 1, **({"change": change} if change else {})})
    return found


def authority_diagnostics(
    records: list[dict[str, Any]], texts: dict[str, str], index: list[dict[str, Any]], pattern: str | None = None,
) -> dict[str, Any]:
    """What the index could not settle, so an incomplete denominator is never read as full coverage.

    Empty when every authority source indexed identifiers and nothing is in doubt. It reports facts
    (no identifier, one cited but never defined, one repeated, a requirement stated by name only, a
    gap the author marked) and never infers a requirement.
    """
    authority = [r for r in records if r["role"] == "FUNCTIONAL_AUTHORITY"]
    counts: dict[str, int] = {}
    defined: dict[str, list[str]] = {}
    for entry in index:
        counts[entry["source"]] = counts.get(entry["source"], 0) + 1
        defined.setdefault(normalize_identifier(entry.get("local_identifier") or entry["identifier"]), []).append(
            entry["identifier"])
    mention = re.compile(rf"(?<![\w.-])(?:{pattern or DEFAULT_IDENTIFIER})(?![\w.]*\w)")
    cited: list[dict[str, Any]] = []
    markers: list[dict[str, Any]] = []
    states = []
    for record in authority:
        path = record["path"]
        named: dict[str, dict[str, Any]] = {}
        for number, line in enumerate(texts.get(path, "").splitlines(), 1):
            for match in mention.finditer(line):
                key = normalize_identifier(match.group(0))
                # `UTF-8` and `ISO-9001` look like identifiers; without a known kind or an explicit
                # pattern they are not reported.
                if key not in defined and (pattern or identifier_kind(match.group(0)) != "GENERIC"):
                    named.setdefault(key, {"identifier": match.group(0), "source": path, "line": number})
        cited.extend(named.values())
        markers += [{"source": path, "line": number, "text": (m["text"] or "").strip()}
                    for number, line in enumerate(texts.get(path, "").splitlines(), 1) for m in _OPEN_MARKER.finditer(line)]
        if path not in texts:
            state = "NO_TEXT_YET"
        elif counts.get(path):
            state = "INDEXED"
        else:
            state = "IDENTIFIERS_NOT_RECOGNIZED" if named else "NO_IDENTIFIERS"
        entry = {"source": path, "state": state, "indexed": counts.get(path, 0)}
        indexed_lines = {e["line"] for e in index if e["source"] == path}
        if by_name := [r for r in _named_requirements(texts.get(path, "")) if r["line"] not in indexed_lines]:
            entry["named_requirements"] = by_name
        if state == "NO_IDENTIFIERS" and not pattern:
            short = [e["identifier"] for e in extract_identifiers(texts[path], path, _SHORT_IDENTIFIER)]
            if len(short) >= 3:
                entry["possible_identifiers"] = {"examples": short[:5], "id_pattern": _SHORT_IDENTIFIER}
        states.append(entry)
    doubts = [{"identifier": e["identifier"], "source": e["source"], "line": e["line"],
               "also_defined_as": [v for v in defined[normalize_identifier(e["local_identifier"])] if v != e["identifier"]]}
              for e in index if e.get("identity")]
    pending = [entry for entry in states if entry["state"] != "INDEXED" or entry.get("named_requirements")]
    if not (pending or cited or doubts or markers):
        return {}
    note = ("Identifier coverage counts only what was indexed. Read every source listed here and give each of its "
            "obligations a requirement with source_refs, or a Question.")
    if not index:
        note = "Zero identifiers were indexed: identifier coverage proves nothing in this run. " + note
    if any("possible_identifiers" in entry for entry in pending):
        note += (" Where possible_identifiers are requirement codes, start again with that id_pattern "
                 "(normalized request, or --id-pattern) before designing.")
    if any("named_requirements" in entry for entry in pending):
        note += (" named_requirements are stated by name, without a code: account for each one by its line. One under "
                 "REMOVED is no longer required; it needs no positive test.")
    if markers:
        note += (" Each entry of open_markers is a gap the author left open: it becomes a Question, never an "
                 "assumed answer.")
    return {"indexed": len(index), "sources": pending, "cited_not_defined": cited, "identity_to_confirm": doubts,
            **({"open_markers": markers} if markers else {}), "note": note}


def source_qualifiers(paths: list[str]) -> dict[str, str]:
    """The shortest path part that tells sources apart: `specs/001-a/spec.md` -> `001-a`."""
    parts = {path: PurePosixPath(path.replace("\\", "/")).with_suffix("").parts for path in paths}
    if len(paths) < 2:
        return {path: "/".join(value) for path, value in parts.items()}
    lead = 0
    while all(len(p) > lead + 1 for p in parts.values()) and len({p[lead] for p in parts.values()}) == 1:
        lead += 1
    trail = 0
    while (all(len(p) > lead + trail + 1 for p in parts.values())
           and len({p[-1 - trail] for p in parts.values()}) == 1):
        trail += 1
    qualified = {path: "/".join(value[lead:len(value) - trail]) for path, value in parts.items()}
    if len(set(qualified.values())) < len(qualified):  # never merge two sources under one name
        qualified = {path: "/".join(value) for path, value in parts.items()}
    return qualified


def infer_locale(explicit: str | None, authority_texts: Iterable[str], request_text: str = "") -> dict[str, str]:
    """Explicit language wins; then Functional Authority; then the user's request."""
    names = {"pt": "pt-BR", "en": "en", "es": "es"}
    if explicit:
        return {"output_locale": explicit, "locale_source": "EXPLICIT"}
    votes: dict[str, int] = {}
    for text in authority_texts:
        for paragraph in re.split(r"\n\s*\n|\n", text):
            language = detect_language(paragraph)
            if language:
                votes[language] = votes.get(language, 0) + 1
    if votes:
        best = max(votes.items(), key=lambda item: item[1])
        total = sum(votes.values())
        if best[1] / total >= 0.6:
            return {"output_locale": names[best[0]], "locale_source": "FUNCTIONAL_AUTHORITY"}
    language = detect_language(request_text)
    if language:
        return {"output_locale": names[language], "locale_source": "USER_REQUEST"}
    return {"output_locale": "en", "locale_source": "FALLBACK_AMBIGUOUS"}


# --- test assets --------------------------------------------------------------------

_TEST_NAME = re.compile(r"^test[_A-Z0-9]", re.IGNORECASE)
_JS_TEST = re.compile(r"""\b(?:it|test)\s*\(\s*(['"`])(?P<name>.+?)\1""")
_RUBY_TEST = re.compile(r"""^\s*(?:it|scenario|specify)\s+(['"])(?P<name>.+?)\1""")
_GO_TEST = re.compile(r"^func\s+(?P<name>Test\w*)\s*\(")
_GHERKIN = re.compile(r"^\s*Scenario(?: Outline| Template)?:\s*(?P<name>\S.*?)\s*$")
_ANNOTATION = re.compile(r"^\s*(?:@(?:Test|ParameterizedTest|RepeatedTest|TestFactory)\b|\[(?:Test|Fact|Theory|TestMethod|TestCase)\b)")
_METHOD = re.compile(r"\b(?:fun|void|def|function|Task|async\s+Task)\s+(?P<name>\w+)\s*\(|\b(?P<bare>\w+)\s*\([^)]*\)\s*(?:\{|throws|=>)")
_PREFIXED_METHOD = re.compile(r"\bfunction\s+(?P<name>test\w+)\s*\(")
# Ecosystem naming conventions for test files, independent of any project vocabulary.
_TEST_FILE = re.compile(
    r"(?:^|/)test_[^/]+\.py$|_test\.(?:py|go)$|\.(?:test|spec)\.(?:[cm]?js|jsx|ts|tsx)$|"
    r"(?:Test|Tests|IT|Spec)\.(?:java|kt|cs|php|groovy|scala|swift)$|_spec\.rb$|\.feature$",
    re.IGNORECASE,
)
_TEST_DIRECTORY = re.compile(r"(?:^|/)(?:tests?|__tests__|specs?)/", re.IGNORECASE)
_CODE_EXTENSIONS = {".py", ".js", ".jsx", ".ts", ".tsx", ".mjs", ".cjs", ".go", ".java", ".kt", ".cs", ".php",
                    ".rb", ".feature", ".groovy", ".scala", ".swift"}


def is_test_file(path: str) -> bool:
    """A physical file that is an existing test by common ecosystem conventions (file
    name, or a code file below a conventional test directory). This is a facet of the
    file, never a role: it does not change the file's authority."""
    normalized = str(path).replace("\\", "/")
    if Path(normalized).suffix.lower() not in _CODE_EXTENSIONS:
        return False
    return bool(_TEST_FILE.search(normalized) or _TEST_DIRECTORY.search(normalized))


def discover_test_assets(text: str, source: str) -> list[dict[str, Any]]:
    """Statically list test behaviors; the inspected code is never imported or executed."""
    found: list[dict[str, Any]] = []

    def add(reference: str, line: int | None, docstring: str = "") -> None:
        found.append({"asset": f"{source}::{reference}", "source": source, "reference": reference,
                      "line": line, "docstring": docstring})

    suffix = Path(source).suffix.lower()
    if suffix == ".py":
        try:
            tree = ast.parse(text)
        except SyntaxError as exc:
            raise ScopeError(f"selected test asset {source} could not be parsed: {exc.msg}")

        def record(node: ast.AST, owner: str | None) -> None:
            name = getattr(node, "name")
            add(f"{owner}::{name}" if owner else name, getattr(node, "lineno", None),
                (ast.get_docstring(node) or "").strip()[:300])

        for node in tree.body:
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)) and _TEST_NAME.match(node.name):
                record(node, None)
            elif isinstance(node, ast.ClassDef):
                for child in node.body:
                    if isinstance(child, (ast.FunctionDef, ast.AsyncFunctionDef)) and _TEST_NAME.match(child.name):
                        record(child, node.name)
        return found
    lines = text.splitlines()
    annotated = False
    for number, line in enumerate(lines, 1):
        if suffix == ".go":
            match = _GO_TEST.search(line)
        elif suffix == ".feature":
            match = _GHERKIN.search(line)
        elif suffix == ".rb":
            match = _RUBY_TEST.search(line)
        elif suffix in {".java", ".kt", ".cs", ".php", ".groovy", ".scala", ".swift"}:
            annotation = _ANNOTATION.search(line)
            if annotation:
                annotated = True
                line = line[annotation.end():]
            method = _METHOD.search(line)
            match = None
            if method and (annotated or _TEST_NAME.match(method.group("name") or method.group("bare") or "")):
                name = method.group("name") or method.group("bare")
                add(name, number)
                annotated = False
            elif suffix == ".php":
                match = _PREFIXED_METHOD.search(line)
            if match is None:
                continue
        else:
            match = _JS_TEST.search(line)
        if match:
            add(match.group("name"), number)
    return found


def discover_all_test_assets(
    records: list[dict[str, Any]], texts: dict[str, str], warnings: list[str] | None = None,
) -> list[dict[str, Any]]:
    """Existing tests that challenge the suite: every file of an explicit TEST_ASSET
    selection, plus conventional test files found inside IMPLEMENTATION_EVIDENCE
    selections. The source keeps its role; `source_role` records it and existing tests
    are never authority. An implementation-side test file that cannot be parsed stays
    ordinary implementation evidence and is reported in `warnings`."""
    assets: list[dict[str, Any]] = []
    for record in records:
        if record["path"] not in texts:
            continue
        if record["role"] == "TEST_ASSET":
            found = discover_test_assets(texts[record["path"]], record["path"])
        elif record["role"] == "IMPLEMENTATION_EVIDENCE" and is_test_file(record["path"]):
            try:
                found = discover_test_assets(texts[record["path"]], record["path"])
            except ScopeError as exc:
                if warnings is not None:
                    warnings.append(f"TEST_ASSET_NOT_PARSED: {exc}")
                continue
        else:
            continue
        assets.extend({**item, "source_role": record["role"]} for item in found)
    return assets


# --- evidence references ------------------------------------------------------------

def walk_refs(value: Any) -> Iterable[dict[str, Any]]:
    if isinstance(value, dict):
        if "source" in value and "reference" in value:
            yield value
        for child in value.values():
            yield from walk_refs(child)
    elif isinstance(value, list):
        for child in value:
            yield from walk_refs(child)


def check_source_refs(
    workspace: Path, records: list[dict[str, Any]], texts: dict[str, str], documents: list[Any],
) -> tuple[list[str], int]:
    """Every evidence reference must point at a selected, existing source with valid lines."""
    known = {item["path"]: item for item in records}
    errors: list[str] = []
    checked = 0
    for document in documents:
        for ref in walk_refs(document):
            checked += 1
            source = str(ref.get("source", ""))
            if source not in known:
                errors.append(f"reference {source!r} is outside the selected scope")
                continue
            if not str(ref.get("reference", "")).strip():
                errors.append(f"reference to {source} has no locator")
            start, end = ref.get("line_start"), ref.get("line_end", ref.get("line_start"))
            if start is not None:
                total = len(texts.get(source, "").splitlines())
                if not (isinstance(start, int) and isinstance(end, int) and 1 <= start <= end <= total):
                    errors.append(f"reference {source}:{start}-{end} is not a valid line range")
    return sorted(set(errors)), checked


def identifier_mentioned(identifier: str, texts: Iterable[str]) -> bool:
    key = normalize_identifier(identifier)
    pattern = re.compile(r"[A-Za-z]{1,5}[-_ ]?\d{1,4}(?:\.\d+)*")
    for text in texts:
        if any(normalize_identifier(match.group(0)) == key for match in pattern.finditer(text)):
            return True
    return False


def titles_match(left: str, right: str) -> bool:
    return normalize(left) == normalize(right)
