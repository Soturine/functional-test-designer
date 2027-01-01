#!/usr/bin/env python3
"""Small shared helpers: JSON I/O, digests, text normalization, similarity and language."""

from __future__ import annotations

import hashlib
import json
import os
import re
import secrets
import time
import unicodedata
from datetime import datetime, timezone
from pathlib import Path
from typing import Any


SKILL_ROOT = Path(__file__).resolve().parents[1]
# The release comes from the single VERSION file. v2.3.0–v2.6.0 runtimes stamped a hard-coded
# "2.3.0"; those manifests stay verifiable because the stamp is provenance, never part of a digest.
VERSION = (SKILL_ROOT / "VERSION").read_text(encoding="utf-8").strip() if (SKILL_ROOT / "VERSION").is_file() else "unknown"
GENERATOR = f"functional-test-designer/{VERSION}"
PUBLIC_SCHEMA_VERSION = "2.2"      # public Test Case schema (schemas/test-case.schema.json)
INTERNAL_SCHEMA_VERSION = "2"      # canonical-suite.json internal layout
LEGACY_GENERATORS = ("functional-test-designer/2.3.0",)


def skill_commit() -> str | None:
    """The exact commit of the running skill when it runs from a git checkout; None for an
    installed copy without git metadata. Read-only, no network, never fails the run."""
    import subprocess
    try:
        result = subprocess.run(["git", "-C", str(SKILL_ROOT), "rev-parse", "HEAD"], capture_output=True,
                                text=True, timeout=5, check=False)
        dirty = subprocess.run(["git", "-C", str(SKILL_ROOT), "status", "--porcelain", "--untracked-files=no"],
                               capture_output=True, text=True, timeout=5, check=False)
    except (OSError, subprocess.SubprocessError):
        return None
    commit = result.stdout.strip()
    if result.returncode != 0 or not re.fullmatch(r"[0-9a-f]{40}", commit):
        return None
    return commit + ("+dirty" if dirty.returncode == 0 and dirty.stdout.strip() else "")


def provenance() -> dict[str, Any]:
    """Release, schema versions and exact skill commit, reported separately."""
    return {"release": VERSION, "generator": GENERATOR, "public_schema_version": PUBLIC_SCHEMA_VERSION,
            "internal_schema_version": INTERNAL_SCHEMA_VERSION, "skill_commit": skill_commit()}


def now() -> str:
    return datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")


def text(value: Any) -> str:
    """A field value as stripped text; None and empty become ''."""
    return str(value or "").strip()


def read_json(path: Path) -> Any:
    return json.loads(Path(path).read_text(encoding="utf-8-sig"))


# PM-40: Windows reports a file briefly held by another process (an indexer, a scanner, a
# concurrent reader) as access denied (5), a sharing violation (32) or a lock violation (33).
# Only those are retried, a bounded number of times; anything else - a read-only path, a full
# disk, a POSIX permission error - fails at once, with the previous file intact.
TRANSIENT_WINERRORS = frozenset({5, 32, 33})
REPLACE_ATTEMPTS = 6
REPLACE_DELAY = 0.05  # seconds, doubled per attempt: at most about 1.6 s in total


def _temporary_for(path: Path) -> Path:
    """A temporary sibling no other writer shares (two writers never truncate each other's)."""
    return path.with_name(f".{path.name}.{os.getpid()}.{secrets.token_hex(4)}.tmp")


def replace_durably(temporary: Path, path: Path) -> None:
    """os.replace with the bounded transient retry above, then a best-effort directory flush so
    the new entry survives a crash (POSIX; Windows has no directory handle to flush)."""
    for attempt in range(REPLACE_ATTEMPTS):
        try:
            os.replace(temporary, path)
            break
        except PermissionError as error:
            if attempt == REPLACE_ATTEMPTS - 1 or getattr(error, "winerror", None) not in TRANSIENT_WINERRORS:
                raise
            time.sleep(REPLACE_DELAY * 2 ** attempt)
    if os.name == "posix":
        try:
            handle = os.open(path.parent, os.O_RDONLY)
        except OSError:
            return
        try:
            os.fsync(handle)
        except OSError:
            pass
        finally:
            os.close(handle)


