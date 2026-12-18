"""PM-24: logs are text sources; an encoding named by a byte-order mark is honored, UTF-8 reads
exactly as before, and bytes that only Latin-1 would "decode" into NUL-laden text are refused."""

from __future__ import annotations

import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

import sources  # noqa: E402

TEXT = "Login falhou: usuário bloqueado\nRetry ok — 3 tentativas\n"


class TextDecodingTests(unittest.TestCase):
    def test_utf8_reads_exactly_as_read_text_did(self) -> None:
        raw = TEXT.replace("\n", "\r\n").encode("utf-8")
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "a.txt"
            path.write_bytes(raw)
            self.assertEqual((path.read_text(encoding="utf-8"), "UTF-8 text"), sources.decode_text(raw))
        self.assertEqual(("caf\xe9\n", "Latin-1 text"), sources.decode_text(b"caf\xe9\r\n"))

    def test_a_byte_order_mark_names_the_encoding(self) -> None:
        for codec, label in (("utf-16-le", "UTF-16 text"), ("utf-16-be", "UTF-16 text"), ("utf-32-le", "UTF-32 text")):
            mark = {"utf-16-le": b"\xff\xfe", "utf-16-be": b"\xfe\xff", "utf-32-le": b"\xff\xfe\x00\x00"}[codec]
            with self.subTest(codec):
                self.assertEqual((TEXT, label), sources.decode_text(mark + TEXT.encode(codec)))

    def test_nul_bytes_without_a_mark_are_refused_not_read_as_latin1(self) -> None:
        text, why = sources.decode_text(TEXT.encode("utf-16-le"))
        self.assertIsNone(text)
        self.assertIn("NUL bytes", why)

    def test_a_log_is_a_text_source(self) -> None:
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "migration.log"
            path.write_bytes(b"\xff\xfe" + TEXT.encode("utf-16-le"))
            self.assertIn(".log", sources.TEXT_EXTENSIONS)
            self.assertEqual((TEXT, "READ", "UTF-16 text"), sources._read(path)[:3])


if __name__ == "__main__":
    unittest.main()
