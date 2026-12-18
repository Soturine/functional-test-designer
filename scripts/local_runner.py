#!/usr/bin/env python3
"""Run a run's model stages with a model behind an OpenAI-compatible chat endpoint (section P).

Provider-neutral: Ollama, llama.cpp `llama-server`, LM Studio, vLLM and other runtimes that serve
`POST <endpoint>/chat/completions` work the same way, with whatever model they serve (Gemma,
Qwen, Llama, ...). FTD does not install, download, start or choose a runtime or a model.

What stays the same: each stage's input is the bounded packet of `stage_packet.py`, and each answer
goes through the run's own validation (`pipeline.submit_stage`): first as a preflight that records
nothing, then for real. Rejected answers get the validation errors back, a bounded number of times;
an answer that never passes is reported as rejected and nothing is recorded. What ran is recorded
truthfully: the model the endpoint names, and the token counts it reports.

Privacy (LOCAL-C08): only a loopback endpoint is accepted unless the user explicitly authorizes
another one with --allow-remote-endpoint. The packet holds the run's source snapshots, so sending
it anywhere else is the user's decision, never a fallback.
"""
from __future__ import annotations

import argparse
import ipaddress
import json
import re
import sys
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path
from typing import Any, Callable

SCRIPT_DIR = Path(__file__).resolve().parent
if str(SCRIPT_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPT_DIR))

import execution_policy  # noqa: E402
import pipeline  # noqa: E402
import stage_packet  # noqa: E402
from common import StageError, read_json  # noqa: E402

SYSTEM = ("You are the model of one stage of the Functional Test Designer. Follow the contract exactly, use only "
          "the given sources as evidence, and answer with one JSON object and nothing else.")
MAX_FEEDBACK_CHARS = 12000


class RunnerError(ValueError):
    def __init__(self, code: str, message: str) -> None:
        super().__init__(f"{code}: {message}")
        self.code = code


def check_endpoint(endpoint: str, allow_remote: bool = False) -> str:
    parsed = urllib.parse.urlparse(endpoint)
    if parsed.scheme not in {"http", "https"} or not parsed.hostname:
        raise RunnerError("ENDPOINT_INVALID", f"{endpoint!r} is not an http(s) URL")
    host = parsed.hostname
    try:
        loopback = ipaddress.ip_address(host).is_loopback
    except ValueError:
        loopback = host == "localhost"
    if not loopback and not allow_remote:
        raise RunnerError("ENDPOINT_NOT_LOCAL", f"{host} is not this machine; the packet holds your sources, so "
                                                "another endpoint needs --allow-remote-endpoint")
    return endpoint.rstrip("/")


