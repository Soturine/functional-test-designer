#!/usr/bin/env python3
"""Partitioned Design for large portfolios: smaller work packets, one global reconciliation.

Design stays one official stage, accepted whole by one central agent through every gate (full
coverage, authority, identity, traceability, conflicts). What changes for a large portfolio is
how the work reaches a model. Instead of one context with every obligation (1.1 MB of design
work order for a 300-spec Spec Kit portfolio, S.44), the work order lists packets:

- a packet is a group of functional-authority sources holding at most MAX_PACKET_OBLIGATIONS
  indexed identifiers (a source is never split, so a large one is a packet of its own). Sources
  that depend on each other or apply the same rule are put together when that leaves no more
  packets and no more references between packets than path order; otherwise path order stays;
- its context is retrieved deterministically: the packet's own obligations; the identifiers its
  texts cite that are defined elsewhere (a mention graph, which is how a shared rule cited as
  "Applies SR-09" reaches every packet that applies it, with its official excerpt); and the
  non-authority sources sitting in the same folders (plan, tasks, contracts of the same feature).
  Global context outside those folders is listed by path, never dropped silently;
- a worker drafts the packet's design fragment and preflights it with
  `submit design --check --batch <packet>`: the full design gates, with the packet's obligations
  mandatory and every other identifier still citable;
- a fragment that passes is kept under `drafts/design-packets/` with the digest of everything it
  was checked against (obligations, cited references, authority text, profile). A resumed or
  repeated session reuses a fragment whose digest still matches and redoes only the rest; a
  changed source or profile makes it stale, never silently reused;
- `design-merge` joins the valid fragments; the central agent resolves what spans packets
  (shared rules, conflicts between features, duplicates) and submits Design whole.

Small runs get no packets and behave exactly as before. Nothing here calls a model, a provider
or a network; there is no embedding, vector store or database: identifiers, mentions and paths
are enough to retrieve this context exactly, and exactness is what the gates need.
"""
from __future__ import annotations

import re
from collections import Counter, defaultdict
from typing import Any

from common import normalize_identifier, stable_digest

# A conservative default, not a measured limit: about the obligations one Design session covered
# in the real-host trials, with room. Override per run (`--packet-obligations`) for the host.
MAX_PACKET_OBLIGATIONS = 120
_MENTION = re.compile(r"[A-Za-z]{1,5}[-_ ]?\d{1,4}(?:\.\d+)*")
_FEATURE = re.compile(r"\b(?:feature|spec|funcionalidade|funcionalidad)\s+#?(\d{2,4})\b", re.IGNORECASE)
RELATIONS = "relations"  # run.json `packet_order`; a run without it was partitioned in path order


def relations(authority_index: list[dict[str, Any]], texts: dict[str, str]) -> tuple[dict[str, set[str]], dict[str, set[str]]]:
    """Per authority source: the plain identifiers it defines or cites, and the sources it names
    (by path, by folder, or as "feature 012" when one folder starts with that number)."""
    listed = sorted({e["source"] for e in authority_index})
    plain = {normalize_identifier(e["identifier"]) for e in authority_index if not e.get("local_identifier")}
    names: dict[str, list[str]] = defaultdict(list)
    for source in listed:
        folder = _parent(source).rpartition("/")[2]
        number = re.match(r"\d{2,4}(?=[-_])", folder)
        for name in {source, folder if number else "", number.group(0) if number else ""} - {""}:
            names[name].append(source)
    only = {name: found[0] for name, found in names.items() if len(found) == 1}
    words = re.compile(r"[\w./-]+")
    shared: dict[str, set[str]] = {}
    needs: dict[str, set[str]] = {}
    for source in listed:
        text = texts.get(source, "")
        shared[source] = {normalize_identifier(m.group(0)) for m in _MENTION.finditer(text)} & plain
        parts = {p for word in words.findall(text) if "/" in word or "-" in word
                 for p in (word.strip("./"), *word.strip("./").split("/")) if not p.isdigit()}
        needs[source] = {only[name] for name in parts | set(_FEATURE.findall(text)) if name in only} - {source}
    return shared, needs


