"""Record the README media from the built site: python site/capture.py

Writes the GIF, the light and dark screenshots and the social card named in site/capture.json.
Needs Playwright for Python (it drives the installed Edge or Chrome) and ffmpeg. The site itself
does not need this script: run it when the first screen or the report changes.
"""

from __future__ import annotations

import functools
import http.server
import json
import subprocess
import sys
import tempfile
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Any

from playwright.sync_api import sync_playwright

SITE = Path(__file__).resolve().parent
ROOT = SITE.parent


class Quiet(http.server.SimpleHTTPRequestHandler):
    def log_message(self, *_: Any) -> None:
        return


def browser_of(pw: Any) -> Any:
    for channel in ("msedge", "chrome"):
        try:
            return pw.chromium.launch(channel=channel)
        except Exception:  # noqa: S112 - try the next installed browser
            continue
    raise SystemExit("Edge or Chrome is needed")


def do(page: Any, base: str, step: dict[str, Any]) -> None:
    if "open" in step:
        page.goto(base + step["open"])
    if "click" in step:
        page.locator(step["click"]).first.click()
    if "script" in step:
        page.evaluate(step["script"])


def still(page: Any, base: str, item: dict[str, Any]) -> None:
    for step in item["steps"]:
        do(page, base, step)
        page.wait_for_timeout(step.get("wait", 800))
    page.screenshot(path=str(ROOT / item["to"]))


def film(page: Any, base: str, item: dict[str, Any], frames: Path) -> None:
    """Real time: each frame lasts as long as it took to arrive, and ffmpeg evens them out."""
    listing, last, name = [], time.monotonic(), ""
    for step in item["steps"]:
        do(page, base, step)
        until = time.monotonic() + step.get("wait", 1500) / 1000
        while time.monotonic() < until:
            now, name = time.monotonic(), f"{len(listing):05}.png"
            if listing:
                listing[-1] += f"duration {now - last:.3f}\n"
            page.screenshot(path=str(frames / name))
            listing.append(f"file '{name}'\n")
            last = now
    ending = f"duration 1.5\nfile '{name}'\n"
    (frames / "list.txt").write_text("".join(listing) + ending, encoding="utf-8")
    graph = (
        "fps=12,split[a][b];[a]palettegen=max_colors=128:stats_mode=diff[p];"
        "[b][p]paletteuse=dither=none:diff_mode=rectangle"
    )
    command = ["ffmpeg", "-y", "-v", "error", "-f", "concat", "-i", "list.txt", "-vf", graph]
    subprocess.run([*command, str(ROOT / item["to"])], cwd=frames, check=True)


def record(base: str, item: dict[str, Any]) -> str:
    target = ROOT / item["to"]
    target.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory() as frames, sync_playwright() as pw:
        page = browser_of(pw).new_page(
            viewport={"width": item["size"][0], "height": item["size"][1]},
            color_scheme=item.get("theme", "light"),
            locale=item.get("lang", "en-US"),
        )
        page.set_default_timeout(5000)
        if target.suffix == ".gif":
            film(page, base, item, Path(frames))
        else:
            still(page, base, item)
        page.context.browser.close()
    return f"{item['to']}: {target.stat().st_size // 1024} KB"


def main() -> None:
    plan = json.loads((SITE / "capture.json").read_text(encoding="utf-8"))
    with tempfile.TemporaryDirectory() as folder:
        subprocess.run([sys.executable, str(SITE / "build.py"), folder + "/site"], check=True)
        handler = functools.partial(Quiet, directory=folder + "/site")
        server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), handler)
        threading.Thread(target=server.serve_forever, daemon=True).start()
        base = f"http://127.0.0.1:{server.server_port}/"
        with ThreadPoolExecutor(5) as pool:
            for line in pool.map(functools.partial(record, base), plan):
                print(line)
        server.shutdown()


if __name__ == "__main__":
    main()
