"""Interrupted FTD v2.8.0 runs for the cross-version resume tests (tests/test_resume.py).

Runs the v2.8.0 pipeline of a checkout of tag v2.8.0 (Python 3.12: v2.8.0 does not import on 3.11) on
the synthetic `saas-accounts` pack of that checkout, stops it at each interruption point, and stores
the workspace and artifact root of each point in one zip. Absolute paths in run.json and work-order.json
(the only files that hold them; neither is bound by the manifest) are replaced by a path on another,
fictional machine, so the fixture carries no local path and the resume must follow a moved project.

    git archive v2.8.0 | tar -x -C <dir>
    python tests/fixtures/v2_8_0_runs/generate.py <dir>
"""
from __future__ import annotations

import json
import sys
import tempfile
import zipfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
POINTS = ("after-start", "after-design", "after-expansion", "after-procedures", "design-cut-before-state")
OTHER_MACHINE = "/old-machine/projects/saas-accounts/{point}/{part}"


def main() -> int:
    tree = Path(sys.argv[1]).resolve()
    sys.path.insert(0, str(tree / "scripts"))
    import pipeline  # v2.8.0
    pack = json.loads((tree / "benchmarks" / "domains" / "saas-accounts.json").read_text(encoding="utf-8"))
    assert pipeline.GENERATOR.endswith("/2.8.0"), pipeline.GENERATOR
    target = HERE / "saas-accounts.zip"
    with tempfile.TemporaryDirectory() as temp, zipfile.ZipFile(target, "w", zipfile.ZIP_DEFLATED) as archive:
        for point in POINTS:
            workspace, artifacts = Path(temp) / point / "workspace", Path(temp) / point / "artifacts"
            for relative, source in pack["sources"].items():
                path = workspace / relative
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_text(source["text"], encoding="utf-8")
            run_dir = Path(pipeline.start_run(
                workspace=workspace, artifact_root=artifacts, run_id=pack["name"], locale=pack.get("locale"),
                sources_selected=[{"path": p, "role": s["role"]} for p, s in pack["sources"].items()],
                request_text=pack.get("request", ""), reading={"strategy": "SEQUENTIAL"})["run_dir"])
            stages = {"after-start": [], "after-design": ["design"], "after-expansion": ["design", "expansion"],
                      "after-procedures": ["design", "expansion", "procedures"],
                      "design-cut-before-state": []}[point]
            for stage in stages:
                pipeline.submit_stage(run_dir, stage, pack["stages"][stage])
            if point == "design-cut-before-state":  # the session ended inside submit, after the manifest record
                original = pipeline._save_state

                def stop(run, **values):
                    if values.get("next_stage") == "expansion":
                        raise KeyboardInterrupt
                    return original(run, **values)
                pipeline._save_state = stop
                try:
                    pipeline.submit_stage(run_dir, "design", pack["stages"]["design"])
                except KeyboardInterrupt:
                    pass
                finally:
                    pipeline._save_state = original
            for name in ("run.json", "work-order.json"):
                path = run_dir / name
                text = path.read_text(encoding="utf-8")
                for part, folder in (("workspace", workspace), ("artifacts", artifacts)):
                    # the runtime stores resolved paths; a temporary folder may also have a short (8.3) name
                    forms = {str(folder), str(folder.resolve())}
                    for form in sorted(forms | {f.replace("\\", "\\\\") for f in forms}, key=len, reverse=True):
                        text = text.replace(form, OTHER_MACHINE.format(point=point, part=part))
                path.write_text(text, encoding="utf-8")
            for path in sorted((Path(temp) / point).rglob("*")):
                if path.is_file() and "__pycache__" not in path.parts:
                    archive.write(path, path.relative_to(temp).as_posix())
    print(target, target.stat().st_size)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