def write_text_atomic(path: Path, value: str, newline: str | None = None) -> None:
    """Write UTF-8 text by replacing the directory entry: an interrupted write never leaves half
    a file, and a destination that is a hard link shared with another tree (a `cp -l` copy of an
    artifact root) is detached instead of written through. The content is flushed to disk before
    the rename; a failure removes the temporary file and leaves the previous file untouched."""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = _temporary_for(path)
    try:
        with temporary.open("w", encoding="utf-8", newline=newline) as handle:
            handle.write(value)
            handle.flush()
            os.fsync(handle.fileno())
        replace_durably(temporary, path)
    except BaseException:
        temporary.unlink(missing_ok=True)
        raise


def write_json(path: Path, value: Any) -> None:
    """Write UTF-8 JSON atomically (see write_text_atomic)."""
    write_text_atomic(path, json.dumps(value, indent=2, ensure_ascii=False) + "\n")


def copy_atomic(source: Path, destination: Path) -> None:
    """Copy a file the way write_text_atomic writes one: never through an existing hard link."""
    import shutil
    destination = Path(destination)
    destination.parent.mkdir(parents=True, exist_ok=True)
    temporary = _temporary_for(destination)
    try:
        shutil.copy2(source, temporary)
        replace_durably(temporary, destination)
    except BaseException:
        temporary.unlink(missing_ok=True)
        raise


def detach_hard_link(path: Path) -> None:
    """Before appending to a file (a journal), give it its own inode when another directory
    entry shares it, so an append never lands in a copied-from tree."""
    path = Path(path)
    if path.is_file() and path.stat().st_nlink > 1:
        copy_atomic(path, path)


class RootError(ValueError):
    """A run directory whose artifact root cannot be established safely."""


def artifact_root_of(run_dir: Path) -> Path:
    """The artifact root that owns a run, derived from where the run *is*
    (`<root>/.ftd/runs/<run-id>`), never from a path persisted inside it: a copied or moved
    root writes only into itself. Fails closed when the run is not in that layout, or when a
    link inside the root (`.ftd`, `runs`, the run itself, `output`, `diagnostics`) leads out
    of it — a link at or above the root is the user's own choice of root and is followed."""
    import os
    lexical = Path(os.path.abspath(run_dir))
    resolved = lexical.resolve()
    if lexical.parent.name != "runs" or lexical.parent.parent.name != ".ftd":
        raise RootError(f"{lexical} is not a run directory inside <artifact-root>/.ftd/runs/")
    root = lexical.parents[2].resolve()
    if resolved != root / ".ftd" / "runs" / lexical.name:
        raise RootError(f"{lexical} resolves outside its artifact root {root} (a link inside the root); "
                        "refusing to read or write through it")
    for name in ("output", "diagnostics"):
        child = root / name
        if child.exists() and child.resolve() != child:
            raise RootError(f"{child} is a link that leads out of the artifact root; refusing to write through it")
    return root


def stable_digest(value: Any) -> str:
    payload = json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False)
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


def file_digest(path: Path) -> str:
    digest = hashlib.sha256()
    with Path(path).open("rb") as handle:
        for chunk in iter(lambda: handle.read(65536), b""):
            digest.update(chunk)
    return digest.hexdigest()


def strip_accents(value: str) -> str:
    decomposed = unicodedata.normalize("NFKD", value)
    return "".join(char for char in decomposed if not unicodedata.combining(char))


def normalize(value: Any) -> str:
    """Casefolded, accent-free, whitespace-collapsed text used for comparisons."""
    text = strip_accents(unicodedata.normalize("NFKC", str(value or ""))).casefold()
    text = re.sub(r"[^\w]+", " ", text, flags=re.UNICODE)
    return re.sub(r"\s+", " ", text).strip()


