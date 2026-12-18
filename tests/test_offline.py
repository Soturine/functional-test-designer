"""LOCAL-C08: the generation runtime can run offline. Only the Azure DevOps integration and the
opt-in local runner (loopback by default) may open a network connection, and only fixed local commands may be spawned. A static guard over every
runtime module, so a new outbound path cannot arrive unnoticed."""

from __future__ import annotations

import ast
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SCRIPTS = ROOT / "scripts"
NETWORK = {"socket", "ssl", "urllib", "http", "ftplib", "smtplib", "poplib", "imaplib", "telnetlib", "xmlrpc",
           "asyncio", "webbrowser", "requests", "httpx", "aiohttp", "urllib3", "websocket", "websockets"}
# the only modules allowed to reach the network, and why
NETWORK_ALLOWED = {"integrations/azure_devops.py": "explicit, approved Azure DevOps publication",
                   "local_runner.py": "the chat endpoint the user names; loopback unless --allow-remote-endpoint"}
# the only modules allowed to spawn a process, and the fixed commands they run
SPAWN_ALLOWED = {"common.py": "git rev-parse / git status for provenance",
                 "integrations/azure_devops.py": "az account get-access-token (Azure CLI credential)",
                 "host_resources.py": "nvidia-smi --query-gpu (read-only, 5 s timeout)"}


# importlib parts that only inspect installed distributions (doctor.py) and never load code
INSPECTION_ONLY = {"importlib.metadata", "importlib.util"}


def _root(module: str) -> str:
    return module if module in INSPECTION_ONLY else module.split(".")[0]


def imported_roots(path: Path) -> set[str]:
    tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
    roots = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            roots |= {_root(alias.name) for alias in node.names}
        elif isinstance(node, ast.ImportFrom) and node.module and not node.level:
            roots.add(_root(node.module))
        elif isinstance(node, ast.Call) and (getattr(node.func, "id", None) == "__import__"
                                             or getattr(node.func, "attr", None) == "import_module"):
            roots.add("__import__")
    return roots


class OfflineRuntimeTests(unittest.TestCase):
    def modules(self) -> list[tuple[str, set[str]]]:
        return [(path.relative_to(SCRIPTS).as_posix(), imported_roots(path)) for path in sorted(SCRIPTS.rglob("*.py"))]

    def test_only_the_azure_integration_can_reach_the_network(self) -> None:
        offenders = {name: sorted(roots & NETWORK) for name, roots in self.modules()
                     if roots & NETWORK and name not in NETWORK_ALLOWED}
        self.assertEqual({}, offenders)

    def test_only_fixed_local_commands_are_spawned(self) -> None:
        offenders = [name for name, roots in self.modules()
                     if roots & {"subprocess", "multiprocessing", "pty"} and name not in SPAWN_ALLOWED]
        self.assertEqual([], offenders)
        self.assertNotIn("os.system(", "".join(p.read_text(encoding="utf-8") for p in SCRIPTS.rglob("*.py")))

    def test_no_module_imports_by_computed_name(self) -> None:
        self.assertEqual([], [name for name, roots in self.modules() if "__import__" in roots or "importlib" in roots])

    def test_import_inspection_is_limited_to_the_environment_check(self) -> None:
        self.assertEqual(["doctor.py"], [name for name, roots in self.modules() if roots & INSPECTION_ONLY])
        source = (SCRIPTS / "doctor.py").read_text(encoding="utf-8")
        self.assertNotIn("import_module", source)

    def test_the_guard_sees_computed_imports(self) -> None:
        with tempfile.TemporaryDirectory() as folder:
            sample = Path(folder) / "probe.py"
            sample.write_text("import importlib\nimportlib.import_module('x')\n", encoding="utf-8")
            self.assertTrue({"importlib", "__import__"} <= imported_roots(sample))


if __name__ == "__main__":
    unittest.main()
