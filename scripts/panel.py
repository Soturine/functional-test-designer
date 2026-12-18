#!/usr/bin/env python3
"""Optional local configuration panel (addendum rev. 2, T12): one offline HTML file to choose a
generation profile and an execution selection, see what they mean, and copy the command.

The panel is a view, never a second contract. Every answer it shows is computed here, in Python,
by `profiles.layer` and `profiles.guidance` (the same code a run uses), for every combination it
offers, and embedded as data. The page only looks a combination up: it decides nothing. It runs
nothing, publishes nothing, needs no server, account or network, and sends nothing anywhere
(its Content-Security-Policy forbids any connection). Without it, plain language, the CLI, the
instructions file and the default work exactly the same.

    python scripts/panel.py [--output ftd-output/ftd-panel.html]
"""
from __future__ import annotations

import argparse
import html
import itertools
import json
import sys
from pathlib import Path
from typing import Any

SCRIPT_DIR = Path(__file__).resolve().parent
if str(SCRIPT_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPT_DIR))

import execution_selection  # noqa: E402
import profiles  # noqa: E402

PRESET_NOTES = {
    "": "Default: the v2.8 contract, one claim per Test Case. Nothing changes.",
    "legacy": "The default, named explicitly.",
    "standard": "The default, named explicitly.",
    "atomic": "One claim per Test Case, stated explicitly. Suits a suite that will be automated check by check.",
    "balanced": "A Test Case may check several observations of one shared action. Each check keeps its own verdict.",
    "manual-compact": "For people running by hand: consolidated cases that may also share one setup sequence. "
                      "Every check is still judged on its own.",
    "hybrid": "One design, two views: a person runs each consolidated case once, and the automated executor runs "
              "each check on its own.",
    "risk-focused": "Every obligation stays covered. A lower-risk expansion candidate may be left out, each with a "
                    "reason, and the reports list every exclusion.",
}
AXIS_NOTES = {
    "granularity": {"LEGACY": "the v2.8 rule", "ATOMIC": "one claim per case", "BALANCED": "observations of one "
                    "action together", "CONSOLIDATED": "also one shared setup"},
    "modality": {"UNSPECIFIED": "not stated", "MANUAL": "people", "ASSISTED": "people with tools",
                 "AUTOMATED": "an automated executor", "MIXED": "people and an automated executor"},
    "design_scope": {"FULL": "everything accepted is materialized", "RISK_FOCUSED": "declared, listed exclusions"},
}
AXIS_LABELS = {"granularity": "Grouping of checks into Test Cases", "modality": "Who will run the suite",
               "design_scope": "Design scope"}
SELECTION_NOTES = {
    "full": "Every case of the suite.",
    "critical": "Only the cases the agent declares critical; the handoff lists every case left out and why.",
    "smoke": "A short smoke selection the agent declares; the handoff lists every case left out and why.",
    "impacted": "Only the cases the agent declares impacted by a change; the handoff lists every case left out and "
                "why.",
}
INPUT_PLACEHOLDER = "instructions.md"
DEFAULT_RULES = ["No extra rule: the design follows the v2.8 contract."]


def combinations() -> list[dict[str, str | None]]:
    """Every explicit request the panel can express: no preset or one preset, and per axis no
    override or one value."""
    options = [[None, *sorted(profiles.PRESETS)], [None, *profiles.GRANULARITIES], [None, *profiles.MODALITIES],
               [None, *profiles.DESIGN_SCOPES]]
    return [dict(zip(("preset", *profiles.AXES), values)) for values in itertools.product(*options)]


def key(choice: dict[str, str | None]) -> str:
    return "|".join(choice.get(name) or "" for name in ("preset", *profiles.AXES))


def cli_args(choice: dict[str, str | None]) -> list[str]:
    args = ["--profile", choice["preset"]] if choice.get("preset") else []
    for axis in profiles.AXES:
        if choice.get(axis):
            args += [f"--{axis.replace('_', '-')}", choice[axis]]
    return args


def instructions_profile(choice: dict[str, str | None]) -> dict[str, str]:
    return {name: value for name, value in choice.items() if value}


