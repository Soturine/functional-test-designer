# ftd-gen

```text
/ftd-gen --input-file "<path>/instructions.md" --output json,md,html [--diagnostics] [--output-dir <dir>] [--locale <tag>]
```

Intent: design the canonical suite for the sources that the instructions file (or the user) selects. The input is `instructions.md` or `instructions.txt`, read as written; `instructions.html` is accepted only as a converted form of the same content. `--output` tokens are case-insensitive: `json`, `md`/`markdown`, `html`; default `json,md,html`.

Input resolution (`scripts/instructions.py`): an explicit file must be named `instructions.md` or `instructions.txt` (or `instructions.html`); an explicit directory means the single instructions file inside it; with no path, `<workspace>/docs/`, then the skill's `docs/`. Two different instructions files in one directory are ambiguous and rejected. The user's path always wins; there is no recursive search.

Orchestration — the user never runs these steps by hand:

1. `scripts/workflow.py gen --input-file ... --output ...` prints the normalization order: the file's text and the handoff contract.
2. Interpret the file **semantically**: headings are free-form, and section names are never keywords. Normalize it into sources with roles and optional order, output, reading preferences, guidance and seeds. Explicit CLI and user instructions win over the file, and the file wins over defaults. Seeds and guidance provoke reasoning; they never limit it and are never authority. If source roles are materially ambiguous, ask one concise question.
3. `scripts/workflow.py gen ... --normalized <file>` validates the request, persists `<run>/normalized-request.json` and starts the run.
4. Follow each `work-order.json`:
   - **reading:** one lightweight reader per planned source (Haiku on a Claude host by default, bounded concurrency, or the user's override), then `pipeline.py reading-submit` and `reading-reconcile`;
   - **model stages:** `design`, `expansion` and `procedures`;
   - **finish:** `pipeline.py finalize` and `verify`.

Natural language reaches the same dispatcher: the host resolves the intent (`resolved_intent="ftd-gen"`); Python never matches phrases.

Generation profile (`scripts/profiles.py`, front T): `--profile <preset>` (`standard`, `atomic`, `balanced`, `manual-compact`, `legacy`) or the axes `--granularity LEGACY|ATOMIC|BALANCED|CONSOLIDATED` and `--modality`; the instructions file may carry the same keys, and an explicit option wins over the file. The default is byte-identical to v2.8. Under `BALANCED` the design agent **materializes directly** a Test Case that checks several observations of one action; `CONSOLIDATED` also allows one shared setup sequence. It never generates the atomic cases first. Such a case declares `consolidation`: its kind, a rationale, a failure note, `continue_after_failure`, and one check per claim, each with its own failure domain, expected result and a distinct step. Every claim keeps its own oracle and trace, and the reports, the handoff and the Azure package show the checks judged separately. Cases that would mask a failure stay atomic. `risk-focused` and `hybrid` are refused for now (not implemented). The effective profile is recorded in the index (`generation_profile`) and bound to its fingerprint.

Model per stage (DGF-07, `scripts/execution_policy.py`): `--stage-model design=opus` (repeatable, for `design`, `expansion` and `procedures`, or `inherit` for the main model), or `stage_models` in the instructions file. An explicit option wins over the file, per stage. The stage's work order carries `model_policy`: the requested model and the rule (run with it if the host offers it, otherwise with the main model and report that; never another provider). Report what actually ran with `pipeline.py submit ... --executed-by <model> [--agents N] [--input-tokens N --output-tokens N]`. Token counts are only what the host itself reports; FTD never estimates them, and records them as `HOST_REPORTED` (section Q: instrument before optimizing). The run metrics then record both the requested and the executed model per stage. With nothing requested, nothing is recorded and the run is byte-identical to before.
