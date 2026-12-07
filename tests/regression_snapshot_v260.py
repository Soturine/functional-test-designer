"""The v2.6.0 behavioral baseline of what the frozen v2.4.2 firewall does not cover.

v2.4.2's `regression_snapshot.py` freezes the non-ADR public workflows; it still runs unchanged.
v2.5.0 added ADR maintenance and v2.6.0 native-first reading, and neither had a frozen baseline.
This module records them over the public synthetic fixtures:

- three consecutive ADR rounds over `saas-accounts` (an approved decision, a later decision, a
  supersession): every effective Test Case, its state, export key, requirement links and history
  actions, the round metrics and the Azure delta (keys, actions, V1 and ADR metadata);
- the per-source reading records (`sources.json`) and the authority index of every domain pack.

`tests/fixtures/regression-baseline-v2.6.0.json` was written by running this same module against
the v2.6.0 implementation (tag `v2.6.0`; the test helpers are byte-identical). The firewall test
compares the candidate with it: any difference must be listed in INTENDED with its reason.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
sys.path.insert(0, str(ROOT / "tests"))

import adr  # noqa: E402
import adr_support as fx  # noqa: E402
import regression_snapshot as rs  # noqa: E402
from integrations import azure_devops as ado  # noqa: E402
from support import PACKS, PackRun  # noqa: E402

FIXTURE = ROOT / "tests" / "fixtures" / "regression-baseline-v2.6.0.json"
# digests that embed run-local identity, timestamps or the producer stamp; and the byte size of a pack
# source, which (like `content_digest`) changes with the platform's line endings
VOLATILE = rs.VOLATILE_KEYS | {"effective_digest", "previous_effective_digest", "generator", "provenance",
                               "previous_definition_digest", "effective_definition_digest", "size_bytes"}


class Norm(rs.Normalizer):
    def value(self, item: Any) -> Any:
        if isinstance(item, dict):
            return {k: self.value(v) for k, v in item.items() if k not in VOLATILE}
        return super().value(item)


def _round(run: fx.AdrRun, norm: Norm, result: dict[str, Any]) -> dict[str, Any]:
    adr_id = result["adr_run_id"]
    document = adr.load_effective(run.run_dir, adr_id)
    package = json.loads((run.artifacts / "output" / "adr" / adr_id / "azure" / "azure-adr-export-package.json")
                         .read_text(encoding="utf-8"))
    import adr_azure
    emitted = {}
    for record in package["test_cases"]:
        payload = ado.map_test_case({**record, "id": record["export_key"], "tags": record["execution_tags"]})
        fields = adr_azure.adr_fields(record, payload)
        emitted[record["export_key"]] = {"v1": norm.value(ado.read_ftd_metadata(fields["System.Description"])),
                                         "adr": norm.value(adr_azure.read_adr_metadata(fields["System.Description"])),
                                         "title": fields["System.Title"], "tags": fields["System.Tags"]}
    return {
        "metrics": norm.value(result["metrics"]),
        "states": norm.value(document["case_states"]),
        "cases": {c["id"]: rs.digest(norm.value(c)) for c in document["cases"]},
        "requirement_refs": {c["id"]: c.get("requirement_refs") for c in document["cases"]},
        "source_identifiers": {c["id"]: c.get("source_identifiers") for c in document["cases"]},
        "history": {cid: [h.get("action") for h in items] for cid, items in document["case_history"].items()},
        "coverage_points": rs.digest(norm.value(document["coverage_points"])),
        "requirements": rs.digest(norm.value(document["requirements"])),
        "questions": rs.digest(norm.value(document["questions"])),
        "delta": {"keys": {r["export_key"]: r["adr"]["action"] for r in package["test_cases"]},
                  "diagnostics": norm.value(package["diagnostics"]),
                  "supersede_proposals": norm.value(package["supersede_proposals"]),
                  "emitted": emitted},
    }


def adr_snapshot() -> dict[str, Any]:
    run = fx.AdrRun()
    try:
        norm = Norm(run.pack.root)
        fx.write_corpus(run.corpus)
        rounds = {"adr-001": _round(run, norm, run.round())}
        (run.corpus / fx.ROUND2_FILE).write_text(fx.ROUND2_TEXT, encoding="utf-8")
        rounds["adr-002"] = _round(run, norm, run.round(fx.round2_analysis(), fx.round2_procedures()))
        (run.corpus / fx.ROUND3_FILE).write_text(fx.ROUND3_TEXT, encoding="utf-8")
        rounds["adr-003"] = _round(run, norm, run.round(fx.round3_analysis(), fx.round3_procedures()))
        return rounds
    finally:
        run.close()


def reading_snapshot() -> dict[str, Any]:
    packs = {}
    for path in sorted(PACKS.glob("*.json")):
        run = PackRun(path.stem)
        try:
            norm = Norm(run.root)
            run.finalize()
            sources = json.loads((run.run_dir / "sources.json").read_text(encoding="utf-8"))
            packs[path.stem] = {
                "records": {r["path"]: rs.digest(norm.value(r)) for r in sources["records"]},
                "authority_index": rs.digest(norm.value(sources.get("authority_index"))),
            }
        finally:
            run.close()
    return packs


def snapshot() -> dict[str, Any]:
    return {"adr": adr_snapshot(), "reading": reading_snapshot()}


if __name__ == "__main__":
    data = snapshot()
    if "--write" in sys.argv:
        FIXTURE.write_text(json.dumps(data, indent=1, sort_keys=True, ensure_ascii=False) + "\n", encoding="utf-8")
        print(f"wrote {FIXTURE}")
    else:
        print(json.dumps(data, indent=1, sort_keys=True, ensure_ascii=False)[:3000])
