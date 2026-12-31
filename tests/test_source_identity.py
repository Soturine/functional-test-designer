"""FTD-DF-01: an obligation may not disappear because another source uses the same identifier.

Every case here is about the denominator of coverage: what is indexed, what is left as an
ambiguity for the agent, and what the run says when it could not recognize anything.
"""
import json
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import pipeline  # noqa: E402
import sources  # noqa: E402

BULLET = "# Checkout\n\n- **FR-001**: Checkout must succeed.\n"
TABLE = "# Refunds\n\n| ID | Rule |\n| --- | --- |\n| FR-001 | Refund must preserve audit. |\n"


def index(**texts):
    paths = {name.replace("__", "/") + ".md": text for name, text in texts.items()}
    records = [{"role": "FUNCTIONAL_AUTHORITY", "path": path} for path in paths]
    return sources.index_authority(records, paths)


def seen(entries):
    return {(e["identifier"], e["source"], e["title"]) for e in entries}


class SourceIdentity(unittest.TestCase):
    def test_a_table_rule_survives_another_source_with_the_same_identifier(self):
        found = index(specs__a__spec=BULLET, specs__b__spec=TABLE)
        self.assertEqual(seen(found), {("FR-001", "specs/a/spec.md", "Checkout must succeed"),
                                       ("b/FR-001", "specs/b/spec.md", "Refund must preserve audit")})
        kept = next(e for e in found if e["source"] == "specs/b/spec.md")
        self.assertEqual(kept["local_identifier"], "FR-001")
        self.assertEqual(kept["identity"], "TABLE_ROW_REPEATS_IDENTIFIER")
        self.assertNotIn("identity", next(e for e in found if e["source"] == "specs/a/spec.md"))

    def test_order_of_the_sources_does_not_matter(self):
        self.assertEqual(seen(index(a__spec=TABLE, b__spec=BULLET)),
                         {("a/FR-001", "a/spec.md", "Refund must preserve audit"),
                          ("FR-001", "b/spec.md", "Checkout must succeed")})

    def test_two_tables_and_two_bullets_are_qualified_without_a_doubt(self):
        for left, right in ((TABLE, TABLE.replace("Refund", "Return")), (BULLET, BULLET.replace("Checkout", "Cart"))):
            found = index(a__spec=left, b__spec=right)
            self.assertEqual({e["identifier"] for e in found}, {"a/FR-001", "b/FR-001"})
            self.assertTrue(all("identity" not in e for e in found))

    def test_a_summary_that_names_its_source_and_repeats_the_title_is_not_a_second_rule(self):
        summary = "Rules are defined in [checkout](a/spec.md).\n\n| FR-001 | Checkout must succeed. |\n"
        self.assertEqual(seen(index(a__spec=BULLET, z__index=summary)),
                         {("FR-001", "a/spec.md", "Checkout must succeed")})

    def test_a_source_that_is_only_mentioned_does_not_absorb_a_different_rule(self):
        other = "See a/spec.md for checkout.\n\n" + TABLE
        self.assertIn("b/FR-001", {e["identifier"] for e in index(a__spec=BULLET, b__spec=other)})

    def test_the_same_words_without_a_reference_are_kept(self):
        same = "| FR-001 | Checkout must succeed. |\n"
        self.assertEqual(len(index(a__spec=BULLET, b__spec=same)), 2)

    def test_a_row_and_its_definition_in_one_file_stay_one_rule(self):
        self.assertEqual(len(index(a__spec=BULLET + "\n| FR-001 | Checkout |\n")), 1)

    def test_contradictory_rules_are_both_kept(self):
        found = index(a__v="## BR-02 - Refund within 30 days\n\nText.\n", b__v="| BR-02 | Refund within 7 days |\n")
        self.assertEqual({e["title"] for e in found}, {"Refund within 30 days", "Refund within 7 days"})

    def test_table_forms(self):
        for text in ("BR-01 | An order never changes\n", "| **BR-01** | An order never changes |\n",
                     "| BR-01 | An order never changes | Must |\n", "| `BR-01` | Usa `a \\| b` sem alterar |\n"):
            self.assertEqual([e["identifier"] for e in index(a=text)], ["BR-01"], text)


    def test_a_full_stop_closes_the_identifier(self):
        for text in ("- RF-01. O membro reserva\n", "**RF-01.** O membro reserva\n", "RF-01.** O membro reserva\n"):
            self.assertEqual([(e["identifier"], e["title"]) for e in index(a=text)], [("RF-01", "O membro reserva")], text)
        self.assertEqual([e["identifier"] for e in index(a="RF-01.1 Subitem da regra\n")], ["RF-01.1"])
        self.assertEqual(index(a="Veja a regra RF-01. O membro reserva.\n"), [])


    def test_the_name_of_a_standard_is_not_a_requirement(self):
        checks = "# Import\n\nThe import checks:\n\n1. every declared file;\n2. SHA-256 of each file;\n3. UTF-8 text.\n"
        table = "| Item | Meaning |\n| --- | --- |\n| AES-256 | Cipher of the archive. |\n"
        self.assertEqual(index(a__spec=checks, b__spec=table), [])
        both = index(a__spec=checks + "\n## Rules\n\n- **FR-001**: Import must succeed.\n")
        self.assertEqual(seen(both), {("FR-001", "a/spec.md", "Import must succeed")})

    def test_a_code_that_only_resembles_a_standard_is_kept(self):
        found = index(a__spec="SHA-12 Shared account closes\n\nPED-256 Order keeps its number\n\n| ISO-12 | Isolation of tenants. |\n")
        self.assertEqual({e["identifier"] for e in found}, {"SHA-12", "PED-256", "ISO-12"})

    def test_a_source_that_numbers_its_rules_like_a_standard_loses_none(self):
        rules = "".join(f"- **UTF-{n}**: The user test flow number {n} ends.\n" for n in range(1, 10))
        self.assertEqual(len(index(a__spec=rules)), 9)

    def test_a_standard_inside_a_requirement_does_not_end_it(self):
        found = index(a__spec="- **FR-001**: Import checks:\n  1. every file;\n  2. SHA-256 of each file;\n  3. every name.\n")
        self.assertEqual([(e["identifier"], e["structural_items"]) for e in found], [("FR-001", 3)])

    def test_an_explicit_pattern_may_name_a_standard(self):
        found = sources.extract_identifiers("SHA-256 Shared account closes\n", "a.md", r"SHA-\d+")
        self.assertEqual([e["identifier"] for e in found], ["SHA-256"])

    def test_a_requirement_ends_with_its_section(self):
        text = ("# Doc\n\n## Cancel\n\n- FR-001: The member cancels.\n  - before the pickup\n\n### Detail\n\nIt is freed.\n\n"
                "```\n# not a heading\n```\nStill the rule.\n\n## Deposit\n\n"
                "The value of the deposit is not defined yet.\n")
        entry = index(a=text)[0]
        self.assertIn("Still the rule.", entry["excerpt"])
        self.assertNotIn("deposit", entry["excerpt"])
        heading = index(a="## FR-001 Cancel\n\n### Rules\n\n- one\n- two\n\n## Other\n\n- three\n")[0]
        self.assertEqual(heading["structural_items"], 2)
        self.assertNotIn("three", heading["excerpt"])


