"""T12 (addendum rev. 2): the optional offline panel is a view of profiles.py, never a second contract.
Every combination it offers must reproduce, through the real CLI and instructions paths, the profile
the panel shows; nothing in it may reach the network."""
from __future__ import annotations

import json
import re
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

import execution_selection  # noqa: E402
import handoff  # noqa: E402
import instructions  # noqa: E402
import panel  # noqa: E402
import profiles  # noqa: E402
import workflow  # noqa: E402


def embedded(page: str) -> dict:
    match = re.search(r'<script type="application/json" id="ftd-data">(.*?)</script>', page, re.S)
    return json.loads(match.group(1).replace("<\\/", "</"))


class PanelDriftTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.page = panel.render()
        cls.data = embedded(cls.page)

    def test_every_preset_axis_value_and_selection_is_offered_and_explained(self) -> None:
        self.assertEqual({"", *profiles.PRESETS}, set(panel.PRESET_NOTES))
        self.assertEqual(set(profiles.AXES), set(panel.AXIS_NOTES))
        for axis, values in (("granularity", profiles.GRANULARITIES), ("modality", profiles.MODALITIES),
                             ("design_scope", profiles.DESIGN_SCOPES)):
            self.assertEqual(set(values), set(panel.AXIS_NOTES[axis]))
            for value in values:
                self.assertIn(f'<option value="{value}">', self.page)
        self.assertEqual(set(execution_selection.MODES), set(panel.SELECTION_NOTES))
        self.assertEqual(set(execution_selection.MODES), set(self.data["selections"]))
        for name in profiles.PRESETS:
            self.assertIn(f'name="preset" id="preset-{name}" value="{name}"', self.page)

    def test_the_page_embeds_exactly_what_the_runtime_computes(self) -> None:
        combos = panel.combinations()
        self.assertEqual(len(combos), len(self.data["entries"]))
        for choice in combos:
            entry = self.data["entries"][panel.key(choice)]
            profile, provenance = profiles.layer(choice, None)
            self.assertEqual("/".join(profile[a] for a in profiles.AXES), entry["profile"])
            self.assertEqual([provenance[f"profile.{a}"] for a in profiles.AXES], entry["provenance"])
            guidance = profiles.guidance(profile)
            self.assertEqual(guidance["rules"] if guidance else panel.DEFAULT_RULES, self.data["rules"][entry["profile"]])
        self.assertEqual(self.page, panel.render())  # deterministic: nothing dated or random

    def test_every_copied_command_and_line_reproduces_the_shown_profile(self) -> None:
        """The bridge, not a mockup: the CLI line goes through workflow's own parser, and the
        instructions line through the request validation and precedence, to the same profile."""
        for choice in panel.combinations():
            entry = self.data["entries"][panel.key(choice)]
            argv = entry["cli"].split()
            self.assertEqual(["python", "scripts/workflow.py"], argv[:2])
            with mock.patch.object(workflow, "generate", return_value={}) as generate, mock.patch("sys.stdout"):
                workflow.main(argv[2:])
            explicit = generate.call_args.kwargs["explicit"]
            from_cli = instructions.effective_request({}, explicit, default_output_dir=Path("."))["profile"]
            self.assertEqual(entry["profile"], "/".join(from_cli[a] for a in profiles.AXES), entry["cli"])
            if entry["instructions"]:
                requested = json.loads(entry["instructions"].split(": ", 1)[1])
                self.assertEqual([], instructions.validate_request({"profile": requested}, None))
                from_file = instructions.effective_request({"profile": requested}, {}, default_output_dir=Path("."))
                self.assertEqual(entry["profile"], "/".join(from_file["profile"][a] for a in profiles.AXES))
            else:
                self.assertEqual(profiles.DEFAULT, profiles.layer(choice, None)[0])

    def test_every_handoff_command_parses_with_the_handoff_cli(self) -> None:
        for mode, command in self.data["selections"].items():
            argv = command.split()[2:]
            with mock.patch.object(handoff, "write_handoff", return_value=Path("h.json")) as write, mock.patch("sys.stdout"):
                handoff.main(argv)
            self.assertEqual(None if mode == "full" else mode, write.call_args.args[2])


class PanelSafetyTests(unittest.TestCase):
    def test_the_page_cannot_reach_anything(self) -> None:
        page = panel.render()
        self.assertIn("default-src 'none'", page)
        self.assertNotRegex(page, r"(?i)(src|href)\s*=\s*[\"']?(https?:|//)")
        self.assertNotRegex(page, r"(?i)\b(fetch|XMLHttpRequest|WebSocket|sendBeacon|EventSource)\s*\(")
        self.assertNotIn("innerHTML", page)  # embedded text is only ever set as text
        self.assertEqual(1, page.count('id="ftd-data"'))

    def test_the_command_writes_one_file_and_changes_nothing_else(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            target = Path(tmp) / "sub" / "panel.html"
            with mock.patch("sys.stdout"):
                self.assertEqual(0, panel.main(["--output", str(target)]))
            self.assertEqual([target], [p for p in Path(tmp).rglob("*") if p.is_file()])
            self.assertEqual(panel.render(), target.read_text(encoding="utf-8"))


if __name__ == "__main__":
    unittest.main()