def table() -> dict[str, Any]:
    """The data the page embeds, all of it computed by the runtime's own code."""
    entries, rules = {}, {}
    for choice in combinations():
        profile, provenance = profiles.layer(choice, None)
        profile_key = "/".join(profile[axis] for axis in profiles.AXES)
        if profile_key not in rules:
            guidance = profiles.guidance(profile)
            rules[profile_key] = guidance["rules"] if guidance else DEFAULT_RULES
        requested = instructions_profile(choice)
        entries[key(choice)] = {
            "profile": profile_key,
            "provenance": [provenance[f"profile.{axis}"] for axis in profiles.AXES],
            "cli": " ".join(["python scripts/workflow.py gen --input-file", INPUT_PLACEHOLDER, *cli_args(choice)]),
            "instructions": "Generation profile: " + json.dumps(requested, ensure_ascii=False) if requested else "",
        }
    return {"axes": list(profiles.AXES), "entries": entries, "rules": rules,
            "selections": {mode: f"python scripts/handoff.py --run <run>"
                                 + ("" if mode == "full" else f" --execution-selection {mode}")
                           for mode in execution_selection.MODES}}


def _radio(name: str, value: str, label: str, note: str, checked: bool) -> str:
    ident = f"{name}-{value or 'default'}"
    return (f'<div class="opt"><input type="radio" name="{name}" id="{html.escape(ident)}" value="{html.escape(value)}"'
            f'{" checked" if checked else ""}><label for="{html.escape(ident)}"><b>{html.escape(label)}</b> '
            f'<span>{html.escape(note)}</span></label></div>')


def _select(axis: str) -> str:
    values = {"granularity": profiles.GRANULARITIES, "modality": profiles.MODALITIES,
              "design_scope": profiles.DESIGN_SCOPES}[axis]
    options = ['<option value="">as the preset says</option>'] + [
        f'<option value="{value}">{value}: {html.escape(AXIS_NOTES[axis][value])}</option>' for value in values]
    return (f'<p><label for="axis-{axis}">{html.escape(AXIS_LABELS[axis])}</label><br>'
            f'<select id="axis-{axis}" data-axis="{axis}">{"".join(options)}</select></p>')


STYLE = """
body{font:15px/1.5 system-ui,sans-serif;max-width:60rem;margin:2rem auto;padding:0 1rem;color:#1d1d1f;background:#fff}
h1{font-size:1.4rem}fieldset{border:1px solid #ccc;border-radius:6px;margin:1rem 0;padding:.5rem 1rem}
legend{font-weight:600}.opt{margin:.3rem 0}.opt span{color:#555}code,pre{background:#f3f3f3;padding:.2rem .4rem;
border-radius:4px;white-space:pre-wrap;word-break:break-word}table{border-collapse:collapse}td,th{border:1px solid
#ddd;padding:.2rem .6rem;text-align:left}button{margin:.3rem .3rem .3rem 0}.note{color:#555}
:focus-visible{outline:3px solid #0a64d6;outline-offset:2px}
@media (prefers-color-scheme:dark){body{background:#161616;color:#eee}code,pre{background:#262626}.opt span,.note{color:#bbb}}
"""

SCRIPT = """
(function(){
var data=JSON.parse(document.getElementById('ftd-data').textContent);
var STORE='ftd-panel-choice';
function val(name){var el=document.querySelector('input[name="'+name+'"]:checked');return el?el.value:'';}
function choice(){var c={preset:val('preset')};data.axes.forEach(function(a){
  c[a]=document.querySelector('select[data-axis="'+a+'"]').value;});return c;}
function keyOf(c){return [c.preset].concat(data.axes.map(function(a){return c[a];})).join('|');}
function text(id,t){document.getElementById(id).textContent=t;}
function render(){
  var e=data.entries[keyOf(choice())];
  var body=document.getElementById('effective');body.textContent='';
  var values=e.profile.split('/');
  data.axes.forEach(function(a,i){var tr=document.createElement('tr');
    [a,values[i],e.provenance[i]].forEach(function(t){var td=document.createElement('td');td.textContent=t;tr.appendChild(td);});
    body.appendChild(tr);});
  var list=document.getElementById('rules');list.textContent='';
  data.rules[e.profile].forEach(function(r){var li=document.createElement('li');li.textContent=r;list.appendChild(li);});
  text('cli',e.cli);
  text('instructions',e.instructions||'(nothing to add: the default needs no line)');
  text('handoff',data.selections[val('selection')]);
}
function copy(id){var t=document.getElementById(id).textContent;var status=document.getElementById('status');
  function done(ok){status.textContent=ok?'Copied.':'Copy was blocked here: select the text and copy it.';}
  if(navigator.clipboard&&navigator.clipboard.writeText){navigator.clipboard.writeText(t).then(function(){done(true);},
    function(){done(false);});}else{done(false);}}
function save(){try{localStorage.setItem(STORE,JSON.stringify({c:choice(),s:val('selection')}));
  text('status','Saved in this browser only.');}catch(err){text('status','This browser does not keep preferences for a local file.');}}
function restore(){try{var raw=localStorage.getItem(STORE);if(!raw)return;var saved=JSON.parse(raw);
  if(!data.entries[keyOf(saved.c)]||!data.selections[saved.s])return;
  var p=document.querySelector('input[name="preset"][value="'+saved.c.preset+'"]');if(p)p.checked=true;
  data.axes.forEach(function(a){document.querySelector('select[data-axis="'+a+'"]').value=saved.c[a];});
  var s=document.querySelector('input[name="selection"][value="'+saved.s+'"]');if(s)s.checked=true;}catch(err){}}
function reset(){try{localStorage.removeItem(STORE);}catch(err){}document.getElementById('form').reset();render();
  text('status','Back to the default.');}
document.getElementById('form').addEventListener('change',render);
document.querySelectorAll('button[data-copy]').forEach(function(b){b.addEventListener('click',function(){copy(b.dataset.copy);});});
document.getElementById('save').addEventListener('click',save);
document.getElementById('reset').addEventListener('click',reset);
restore();render();
})();
"""


