"""Documentation contracts: the quick start uses public commands only, and every document
agrees that /ftd-azure is local while only /ftd-azure-publish can write remotely."""

from __future__ import annotations

import re
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

import workflow  # noqa: E402


def read(name: str) -> str:
    return (ROOT / name).read_text(encoding="utf-8")


# The English README and its Portuguese translation, with the heading that ends each quick start.
READMES = {"README.md": "## Advanced", "README.pt-BR.md": "## Avançado"}


class ReadmeTests(unittest.TestCase):
    def test_every_public_command_is_explained(self) -> None:
        for name in READMES:
            readme = read(name)
            for intent in workflow.INTENTS:
                with self.subTest(document=name, intent=intent):
                    self.assertIn(f"/{intent}", readme)

    def test_the_quick_start_uses_only_public_commands(self) -> None:
        for name, advanced in READMES.items():
            with self.subTest(document=name):
                readme = read(name)
                self.assertIn(advanced, readme)
                before_advanced = readme.split(advanced, 1)[0]
                self.assertNotIn("python scripts/", before_advanced)
                lines = re.findall(r"^/[a-z-]+.*$", before_advanced, re.MULTILINE)
                self.assertTrue(lines)
                # `/ftd --adr <folder>` is the public form of ftd-adr; any other line must start with an intent.
                self.assertEqual(set(), {workflow.exact_alias(line) or line for line in lines} - set(workflow.INTENTS))

    def test_output_dir_and_run_id_are_explained(self) -> None:
        for name in READMES:
            with self.subTest(document=name):
                self.assertIn("--output-dir ./ftd-output", read(name))
                self.assertIn(".ftd/runs/<run-id>/", read(name))


class AzureSafetyAgreementTests(unittest.TestCase):
    DOCS = ("README.md", "README.pt-BR.md", "SKILL.md", "entrypoints/azure.md", "entrypoints/azure-publish.md", "references/workflow.md")

    def test_every_document_keeps_ftd_azure_local(self) -> None:
        self.assertIn("No — it never connects", read("README.md"))
        self.assertIn("Não — nunca se conecta", read("README.pt-BR.md"))
        self.assertIn("never contacts Azure DevOps", read("SKILL.md"))
        self.assertIn("never calls Azure", read("entrypoints/azure.md"))
        self.assertIn("`/ftd-azure` never connects", read("references/workflow.md"))

    def test_publication_is_explicit_and_approval_gated_everywhere(self) -> None:
        for name in (*READMES, "SKILL.md", "entrypoints/azure-publish.md", "references/workflow.md"):
            text = read(name)
            with self.subTest(document=name):
                self.assertIn("/ftd-azure-publish", text)
                self.assertRegex(text, r"PUBLISH <proje[ct]+o?> / <pla[no]+>")

    def test_the_manual_import_is_documented_as_local_and_duplicate_safe(self) -> None:
        for name, (heading, warning) in {
                "README.md": ("### Manual Azure DevOps import",
                              "**Blank ID = new Test Case. Existing ID = update of that Test Case.**"),
                "README.pt-BR.md": ("### Importação manual no Azure DevOps",
                                    "**ID em branco = Test Case novo. ID existente = atualização desse Test Case.**")}.items():
            text = read(name)
            with self.subTest(document=name):
                for phrase in (heading, warning, "--manual-import --fresh-target", "--existing-azure-export",
                               "--allow-create", "suite-order.md", "secondary-suite-placements.csv", "[REVIEW]"):
                    self.assertIn(phrase, text)
        self.assertIn("never by title", read("entrypoints/azure.md"))

    def test_examples_contain_no_real_targets_or_credentials(self) -> None:
        for name in (*self.DOCS, "docs/instructions.md"):
            text = read(name)
            with self.subTest(document=name):
                for url in re.findall(r"https://dev\.azure\.com/\S*", text):
                    self.assertRegex(url, r"<[^>]+>")
                self.assertIsNone(re.search(r"(?i)\b(?:pat|token|password)\s*[=:]\s*[A-Za-z0-9]{12,}", text))


class InstructionsTemplateTests(unittest.TestCase):
    def test_the_template_is_short_generic_and_self_explaining(self) -> None:
        text = read("docs/instructions.md")
        self.assertLess(len(text.splitlines()), 80)
        for phrase in ("free-form", "guidance, not authority", "never force a Test Case", "overrides this file",
                       "/ftd-gen --input-file"):
            self.assertIn(phrase, text)


