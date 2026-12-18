"""Section P: the provider-neutral local path, qualified for TRANSPORT ONLY. A fake
OpenAI-compatible server on loopback returns canned answers; it proves the request, the
correction loop, the validation gate and truthful attribution, never that any real model (Gemma,
Qwen, Llama, ...) can produce an accepted stage. That needs a real runtime (ledger S.9: BLOCKED)."""

from __future__ import annotations

import json
import sys
import threading
import unittest
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
sys.path.insert(0, str(ROOT / "tests"))

import local_runner  # noqa: E402
from support import PackRun  # noqa: E402


class FakeEndpoint:
    """Answers each chat request with the next canned content; records the requests."""

    def __init__(self, answers):
        self.answers, self.requests = list(answers), []
        owner = self

        class Handler(BaseHTTPRequestHandler):
            def do_POST(self):  # noqa: N802
                body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
                owner.requests.append((self.path, body))
                content = owner.answers.pop(0)(body) if owner.answers else "{}"
                data = json.dumps({"model": "fake-model:1b", "choices": [{"message": {"content": content}}],
                                   "usage": {"prompt_tokens": 100, "completion_tokens": 10}}).encode()
                self.send_response(200)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(data)))
                self.end_headers()
                self.wfile.write(data)

            def log_message(self, *args):
                pass

        self.server = HTTPServer(("127.0.0.1", 0), Handler)
        self.url = f"http://127.0.0.1:{self.server.server_port}/v1"
        threading.Thread(target=self.server.serve_forever, daemon=True).start()

    def close(self):
        self.server.shutdown()
        self.server.server_close()


class LocalRunnerTransportTests(unittest.TestCase):
    def setUp(self) -> None:
        self.pack_run = PackRun("saas-accounts")
        self.addCleanup(self.pack_run.close)
        self.pack_run.start()
        self.stages = self.pack_run.pack["stages"]

    def endpoint(self, answers) -> FakeEndpoint:
        fake = FakeEndpoint(answers)
        self.addCleanup(fake.close)
        return fake

    def test_a_rejected_answer_gets_its_errors_back_and_the_accepted_one_is_recorded_truthfully(self) -> None:
        answers = [lambda body: "not json",
                   lambda body: "```json\n" + json.dumps(self.stages["design"]) + "\n```",
                   lambda body: json.dumps(self.stages["expansion"]),
                   lambda body: json.dumps(self.stages["procedures"])]
        fake = self.endpoint(answers)
        result = local_runner.run(self.pack_run.run_dir, fake.url, "qwen2.5:7b")
        self.assertEqual(["RECORDED"] * 3, [s["status"] for s in result["stages"]])
        self.assertEqual("finalize", result["next_stage"])
        self.assertEqual(2, result["stages"][0]["attempts"])
        path, second = fake.requests[1]
        self.assertEqual("/v1/chat/completions", path)
        self.assertIn("was rejected", second["messages"][-1]["content"])  # the error went back to the model
        self.assertEqual({"type": "json_object"}, second["response_format"])
        state = json.loads((self.pack_run.run_dir / "run-state.json").read_text(encoding="utf-8"))
        self.assertEqual({"model": "fake-model:1b", "agents": 1, "requested": "inherit",
                          "usage": {"input_tokens": 200, "output_tokens": 20, "source": "HOST_REPORTED"}},
                         state["stage_execution"]["design"])  # the model the endpoint named, not the one asked for

    def test_an_answer_that_never_passes_records_nothing(self) -> None:
        fake = self.endpoint([lambda body: json.dumps({"tests": []})] * 2)
        result = local_runner.run(self.pack_run.run_dir, fake.url, "llama3.1:8b", attempts=2)
        self.assertEqual(("REJECTED", False), (result["stages"][0]["status"], result["stages"][0]["recorded"]))
        self.assertEqual("design", result["next_stage"])
        self.assertFalse((self.pack_run.run_dir / "stages" / "design.result.json").exists())

    def test_only_this_machine_unless_explicitly_authorized(self) -> None:
        for url in ("http://10.0.0.5:11434/v1", "https://api.example.com/v1"):
            with self.subTest(url), self.assertRaises(local_runner.RunnerError) as caught:
                local_runner.run(self.pack_run.run_dir, url, "gemma2:9b")
            self.assertEqual("ENDPOINT_NOT_LOCAL", caught.exception.code)
        self.assertEqual("http://[::1]:8080/v1", local_runner.check_endpoint("http://[::1]:8080/v1/"))
        self.assertEqual("https://api.example.com/v1", local_runner.check_endpoint("https://api.example.com/v1", True))


if __name__ == "__main__":
    unittest.main()