def normalize_identifier(value: Any) -> str:
    return re.sub(r"[\s_\-]+", "", str(value or "")).upper()


# Function words only: they signal language and carry no domain meaning.
_PT = {
    "de", "da", "do", "das", "dos", "que", "nao", "para", "com", "uma", "um", "os", "as",
    "no", "na", "nos", "nas", "ao", "aos", "a", "e", "o", "sao", "esta", "estao", "pelo",
    "pela", "pelos", "pelas", "deve", "devem", "sem", "seu", "sua", "seus", "suas", "ou",
    "quando", "entao", "tambem", "ja", "foi", "ser", "ter", "isso", "este", "essa", "esse",
    "apos", "ate", "mas", "como", "sobre", "entre", "cada", "em", "se", "ainda", "outro",
    "outra", "mesmo", "mesma", "pode", "podem", "nenhum", "nenhuma", "todos", "todas",
}
_EN = {
    "the", "and", "of", "to", "is", "are", "be", "with", "for", "on", "in", "that", "this",
    "it", "an", "a", "as", "by", "from", "at", "or", "not", "when", "then", "should", "must",
    "after", "before", "into", "its", "was", "were", "has", "have", "which", "each", "without",
    "only", "no", "does", "do", "other", "same", "can", "all", "any", "been", "their", "there",
}
_ES = {
    "el", "la", "los", "las", "del", "que", "y", "para", "con", "una", "un", "por", "es",
    "son", "esta", "debe", "deben", "cuando", "sin", "su", "sus", "al", "se", "lo", "como",
    "pero", "tambien", "ya", "fue", "ser", "este", "ese", "esa", "despues", "hasta", "otro",
    "otra", "mismo", "misma", "puede", "pueden", "ningun", "ninguna", "todos", "todas",
}
# Words shared by two languages do not discriminate between them.
STOPWORDS = {"pt": _PT, "en": _EN, "es": _ES}
_DISCRIMINATIVE = {
    language: words - set().union(*(other for key, other in STOPWORDS.items() if key != language))
    for language, words in STOPWORDS.items()
}
_TECHNICAL = re.compile(
    r"`[^`]*`|\"[^\"]*\"|“[^”]*”|'[^']*'|‘[^’]*’|https?://\S+|\S+/\S+|"
    r"\b\w*_\w*\b|\b[a-z]+[A-Z]\w*\b|\b[A-Z][A-Z0-9]{1,}\b|\b\w*\d\w*\b"
)


def detect_language(text: Any) -> str | None:
    """Return 'pt', 'en', 'es' when function words make the language clear, else None.

    Quoted labels, code symbols, identifiers, constants and paths are removed first:
    technical identifiers keep their original spelling and never count as language.
    """
    cleaned = _TECHNICAL.sub(" ", str(text or ""))
    words = normalize(cleaned).split()
    scores = {
        language: sum(word in vocabulary for word in words)
        for language, vocabulary in _DISCRIMINATIVE.items()
    }
    ranked = sorted(scores.items(), key=lambda item: item[1], reverse=True)
    best, best_score = ranked[0]
    second = ranked[1][1]
    if best_score >= 2 and best_score > 2 * second:
        return best
    return None


def locale_language(locale: str) -> str:
    return str(locale or "").split("-", 1)[0].casefold()


def _stem(word: str) -> str:
    if word.isdigit():
        return word
    if len(word) > 4 and word.endswith("s"):
        word = word[:-1]
    return word[:5]


def content_tokens(text: Any) -> set[str]:
    """Meaningful stemmed tokens; function words of every supported language are removed."""
    stop = set().union(*STOPWORDS.values())
    return {
        _stem(word) for word in normalize(text).split()
        if (len(word) >= 3 and word not in stop) or (word.isdigit() and len(word) >= 2)
    }


