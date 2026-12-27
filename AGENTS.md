# Working on Functional Test Designer

Instructions for people and AI agents that change this repository. To **use** the skill, read [SKILL.md](SKILL.md).

## Before you change anything

- The model reasons about tests; the runtime protects scope, traceability, validation and publication. Do not move one side's work to the other. See [references/workflow.md](references/workflow.md).
- Fixes for defects found while using FTD in another project follow [references/upstream-maintenance.md](references/upstream-maintenance.md).
- Synthetic data only. No live Azure DevOps writes during development. Tags and releases need an explicit request from the owner.

## Checks

```sh
python -X utf8 -m unittest discover -s tests -p "test_<module>.py"   # one module while you work
python -X utf8 -m unittest discover -s tests                         # everything: slow locally, CI runs it on Linux and Windows
python -X utf8 scripts/benchmark.py packs
```

## The public face: README, site, screenshots and GIF

The site is <https://soturine.github.io/functional-test-designer/>. Every push to `main` rebuilds and publishes it (`.github/workflows/site.yml`). Version, test count, domain count and the live example report come from the repository, so they follow by themselves. The words, the screenshots and the GIF do not.

**Before finishing any change, ask whether it makes the README, the site or an image untrue.** If a command, output, limit, install step or the look of the report changed, update them in the same pull request:

| What changed | What to update |
|---|---|
| A command, output, limit or install step | `site/page.html` and both READMEs (`README.md`, `README.pt-BR.md`) |
| The report | `examples/expected-output/report.html` (render it from `examples/expected-output`), then the row below |
| The first screen of the site or the report | `python site/capture.py` (GIFs, screenshots, social card; needs Playwright and ffmpeg) |

- `site/page.html` holds both languages together, as `[[English||Português]]`. Never change one alone.
- Check it with `python site/build.py`, which fails on a missing fact, translation, file or anchor, and open `site/_out/index.html` through a local server in light, dark and phone width.
- Write for two readers: someone who never wrote a test must understand the first screen; a recruiter or engineer must find real numbers and links to evidence. Plain words, no jargon without explanation, no claim without evidence, limits stated.
- `site/build.py`, `site/capture.py`, `site/layout.html`, `site/assets/base.css`, `head.js` and `app.js` are the same in the three sibling repositories (PBD, FTD, FTE). Change them in all three or in none.