class PostGenerationDocsTests(unittest.TestCase):
    def test_follow_up_actions_are_documented_as_free_form_and_local(self) -> None:
        readme, skill, template = read("README.md"), read("SKILL.md"), read("docs/instructions.md")
        self.assertIn("## After the run\n- run chaos\n- convert to Azure", readme.replace("\r\n", "\n"))
        self.assertIn("`/ftd-azure-publish` never runs automatically", readme)
        translation = read("README.pt-BR.md")
        self.assertIn("## Depois da run\n- fazer chaos\n- converter azure", translation.replace("\r\n", "\n"))
        self.assertIn("`/ftd-azure-publish` nunca roda sozinho", translation)
        self.assertIn("Any Azure wording means the local export", skill)
        self.assertIn("publishing to Azure DevOps is never automatic", template)



class RepositoryLayoutTests(unittest.TestCase):
    ROOT_FILES = {"AGENTS.md", "README.md", "README.pt-BR.md", "SKILL.md", "CHANGELOG.md", "LICENSE", "ATTRIBUTION.md", "VERSION", "requirements.txt",
                  ".gitignore"}

    @staticmethod
    def _is_worktree_pointer(path: Path) -> bool:
        """In a linked worktree `.git` is a one-line `gitdir:` pointer file, not a directory."""
        if path.name != ".git" or path.stat().st_size > 4096:
            return False
        return path.read_text(encoding="utf-8", errors="replace").startswith("gitdir:")

    def test_the_root_holds_only_current_entry_point_files(self) -> None:
        files = {p.name for p in ROOT.iterdir() if p.is_file() and not self._is_worktree_pointer(p)}
        self.assertEqual(set(), files - self.ROOT_FILES)
        self.assertFalse(list(ROOT.glob("MIGRATION-*.md")))
        self.assertFalse((ROOT / "SIMPLIFICATION_REPORT.md").exists())

    def test_historical_documents_are_kept_and_indexed(self) -> None:
        index = read("docs/migrations/README.md")
        for version in ("v2.2", "v2.2.1", "v2.2.2", "v2.3.0"):
            self.assertTrue((ROOT / "docs" / "migrations" / f"{version}.md").is_file())
            self.assertIn(f"({version}.md)", index)
        self.assertTrue((ROOT / "docs" / "history" / "v2.3-simplification-report.md").is_file())

    def test_no_document_or_script_points_at_the_old_root_paths(self) -> None:
        stale = re.compile(r"MIGRATION-v2|SIMPLIFICATION_REPORT")
        for path in [*ROOT.glob("*.md"), *(ROOT / "docs").rglob("*.md"), *(ROOT / "references").glob("*.md"),
                     *(ROOT / "entrypoints").glob("*.md"), *(ROOT / "scripts").rglob("*.py")]:
            with self.subTest(path=path.relative_to(ROOT).as_posix()):
                self.assertIsNone(stale.search(path.read_text(encoding="utf-8")))

    def test_every_relative_markdown_link_resolves(self) -> None:
        link = re.compile(r"\]\(([^)\s]+)\)")
        folders = (ROOT, ROOT / "docs", ROOT / "references", ROOT / "entrypoints")
        documents = {p for folder in folders for p in (folder.rglob("*.md") if folder != ROOT else folder.glob("*.md"))}
        for document in sorted(documents):
            for target in link.findall(document.read_text(encoding="utf-8")):
                if re.match(r"[a-z]+:", target) or target.startswith("#"):
                    continue
                with self.subTest(document=document.relative_to(ROOT).as_posix(), link=target):
                    self.assertTrue((document.parent / target.split("#", 1)[0]).exists())


class CurrentRunDocsTests(unittest.TestCase):
    def test_docs_explain_the_current_run_and_keep_both_examples(self) -> None:
        for name in READMES:
            readme = read(name)
            with self.subTest(document=name):
                self.assertIn(".ftd/current-run.json", readme)
                self.assertRegex(readme.replace("\r\n", "\n"), r"/ftd-azure\n(```|~~~)")
                self.assertIn("/ftd-azure --run <run-id>", readme)
        for name in ("SKILL.md", "references/workflow.md", "entrypoints/chaos.md", "entrypoints/azure.md",
                     "entrypoints/azure-publish.md", "entrypoints/check.md", "entrypoints/render.md"):
            with self.subTest(document=name):
                self.assertIn("current", read(name))
                self.assertIn("--run", read(name))


if __name__ == "__main__":
    unittest.main()
