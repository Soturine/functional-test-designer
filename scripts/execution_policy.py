#!/usr/bin/env python3
"""Model policy per stage, and attribution of what actually ran (DGF-07, DGF-10).

Host-neutral: a model is an opaque name the host understands ("opus", "haiku", "qwen2.5:14b",
"inherit"). FTD never chooses, downgrades or escalates a model and never contacts a provider;
it records what the user requested, hands it to the stage's work order, and records what the
host reports actually ran. When nothing is requested every stage inherits the host's main
model and nothing is recorded, so default runs stay byte-identical.
"""
from __future__ import annotations

import re
from typing import Any

STAGES = ("design", "expansion", "procedures")
INHERIT = "inherit"
_MODEL = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._:/@+-]{0,79}$")
RULE = ("Run this stage with the requested model if this host offers it. If it does not, run it with "
        "the main model and report the model that actually ran (--executed-by); never switch to "
        "another provider and never claim a model that did not run.")


def parse_pairs(pairs: list[str] | None) -> dict[str, str]:
    """`design=opus` style options into a policy; raises ValueError on a malformed pair."""
    policy: dict[str, str] = {}
    for pair in pairs or []:
        stage, sep, model = str(pair).partition("=")
        if not sep:
            raise ValueError(f"--stage-model expects STAGE=MODEL, got {pair!r}")
        policy[stage.strip()] = model.strip()
    errors = validate(policy)
    if errors:
        raise ValueError("; ".join(errors))
    return policy


def validate(policy: Any) -> list[str]:
    if policy in (None, {}):
        return []
    if not isinstance(policy, dict):
        return ["stage_models must be an object {stage: model}"]
    errors = []
    for stage, model in policy.items():
        if stage not in STAGES:
            errors.append(f"stage_models: unknown stage {stage!r}; use one of {', '.join(STAGES)}")
        if not isinstance(model, str) or not _MODEL.match(model):
            errors.append(f"stage_models.{stage}: a model name (letters, digits, . _ : / @ + -), or {INHERIT!r}")
    return errors


def effective(policy: dict[str, str] | None) -> dict[str, str]:
    """Only the stages that request something other than inheriting the main model."""
    return {stage: model for stage, model in sorted((policy or {}).items()) if model != INHERIT}


def guidance(policy: dict[str, str] | None, stage: str) -> dict[str, str] | None:
    model = (policy or {}).get(stage)
    return {"requested_model": model, "rule": RULE} if model else None


USAGE_FIELDS = ("input_tokens", "output_tokens")


def check_execution(execution: dict[str, Any] | None) -> dict[str, Any] | None:
    """The host's report of what ran a stage: {"model", "agents"?, "input_tokens"?, "output_tokens"?}.
    Token counts are what the host observed and reports (section Q: instrument first); FTD never
    estimates them, and records them as host-reported. Raises ValueError."""
    if execution is None:
        return None
    model = execution.get("model")
    if not isinstance(model, str) or not _MODEL.match(model) or model == INHERIT:
        raise ValueError("--executed-by needs the name of the model that actually ran")
    agents = execution.get("agents")
    if agents is not None and (not isinstance(agents, int) or isinstance(agents, bool) or agents < 1):
        raise ValueError("--agents must be a positive integer")
    usage = {}
    for field in USAGE_FIELDS:
        value = execution.get(field)
        if value is None:
            continue
        if not isinstance(value, int) or isinstance(value, bool) or value < 0:
            raise ValueError(f"--{field.replace('_', '-')} must be a non-negative integer the host reported")
        usage[field] = value
    return {"model": model, **({"agents": agents} if agents is not None else {}),
            **({"usage": {**usage, "source": "HOST_REPORTED"}} if usage else {})}