class Diagnostics(unittest.TestCase):
    def diagnose(self, **texts):
        paths = {name.replace("__", "/") + ".md": text for name, text in texts.items()}
        records = [{"role": "FUNCTIONAL_AUTHORITY", "path": path, "status": "READ"} for path in paths]
        return sources.authority_diagnostics(records, paths, sources.index_authority(records, paths))

    def test_a_fully_indexed_authority_says_nothing(self):
        self.assertEqual(self.diagnose(a__spec=BULLET), {})

    def test_a_source_without_identifiers_differs_from_one_not_recognized(self):
        found = self.diagnose(a="Orders are kept for five years.\n", b="Order\n\nBR-07, see the policy.\n")
        state = {e["source"]: e["state"] for e in found["sources"]}
        self.assertEqual(state, {"a.md": "NO_IDENTIFIERS", "b.md": "IDENTIFIERS_NOT_RECOGNIZED"})
        self.assertEqual(found["indexed"], 0)
        self.assertIn("zero", found["note"].lower())

    def test_short_codes_are_suggested_and_the_suggestion_works(self):
        text = "- R1. O membro reserva\n- R2. O membro cancela\n- R3. O zelador cancela\n"
        found = self.diagnose(a=text)
        hint = found["sources"][0]["possible_identifiers"]
        self.assertEqual(hint["examples"], ["R1", "R2", "R3"])
        self.assertIn("id_pattern", found["note"])
        self.assertEqual(len(sources.extract_identifiers(text, "a.md", hint["id_pattern"])), 3)
        self.assertTrue(sources.identifier_mentioned("R1", ["cobre a regra R1"]))
        two = self.diagnose(a="- A4. folha\n- B5. folha\n")
        self.assertNotIn("possible_identifiers", two["sources"][0])

    def test_identifiers_cited_but_never_defined_are_named_with_their_line(self):
        found = self.diagnose(a__spec=BULLET + "\nApplies BR-09 and UTF-8.\n")
        self.assertEqual(found["cited_not_defined"], [{"identifier": "BR-09", "source": "a/spec.md", "line": 5}])

    def test_an_identifier_after_the_first_column_is_reported_not_guessed(self):
        found = self.diagnose(a="| Priority | ID | Rule |\n|---|---|---|\n| Must | FR-003 | Export the report |\n")
        self.assertEqual(found["cited_not_defined"][0]["identifier"], "FR-003")

    def test_a_repeated_identifier_is_listed_for_a_decision(self):
        found = self.diagnose(a__spec=BULLET, b__spec=TABLE)
        self.assertEqual(found["identity_to_confirm"],
                         [{"identifier": "b/FR-001", "source": "b/spec.md", "line": 5, "also_defined_as": ["FR-001"]}])

    def test_requirements_stated_by_name_are_listed_with_their_change(self):
        text = ("# Auth\n\n### Requirement: Login\nThe system SHALL issue a token.\n\n## ADDED Requirements\n\n"
                "### Requirement: Session expiry\nThe system MUST expire idle sessions.\n#### Scenario: Idle\n- THEN out\n\n"
                "## REMOVED Requirements\n\n### Requirement: Remember me\n\n## Notes\n\n### Requirement: Audit\nLog it.\n\n"
                "```\n### Requirement: sample in code\n```\n")
        records = [{"path": "auth.md", "role": "FUNCTIONAL_AUTHORITY", "status": "READ"}]
        report = sources.authority_diagnostics(records, {"auth.md": text}, [])
        self.assertEqual([("Login", None), ("Session expiry", "ADDED"), ("Remember me", "REMOVED"), ("Audit", None)],
                         [(r["title"], r.get("change")) for r in report["sources"][0]["named_requirements"]])
        self.assertIn("no longer required", report["note"])
        coded = "### Requirement: FR-001 Login\nThe system SHALL issue a token.\n"
        listed = sources.authority_diagnostics(records, {"auth.md": coded}, [])
        self.assertEqual(["FR-001 Login"], [r["title"] for r in listed["sources"][0]["named_requirements"]])

    def test_a_gap_the_author_marked_is_listed_even_when_everything_is_indexed(self):
        text = "- **FR-006**: System MUST sign users in via [NEEDS CLARIFICATION: method not specified]\n"
        records = [{"path": "spec.md", "role": "FUNCTIONAL_AUTHORITY", "status": "READ"}]
        index = sources.index_authority(records, {"spec.md": text})
        report = sources.authority_diagnostics(records, {"spec.md": text}, index)
        self.assertEqual([{"source": "spec.md", "line": 1, "text": "method not specified"}], report["open_markers"])
        self.assertEqual([], report["sources"])

    def test_unread_authority_is_named(self):
        records = [{"role": "FUNCTIONAL_AUTHORITY", "path": "scan.pdf", "status": "PENDING_NATIVE_READING"}]
        found = sources.authority_diagnostics(records, {}, [])
        self.assertEqual(found["sources"][0]["state"], "NO_TEXT_YET")


