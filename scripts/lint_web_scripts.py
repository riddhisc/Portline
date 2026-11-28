"""Fail on undefined variables in the inline <script> blocks of apps/web/index.html.

The dashboard once showed "could not be drawn" because a block used a variable that did not exist
and a catch-all hid the error. This check finds that class of bug before it ships.

    python scripts/lint_web_scripts.py        (needs Node; downloads eslint@8 via npx on first run)
"""

import re
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
HTML = ROOT / "apps" / "web" / "index.html"
CONFIG = ROOT / "apps" / "web" / ".eslintrc.web.json"


def main() -> int:
    blocks = re.findall(r"<script(?![^>]*src=)>([\s\S]*?)</script>", HTML.read_text(encoding="utf-8"))
    with tempfile.TemporaryDirectory() as tmp:
        files = []
        for i, block in enumerate(blocks):
            f = Path(tmp) / f"script{i}.js"
            f.write_text(block, encoding="utf-8")
            files.append(str(f))
        cmd = ["npx", "--yes", "eslint@8", "--no-eslintrc", "-c", str(CONFIG), *files]
        proc = subprocess.run(cmd, capture_output=True, text=True, shell=sys.platform == "win32")
        print(proc.stdout or proc.stderr)
        if proc.returncode != 0:
            print("ERROR: undefined variables found in apps/web/index.html inline scripts.")
            return 1
    print(f"OK: {len(blocks)} inline script blocks, no undefined variables.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