def _related_groups(size: dict[str, int], shared: dict[str, set[str]], needs: dict[str, set[str]],
                    max_obligations: int) -> list[list[str]]:
    """Grow each packet from the first source left, always taking the source most related to it
    that still fits; with none related, the next in path order. A rule that many sources apply
    relates each pair of them less than a rule that two of them share."""
    users: dict[str, list[str]] = defaultdict(list)
    for source in sorted(size):
        for identifier in shared[source]:
            users[identifier].append(source)
    links: dict[str, dict[str, float]] = {s: defaultdict(float) for s in size}
    for identifier in sorted(users):
        members = users[identifier]
        for a in members:
            for b in members:
                if a != b:
                    links[a][b] += 1 / (len(members) - 1)
    for a in sorted(needs):
        for b in needs[a]:
            links[a][b] += 1
            links[b][a] += 1
    left, groups = sorted(size), []
    while left:
        group, count, pull = [], 0, defaultdict(float)
        chosen: str | None = left[0]
        while chosen is not None:
            left.remove(chosen)
            group.append(chosen)
            count += size[chosen]
            for other, weight in links[chosen].items():
                pull[other] += weight
            fitting = [s for s in left if count + size[s] <= max_obligations]
            chosen = max(fitting, key=lambda s: round(pull.get(s, 0), 9), default=None)  # first of equals: path order
        groups.append(sorted(group))
    return groups


def _cited_elsewhere(groups: list[list[str]], shared: dict[str, set[str]], home: dict[str, str]) -> int:
    return sum(len({i for s in group for i in shared[s] if home[i] not in group}) for group in groups)


def plan(authority_index: list[dict[str, Any]], max_obligations: int = MAX_PACKET_OBLIGATIONS,
         texts: dict[str, str] | None = None) -> list[dict[str, Any]]:
    """Packets of whole authority sources; one packet (none listed) when all fit. With the
    authority `texts`, related sources go together and each packet says what relates it."""
    if max_obligations < 1:
        raise ValueError("max_obligations must be a positive integer")
    per_source: dict[str, int] = {}
    for entry in authority_index:
        per_source[entry["source"]] = per_source.get(entry["source"], 0) + 1
    if sum(per_source.values()) <= max_obligations:
        return []
    packets: list[list[str]] = [[]]
    count = 0
    for source in sorted(per_source):
        if packets[-1] and count + per_source[source] > max_obligations:
            packets.append([])
            count = 0
        packets[-1].append(source)
        count += per_source[source]
    if len(packets) < 2:  # one source larger than the bound: nothing to split
        return []
    reasons: list[dict[str, Any]] = []
    if texts is not None:
        shared, needs = relations(authority_index, texts)
        home = {normalize_identifier(e["identifier"]): e["source"] for e in authority_index
                if not e.get("local_identifier")}
        related = _related_groups(per_source, shared, needs, max_obligations)
        if len(related) <= len(packets) and _cited_elsewhere(related, shared, home) <= _cited_elsewhere(packets, shared, home):
            packets = related
        for group in packets:
            uses = Counter(i for s in group for i in shared[s])
            reasons.append({"grouped_by": {
                "shared_identifiers": [i for i, n in sorted(uses.items(), key=lambda x: (-x[1], x[0])) if n > 1][:5],
                "dependencies_inside": sum(len(needs[s] & set(group)) for s in group),
                "dependencies_on_other_packets": sum(len(needs[s] - set(group)) for s in group)}})
    width = len(str(len(packets)))
    return [{"packet": f"P{number:0{width}d}", "sources": group,
             "obligations": sum(per_source[s] for s in group), **(reasons[number - 1] if reasons else {})}
            for number, group in enumerate(packets, 1)]


def find(packets: list[dict[str, Any]], names: list[str]) -> list[dict[str, Any]]:
    by_name = {p["packet"]: p for p in packets}
    unknown = sorted(set(names) - set(by_name))
    if unknown:
        raise ValueError(f"unknown design packet(s) {unknown}; this run has {sorted(by_name) or 'none'}")
    return [by_name[name] for name in names]


