"""PM-37: the FTD metadata block can be written one key per line instead of one long JSON line.
It is opt-in at prepare, so published bytes and hashes stay as they were by default; every reader
gets the same data back, escaped literals included, and read-back verifies."""
from __future__ import annotations

import io
import json
import re
import unittest
from contextlib import redirect_stdout
from unittest import mock

from test_azure_publish import FakeAzure, TARGET, PublisherTestCase  # first: it puts scripts/ on the path
from integrations import azure_devops as ado
import azure_publish as pub

PAYLOAD = {"ftd_id": "TC-001", "title": 'Rejects <script> & "quotes"', "status": "READY",
           "steps": [{"action": "Open the page.", "expected_result": "It loads."}]}


def metadata_lines(description: str) -> list[str]:
    block = re.search(r"<pre>FTD_METADATA_V1 (.*?)</pre>", description, re.S).group(1)
    return block.splitlines()


class WrappedMetadataTests(unittest.TestCase):
    def test_default_bytes_are_unchanged_and_wrapping_is_lossless(self) -> None:
        compact = ado.work_item_fields(PAYLOAD, "tc-001")["System.Description"]
        wrapped = ado.work_item_fields({**PAYLOAD, "wrapped_metadata": True}, "tc-001")["System.Description"]
        self.assertEqual(1, len(metadata_lines(compact)))
        lines = metadata_lines(wrapped)
        self.assertGreater(len(lines), 3)
        self.assertLess(max(map(len, lines)), max(map(len, metadata_lines(compact))))
        self.assertEqual(ado.read_ftd_metadata(compact), ado.read_ftd_metadata(wrapped))
        self.assertNotIn("<script>", wrapped.split("<pre>FTD_METADATA_V1", 1)[1])  # still escaped
        # everything outside the block is identical
        self.assertEqual(compact.split("<h3>FTD metadata</h3>")[0], wrapped.split("<h3>FTD metadata</h3>")[0])


class WrappedMetadataPublicationTests(PublisherTestCase):
    def test_opt_in_at_prepare_and_read_back_verifies(self) -> None:
        self.prepare()
        default = json.loads(self.plan_path().read_text(encoding="utf-8"))
        self.assertFalse(any(o["payload"].get("wrapped_metadata") for o in default["operations"]["test_cases"]))
        azure = FakeAzure()
        pub.prepare(self.run.run_dir, TARGET, azure, wrapped_metadata=True)
        self.assertEqual("APPLIED", pub.apply(self.plan_path(), azure, approved=True)["status"])
        self.assertEqual("VERIFIED", pub.verify(self.plan_path(), azure)["status"])
        description = next(iter(azure.items.values()))["fields"]["System.Description"]
        self.assertGreater(len(metadata_lines(description)), 3)
        self.assertIsNotNone(ado.read_ftd_metadata(description))

    def test_the_cli_refuses_it_outside_prepare(self) -> None:
        out = io.StringIO()
        with mock.patch.object(pub, "remote_for", side_effect=AssertionError("no remote")), redirect_stdout(out):
            code = pub.main(["--apply", str(self.plan_path()), "--wrapped-metadata"])
        self.assertEqual((1, True), (code, "OPTIONS_REQUIRE_PREPARE" in out.getvalue()))


if __name__ == "__main__":
    unittest.main()