def render() -> str:
    data = json.dumps(table(), ensure_ascii=False, sort_keys=True, separators=(",", ":")).replace("</", "<\\/")
    presets = [_radio("preset", "", "default", PRESET_NOTES[""], True)] + [
        _radio("preset", name, name, PRESET_NOTES[name], False) for name in sorted(profiles.PRESETS)]
    selections = [_radio("selection", mode, mode, SELECTION_NOTES[mode], mode == "full")
                  for mode in execution_selection.MODES]
    return f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; script-src 'unsafe-inline'; style-src 'unsafe-inline'">
<title>FTD configuration panel</title>
<style>{STYLE}</style>
</head>
<body>
<h1>FTD configuration panel (optional)</h1>
<p class="note">This page only builds a command or a line for you to copy. It runs nothing, publishes nothing and
sends nothing anywhere. Without it, plain language, the CLI, the instructions file and the default work the same.
Every answer below was computed by the FTD runtime (<code>scripts/profiles.py</code>) when this page was written.</p>
<noscript><p>Without JavaScript, use the CLI: <code>python scripts/workflow.py gen --input-file {INPUT_PLACEHOLDER}
--profile &lt;preset&gt;</code>, or say the profile in the instructions file.</p></noscript>
<form id="form" onsubmit="return false">
<fieldset><legend>Generation profile</legend>{"".join(presets)}</fieldset>
<details><summary>Advanced: override one axis of the preset</summary>
{"".join(_select(axis) for axis in profiles.AXES)}
</details>
<fieldset><legend>Execution selection for the handoff (after the suite exists)</legend>{"".join(selections)}</fieldset>
</form>
<h2>What this run will use</h2>
<table><thead><tr><th>Axis</th><th>Value</th><th>Decided by</th></tr></thead><tbody id="effective"></tbody></table>
<h3>What the design agent is told</h3>
<ul id="rules"></ul>
<h3>Command</h3>
<pre id="cli"></pre><button type="button" data-copy="cli">Copy command</button>
<p class="note">Replace <code>{INPUT_PLACEHOLDER}</code> with your instructions file. An option on the command line
wins over the same key in the file.</p>
<h3>Or a line for the instructions file</h3>
<pre id="instructions"></pre><button type="button" data-copy="instructions">Copy line</button>
<h3>Handoff to the executor</h3>
<pre id="handoff"></pre><button type="button" data-copy="handoff">Copy command</button>
<p><button type="button" id="save">Remember these choices</button><button type="button" id="reset">Reset</button></p>
<p id="status" role="status" aria-live="polite"></p>
<script type="application/json" id="ftd-data">{data}</script>
<script>{SCRIPT}</script>
</body>
</html>
"""


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Write the optional offline FTD configuration panel (one HTML file)")
    parser.add_argument("--output", default="ftd-output/ftd-panel.html")
    args = parser.parse_args(argv)
    path = Path(args.output)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(render(), encoding="utf-8", newline="\n")
    print(json.dumps({"panel": str(path), "combinations": len(combinations())}))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