def scope(packet_sources: list[str], authority_index: list[dict[str, Any]], texts: dict[str, str],
          records: list[dict[str, Any]]) -> dict[str, Any]:
    """What one packet is checked against and what its worker needs to read."""
    own = set(packet_sources)
    obligations = [e for e in authority_index if e["source"] in own]
    plain = {normalize_identifier(e["identifier"]): e for e in authority_index if not e.get("local_identifier")}
    cited: dict[str, dict[str, Any]] = {}
    for source in packet_sources:
        for match in _MENTION.finditer(texts.get(source, "")):
            entry = plain.get(normalize_identifier(match.group(0)))
            if entry is not None and entry["source"] not in own:
                cited.setdefault(entry["identifier"], entry)
    # A feature's own folder holds its plan, tasks, contracts/ and checklists/: related by place.
    # A folder holding several authority sources (a flat docs/) relates nothing by place.
    parents = Counter(_parent(r["path"]) for r in records if r["role"] == "FUNCTIONAL_AUTHORITY")
    homes = {folder for folder, count in parents.items() if count == 1}
    mine = {_parent(s) for s in packet_sources} & homes
    related, global_context = [], []
    for record in records:
        if record["role"] == "FUNCTIONAL_AUTHORITY":
            continue
        ancestors = _ancestors(record["path"])
        if ancestors & mine:
            related.append(record["path"])
        elif not ancestors & homes:
            global_context.append(record["path"])
    return {"obligations": obligations, "references": list(cited.values()),
            "related_sources": related, "global_context": global_context}


def _parent(path: str) -> str:
    return path.replace("\\", "/").rpartition("/")[0]


def _ancestors(path: str) -> set[str]:
    parts = path.replace("\\", "/").split("/")[:-1]
    return {"/".join(parts[:n]) for n in range(len(parts) + 1)}


def input_digest(packet_scope: dict[str, Any], texts: dict[str, str], profile: Any) -> str:
    """Everything a fragment's preflight depended on; a change in any of it makes the fragment stale."""
    sources = sorted({e["source"] for e in packet_scope["obligations"]} | {e["source"] for e in packet_scope["references"]})
    return stable_digest({"obligations": packet_scope["obligations"], "references": packet_scope["references"],
                          "texts": {s: stable_digest(texts.get(s, "")) for s in sources}, "profile": profile})


def expansion_scopes(packets: list[dict[str, Any]], authority_index: list[dict[str, Any]],
                     design: dict[str, Any], references: dict[str, list[dict[str, Any]]]) -> dict[str, dict[str, Any]]:
    """The second pass over the same packets. A frozen Test Case belongs to the packet of its first
    identifier, once. `related_tests` are the other packets' tests that exercise a rule this packet
    cites (`references`), so a worker can say "already covered" instead of designing it again."""
    where = {source: packet["packet"] for packet in packets for source in packet["sources"]}
    home = {normalize_identifier(e["identifier"]): where[e["source"]] for e in authority_index if e["source"] in where}
    owner = {t["key"]: next((home[n] for i in t["identifiers"] if (n := normalize_identifier(i)) in home),
                            packets[0]["packet"]) for t in design["tests"]}
    out = {}
    for packet in packets:
        name = packet["packet"]
        tests = [t for t in design["tests"] if owner[t["key"]] == name]
        cited = {normalize_identifier(e["identifier"]) for e in references[name]}
        keys = {c for t in tests for c in t["claim_keys"]}
        out[name] = {
            "tests": tests,
            "related_tests": [t for t in design["tests"] if owner[t["key"]] != name
                              and cited & {normalize_identifier(i) for i in t["identifiers"]}],
            "claims": [c for c in design["claims"] if c["key"] in keys
                       or any(home.get(normalize_identifier(i)) == name for i in c["identifiers"])],
            "use_cases": [e for e in authority_index if e["kind"] == "USE_CASE" and where.get(e["source"]) == name]}
    return out


def merge_domain_models(models: list[dict[str, Any]]) -> dict[str, list[str]]:
    """Union per dimension, first wording kept; the central agent still reviews the merged model."""
    merged: dict[str, list[str]] = {}
    for model in models:
        for key, values in (model or {}).items():
            bucket = merged.setdefault(key, [])
            for value in values or []:
                if value not in bucket:
                    bucket.append(value)
    return merged