def http_transport(endpoint: str, body: dict[str, Any], timeout: float) -> dict[str, Any]:
    request = urllib.request.Request(f"{endpoint}/chat/completions", data=json.dumps(body).encode("utf-8"),
                                     headers={"Content-Type": "application/json"}, method="POST")
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:  # noqa: S310 (checked endpoint)
            return json.loads(response.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:
        raise RunnerError("ENDPOINT_ERROR", f"HTTP {exc.code}: {exc.read().decode('utf-8', 'replace')[:500]}") from exc
    except (urllib.error.URLError, TimeoutError, OSError) as exc:
        raise RunnerError("ENDPOINT_UNREACHABLE", f"{endpoint}: {exc}") from exc


def answer_object(content: str) -> dict[str, Any]:
    """The JSON object of an answer; a fenced block is accepted, anything else is a format error."""
    text = content.strip()
    fenced = re.fullmatch(r"```(?:json)?\s*(.*?)\s*```", text, re.S)
    value = json.loads(fenced.group(1) if fenced else text)
    if not isinstance(value, dict):
        raise ValueError("the answer is JSON but not an object")
    return value


def run_stage(run_dir: Path, endpoint: str, model: str, *, attempts: int = 3, timeout: float = 900,
              json_mode: bool = True, max_chars: int | None = None,
              transport: Callable[[str, dict[str, Any], float], dict[str, Any]] = http_transport) -> dict[str, Any]:
    packet = stage_packet.build(run_dir, max_chars)
    stage = packet["stage"]
    messages = [{"role": "system", "content": SYSTEM}, {"role": "user", "content": stage_packet.as_prompt(packet)}]
    usage = {"input_tokens": 0, "output_tokens": 0}
    reported_usage, served_by, errors = False, model, []
    for attempt in range(1, attempts + 1):
        body = {"model": model, "messages": messages, "temperature": 0,
                **({"response_format": {"type": "json_object"}} if json_mode else {})}
        response = transport(endpoint, body, timeout)
        if isinstance(response.get("usage"), dict):
            reported_usage = True
            usage["input_tokens"] += int(response["usage"].get("prompt_tokens") or 0)
            usage["output_tokens"] += int(response["usage"].get("completion_tokens") or 0)
        if isinstance(response.get("model"), str) and execution_policy._MODEL.match(response["model"]):
            served_by = response["model"]
        try:
            content = response["choices"][0]["message"]["content"] or ""
        except (KeyError, IndexError, TypeError):
            raise RunnerError("ENDPOINT_RESPONSE", "the endpoint did not return a chat completion") from None
        try:
            payload = answer_object(content)
            pipeline.submit_stage(run_dir, stage, payload, check=True)
        except (ValueError, StageError) as exc:  # JSON errors are ValueErrors too
            errors = getattr(exc, "errors", None) or [str(exc)]
            feedback = "\n- ".join(errors)[:MAX_FEEDBACK_CHARS]
            messages += [{"role": "assistant", "content": content},
                         {"role": "user", "content": f"The {stage} payload was rejected. Fix every problem and "
                                                     f"answer with the complete corrected JSON object:\n- {feedback}"}]
            continue
        execution = {"model": served_by, "agents": 1, **(usage if reported_usage else {})}
        result = pipeline.submit_stage(run_dir, stage, payload, execution=execution)
        return {"stage": stage, "status": "RECORDED", "attempts": attempt, "executed_by": served_by,
                "usage": {**usage, "source": "HOST_REPORTED"} if reported_usage else None,
                "next_stage": result["next_stage"]}
    return {"stage": stage, "status": "REJECTED", "attempts": attempts, "executed_by": served_by,
            "errors": errors[:60], "recorded": False}


def run(run_dir: Path, endpoint: str, model: str, *, allow_remote: bool = False, **options: Any) -> dict[str, Any]:
    endpoint = check_endpoint(endpoint, allow_remote)
    stages = []
    while read_json(Path(run_dir) / "run-state.json").get("next_stage") in stage_packet.MODEL_STAGES:
        outcome = run_stage(Path(run_dir), endpoint, model, **options)
        stages.append(outcome)
        if outcome["status"] != "RECORDED":
            break
    state = read_json(Path(run_dir) / "run-state.json")
    return {"stages": stages, "next_stage": state.get("next_stage"),
            "next": "python scripts/pipeline.py finalize --run <run>" if state.get("next_stage") == "finalize" else None}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Run a run's model stages with a model behind an OpenAI-compatible "
                                                 "chat endpoint (local by default)")
    parser.add_argument("--run", required=True, type=Path)
    parser.add_argument("--endpoint", default="http://127.0.0.1:11434/v1",
                        help="OpenAI-compatible base URL (default: Ollama on this machine)")
    parser.add_argument("--model", required=True, help="the model name the runtime serves, e.g. qwen2.5:7b")
    parser.add_argument("--attempts", type=int, default=3, help="answers per stage, including corrections")
    parser.add_argument("--timeout", type=float, default=900)
    parser.add_argument("--no-json-mode", action="store_true", help="for runtimes without response_format")
    parser.add_argument("--max-chars", type=int, help="refuse a stage packet larger than this")
    parser.add_argument("--allow-remote-endpoint", action="store_true",
                        help="authorize a non-local endpoint: the stage packets (your sources) are sent to it")
    args = parser.parse_args(argv)
    try:
        result = run(args.run, args.endpoint, args.model, allow_remote=args.allow_remote_endpoint,
                     attempts=args.attempts, timeout=args.timeout, json_mode=not args.no_json_mode,
                     max_chars=args.max_chars)
    except (RunnerError, stage_packet.PacketError, OSError, ValueError) as exc:
        print(json.dumps({"errors": [str(exc)]}, indent=2, ensure_ascii=False))
        return 1
    print(json.dumps(result, indent=2, ensure_ascii=False))
    return 0 if all(s["status"] == "RECORDED" for s in result["stages"]) else 3


if __name__ == "__main__":
    raise SystemExit(main())