class WorkOrder(unittest.TestCase):
    def start(self, files):
        workspace = Path(tempfile.mkdtemp())
        for name, text in files.items():
            (workspace / name).parent.mkdir(parents=True, exist_ok=True)
            (workspace / name).write_text(text, encoding="utf-8")
        chosen = [{"path": str(workspace / name), "role": "FUNCTIONAL_AUTHORITY"} for name in files]
        run = pipeline.start_run(workspace=workspace, sources_selected=chosen, artifact_root=workspace / "out",
                                 run_id="identity", reading={"strategy": "SEQUENTIAL"})
        return json.loads(Path(run["work_order"]).read_text(encoding="utf-8"))

    def test_the_design_work_order_shows_the_doubt_and_both_rules(self):
        order = self.start({"specs/a/spec.md": BULLET, "specs/b/spec.md": TABLE})
        self.assertEqual({e["identifier"] for e in order["authority_identifiers"]}, {"FR-001", "b/FR-001"})
        self.assertEqual(order["authority_diagnostics"]["identity_to_confirm"][0]["identifier"], "b/FR-001")

    def test_a_clean_run_has_no_new_field(self):
        self.assertNotIn("authority_diagnostics", self.start({"specs/a/spec.md": BULLET}))


if __name__ == "__main__":
    unittest.main()