# Negation markers (accent-free, as normalize() leaves them). Negation words are stopwords for
# similarity, so "is created" and "is not created" share every content token: polarity is
# compared separately, never inferred from overlap.
NEGATIONS = {
    "en": {"not", "no", "never", "without", "cannot", "none", "nothing", "nobody", "neither", "nor"},
    "pt": {"nao", "nunca", "sem", "nenhum", "nenhuma", "nada", "jamais", "nem", "ninguem"},
    "es": {"no", "nunca", "sin", "ningun", "ninguna", "nada", "jamas", "ni", "nadie"},
}
_NEGATION_WORDS = set().union(*NEGATIONS.values())


QUOTED_LITERAL = re.compile(r'"[^"\n]*"|“[^”\n]*”|\x60[^\x60\n]*\x60')


def negated(text: Any, language: str | None = None) -> bool | None:
    """Detect a single negation outside quoted literals. Multiple markers have ambiguous scope."""
    markers = NEGATIONS.get(language or detect_language(text) or "", _NEGATION_WORDS)
    prose = QUOTED_LITERAL.sub(" ", str(text or ""))
    if markers is NEGATIONS["en"] or markers is _NEGATION_WORDS:
        prose = re.sub(r"\b\w+n['’]t\b", " not ", prose, flags=re.IGNORECASE)
    count = sum(word in markers for word in normalize(prose).split())
    return bool(count) if count <= 1 else None


OPPOSITE_WORDING_OVERLAP = 0.8
ORACLE_CLAUSE_BOUNDARY = re.compile(
    r'(?P<literal>"[^"\n]*"|“[^”\n]*”|`[^`\n]*`)|'
    r'(?P<separator>[.!?;,][ \t]+|\n+|\s+(?:and|but|e|mas|y|pero)\s+)',
    re.IGNORECASE,
)
ORACLE_FIXTURE = re.compile(r"\b[A-Z][A-Z0-9]*(?:_[A-Z0-9]+)+\b")


def polarity_match(left: Any, right: Any, language: str | None = None) -> bool:
    """Treat ambiguous marker counts as insufficient evidence of a polarity mismatch."""
    before, after = negated(left, language), negated(right, language)
    if before is None or after is None or before == after:
        return True
    silent, marked = (right, left) if before else (left, right)
    return _quotes_the_negation(silent, marked, language)


def _quotes_the_negation(text: Any, other: Any, language: str | None) -> bool:
    """A message quoted word for word may carry the negation that the other side states in prose."""
    stated = content_tokens(other)
    return any(negated(literal[1:-1], language) and 2 * len(content_tokens(literal) & stated) >= len(stated)
               for literal in QUOTED_LITERAL.findall(str(text or "")))


def opposite_wording(left: Any, right: Any, language: str | None = None) -> bool:
    """Compare polarity within aligned clauses, preserving quoted text inside each clause."""
    before, after = _oracle_clauses(left), _oracle_clauses(right)
    if len(before) == len(after) == 1:
        return jaccard(left, right) >= OPPOSITE_WORDING_OVERLAP and not polarity_match(left, right, language)
    # Splitting conjunctions is only a lexical cue. For compound phrasing, require matching
    # clause content before treating a marker as an opposite assertion about that content.
    before_tokens = [_oracle_clause_signature(clause) for clause in before]
    after_tokens = [_oracle_clause_signature(clause) for clause in after]
    return any(len(left_tokens) >= 2 and left_tokens == right_tokens
               and (not left_fixtures or not right_fixtures or left_fixtures == right_fixtures)
               and not polarity_match(a, b, language)
               for a, left_tokens, left_fixtures in before_tokens
               for b, right_tokens, right_fixtures in after_tokens)


def _oracle_clause_signature(clause: str) -> tuple[str, set[str], set[str]]:
    # A procedure can bind a generic design assertion to a fixture. Different explicit
    # bindings describe different subjects even when the remaining words match.
    return clause, content_tokens(ORACLE_FIXTURE.sub(" ", clause)), set(ORACLE_FIXTURE.findall(clause))


