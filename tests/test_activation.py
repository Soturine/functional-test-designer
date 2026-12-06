"""Activation contract: what a host model sees when it chooses among installed skills.

A host picks a skill from its name and description alone. v2.6.0's description listed internal
mechanisms and lost plain "generate test cases from this document" requests to simpler skills in a
blind selection proxy (docs/v2.7.0/activation.md). These checks keep the description in the
words users use, within the Agent Skills limits, and keep a when-to-use description on every
command wrapper instead of a bare pointer to an entrypoint file."""

from __future__ import annotations

import re
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def frontmatter(path: Path) -> dict[str, str]:
    text = path.read_text(encoding="utf-8")
    match = re.match(r"---\n(.*?)\n---\n", text, re.S)
    if not match:
        return {}
    return dict(line.split(": ", 1) for line in match.group(1).splitlines() if ": " in line)


class SkillDescriptionTests(unittest.TestCase):
    def setUp(self) -> None:
        self.meta = frontmatter(ROOT / "SKILL.md")
        self.description = self.meta["description"]

    def test_name_and_description_respect_the_agent_skills_limits(self) -> None:
        self.assertEqual("functional-test-designer", self.meta["name"])
        self.assertRegex(self.meta["name"], r"^[a-z0-9]+(-[a-z0-9]+)*$")
        self.assertLessEqual(len(self.meta["name"]), 64)
        self.assertLessEqual(len(self.description), 1024)

    def test_the_description_says_what_and_when_in_the_users_words(self) -> None:
        text = self.description.casefold()
        for phrase in ("test cases", "test scenarios", "requirements", "user stories", "acceptance criteria",
                       "use when", "casos de teste", "azure devops test plans", "negative", "boundary",
                       "end-to-end", "update an existing suite"):
            with self.subTest(phrase=phrase):
                self.assertIn(phrase, text)

    def test_the_description_states_its_boundary(self) -> None:
        self.assertIn("Not for writing unit-test code", self.description)
        self.assertIn("only on explicit request", self.description)


class CommandWrapperTests(unittest.TestCase):
    def test_every_claude_command_says_when_to_use_it(self) -> None:
        for path in sorted((ROOT / ".claude" / "commands").glob("*.md")):
            with self.subTest(command=path.stem):
                description = frontmatter(path).get("description", "")
                self.assertGreater(len(description.split()), 8)
                self.assertNotIn("entrypoints/", description)

    def test_publication_wrappers_keep_their_safety_wording(self) -> None:
        commands = ROOT / ".claude" / "commands"
        self.assertIn("Never contacts Azure", frontmatter(commands / "ftd-azure.md")["description"])
        self.assertIn("only when the user explicitly asks", frontmatter(commands / "ftd-azure-publish.md")["description"])


if __name__ == "__main__":
    unittest.main()
