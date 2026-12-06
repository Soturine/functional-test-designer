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

import yaml

ROOT = Path(__file__).resolve().parents[1]
WRAPPERS = sorted((ROOT / ".claude" / "commands").glob("*.md"))


def _block(path: Path) -> str:
    match = re.match(r"---\n(.*?)\n---\n", path.read_text(encoding="utf-8"), re.S)
    return match.group(1) if match else ""


def frontmatter(path: Path) -> dict[str, str]:
    """Strict YAML, as a host parses it: a value that is not valid YAML (an unquoted `: `) makes
    the host drop the skill from the model's list silently, so it must fail here."""
    block = _block(path)
    return yaml.safe_load(block) if block else {}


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


class FrontmatterParsingTests(unittest.TestCase):
    """A real fresh-install dogfood (docs/v2.7.0/activation.md) found FTD missing from the model's
    skill list: the new description held an unquoted `: `, so the host could not parse it. Every
    frontmatter must be a YAML mapping whose values a naive `key: value` reader gets identically
    (not every host runs a YAML parser)."""

    def test_every_frontmatter_is_valid_yaml_and_reads_the_same_naively(self) -> None:
        for path in (ROOT / "SKILL.md", *WRAPPERS):
            with self.subTest(path.name):
                block = _block(path)
                self.assertTrue(block, "missing frontmatter")
                parsed = yaml.safe_load(block)
                self.assertIsInstance(parsed, dict)
                naive = dict(line.split(": ", 1) for line in block.splitlines() if ": " in line)
                for key, value in parsed.items():
                    self.assertIsInstance(value, str, key)
                    self.assertEqual(naive.get(key), value, f"{key} reads differently without a YAML parser")
                    self.assertNotIn(": ", value, f"{key} holds ': ', which a plain YAML value rejects")
                    self.assertNotIn(" #", value, f"{key} holds ' #', which YAML reads as a comment")


if __name__ == "__main__":
    unittest.main()