def _oracle_clauses(value: Any) -> list[str]:
    prose = str(value or "").strip()
    clauses = []
    start = 0
    for match in ORACLE_CLAUSE_BOUNDARY.finditer(prose):
        if match.lastgroup == "separator":
            clauses.append(prose[start:match.start()])
            start = match.end()
    clauses.append(prose[start:])
    return clauses


def grounded_alignment(alignment: str, observed: str, expected: str) -> bool:
    """An agent's alignment statement (oracle_alignment, coverage_alignment) is evidence only when
    it connects the two sides: it names something on each side (what a step shows and what the
    oracle requires; what a candidate expects and what the covering test expects). A generic
    sentence ("this step proves the expected result") connects nothing; whether the connection is
    true is the reviewer's judgement."""
    said = content_tokens(alignment)
    return len(alignment.split()) >= 6 and bool(said & content_tokens(observed)) and bool(said & content_tokens(expected))


def similarity(left: Any, right: Any) -> float:
    """Containment similarity: shared meaningful tokens over the smaller token set."""
    a, b = content_tokens(left), content_tokens(right)
    if not a or not b:
        return 0.0
    return len(a & b) / min(len(a), len(b))


def jaccard(left: Any, right: Any) -> float:
    """Shared meaningful tokens over all tokens: strict enough to separate generic overlap."""
    a, b = content_tokens(left), content_tokens(right)
    if not a or not b:
        return 0.0
    return len(a & b) / len(a | b)


class StageError(ValueError):
    """A stage payload violates a framework invariant; the message lists every problem."""

    def __init__(self, stage: str, errors: list[str]):
        self.stage = stage
        self.errors = list(errors)
        preview = "\n- ".join(self.errors[:60])
        more = f"\n- ... {len(self.errors) - 60} more" if len(self.errors) > 60 else ""
        super().__init__(f"{stage} rejected ({len(self.errors)} problem(s)):\n- {preview}{more}")


# Optional follow-up actions after a canonical run, in execution order. Publication to a remote
# system is never one of them: /ftd-azure-publish runs only on an explicit user request.
POST_GENERATION_ACTIONS = ("CHAOS", "REFRESH_PUBLICATION", "AZURE_LOCAL_EXPORT")
# What a user (or the host, reading the instructions) may ask for. Refreshing the publication
# is derived internally whenever a chaos pass is requested; it is never requested directly.
USER_POST_GENERATION_ACTIONS = ("CHAOS", "AZURE_LOCAL_EXPORT")


def normalize_post_generation(actions: Any) -> list[str]:
    """Execution order; a chaos pass always refreshes the publication it adds cases to."""
    chosen = {str(a).upper() for a in actions or []}
    if POST_GENERATION_ACTIONS[0] in chosen:
        chosen.add(POST_GENERATION_ACTIONS[1])
    return [action for action in POST_GENERATION_ACTIONS if action in chosen]


# T07: what a person needs to run a case with a semantic fixture (ACTOR_A, ITEM_ELIGIBLE_B): the
# agent writes these from the sources; the runtime only checks structure and shows them.
FIXTURE_DETAIL_FIELDS = ("entity", "eligibility", "how_to_obtain", "differs_from")
FIXTURE_DETAIL_LABELS = {
    "en": {"entity": "What it is", "eligibility": "Must satisfy", "how_to_obtain": "How to find or prepare it",
           "differs_from": "Differs from"},
    "pt": {"entity": "O que é", "eligibility": "Deve atender", "how_to_obtain": "Como localizar ou preparar",
           "differs_from": "Diferença para"},
    "es": {"entity": "Qué es", "eligibility": "Debe cumplir", "how_to_obtain": "Cómo encontrarlo o prepararlo",
           "differs_from": "Diferencia con"},
}


# PM-38: how each execution variant is judged, in the run's language. A variant without an oracle
# renders exactly as before.
VARIANT_ORACLE_TEXT = {
    "en": {"SAME": "Judged by the case's expected results.", "VARIANT_SPECIFIC": "Expected for this variant: {expected} "
           "Fails when: {fails_when}", "INFORMATIONAL": "Recorded, not judged: {reason}",
           "BLOCKED": "Not judged until {question} is answered."},
    "pt": {"SAME": "Avaliada pelos resultados esperados do caso.", "VARIANT_SPECIFIC": "Esperado nesta variante: "
           "{expected} Falha quando: {fails_when}", "INFORMATIONAL": "Registrada, sem julgamento: {reason}",
           "BLOCKED": "Sem julgamento até a resposta de {question}."},
    "es": {"SAME": "Se evalúa con los resultados esperados del caso.", "VARIANT_SPECIFIC": "Esperado en esta variante: "
           "{expected} Falla cuando: {fails_when}", "INFORMATIONAL": "Se registra, sin juzgar: {reason}",
           "BLOCKED": "Sin juzgar hasta que se responda {question}."},
}


def variant_oracle_text(variant: dict[str, Any], locale: str | None = "en",
                        questions: dict[str, str] | None = None) -> str | None:
    """The judgment of one execution variant, or None when it declares none. A blocking Question is
    shown with its full text when the caller has it."""
    oracle = variant.get("oracle")
    if not oracle:
        return None
    phrases = VARIANT_ORACLE_TEXT.get(str(locale or "en").split("-")[0].lower(), VARIANT_ORACLE_TEXT["en"])
    question = oracle.get("question") or ""
    if question and (questions or {}).get(question):
        question = f"{question} ({questions[question]})"
    return phrases[oracle["judgment"]].format(expected=oracle.get("expected", ""), fails_when=oracle.get("fails_when", ""),
                                              reason=oracle.get("reason", ""), question=question)


def variant_rows_by_case(matrices: list[dict[str, Any]] | None) -> dict[str, list[dict[str, Any]]]:
    """T04: each declared variant-matrix row, as the cases it links to see it. Rows are copied as
    declared, never expanded into combinations; `judged_with` names the other cases of the row,
    each of which keeps its own verdict."""
    rows: dict[str, list[dict[str, Any]]] = {}
    for matrix in matrices or []:
        for row in matrix.get("rows", []):
            for case_id in row["cases"]:
                rows.setdefault(case_id, []).append({
                    "matrix": matrix["name"], "axes": list(matrix["axes"]), "values": list(row["values"]),
                    "evidence": dict(row["evidence"]), "judged_with": [c for c in row["cases"] if c != case_id]})
    return rows


STEP_DATA_LABEL = {"en": "Data in this step", "pt": "Dados neste passo", "es": "Datos en este paso"}


def step_fixtures(text: Any, rows: list[dict[str, Any]] | None) -> list[dict[str, Any]]:
    """T07 alias resolution: the declared fixtures with details that a step names, in test_data
    order. A fixture counts only by its exact declared name as a whole word: the runtime never
    infers a fixture from the text's shape. Rows without details are never matched, so a suite whose
    fixtures carry no details renders exactly as before."""
    found = []
    for row in rows or []:
        name = str(row.get("name") or "")
        if name and fixture_details(row) and re.search(rf"(?<!\w){re.escape(name)}(?!\w)", str(text or "")):
            found.append(row)
    return found


def step_data_label(locale: str | None) -> str:
    return STEP_DATA_LABEL.get(str(locale or "en").split("-")[0].lower(), STEP_DATA_LABEL["en"])


def fixture_details(row: dict[str, Any], locale: str | None = "en") -> list[tuple[str, str]]:
    """The optional details of a test_data row as (label, text) pairs, in field order; empty for a
    row with only name and description, so such rows render exactly as before."""
    labels = FIXTURE_DETAIL_LABELS.get(str(locale or "en").split("-")[0].lower(), FIXTURE_DETAIL_LABELS["en"])
    out = []
    for field in FIXTURE_DETAIL_FIELDS:
        value = row.get(field)
        if not value:
            continue
        if field == "eligibility":
            value = "; ".join(str(item) for item in value)
        elif field == "differs_from":
            value = "; ".join(f"{item['name']}: {item['difference']}" for item in value)
        out.append((labels[field], str(value)))
    return out
