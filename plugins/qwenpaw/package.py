#!/usr/bin/env python3
"""Build the publishable QwenPaw plugin zip: plugin.json + main.py +
the scanner (triggercheck.py + src/) copied in, so the bundle is
self-contained. Output: dist/triggercheck-qwenpaw-<version>.zip
"""
import json
import pathlib
import zipfile

HERE = pathlib.Path(__file__).resolve().parent
ROOT = HERE.parent.parent
VERSION = json.loads((HERE / "plugin.json").read_text())["version"]
OUT = ROOT / "dist" / f"triggercheck-qwenpaw-{VERSION}.zip"


def main() -> None:
    OUT.parent.mkdir(exist_ok=True)
    files = [
        (HERE / "plugin.json", "plugin.json"),
        (HERE / "main.py", "main.py"),
        (ROOT / "triggercheck.py", "triggercheck.py"),
        (ROOT / "LICENSE", "LICENSE"),
    ]
    for path in sorted((ROOT / "src").rglob("*")):
        if path.is_file() and "__pycache__" not in path.parts:
            files.append((path, str(path.relative_to(ROOT))))
    with zipfile.ZipFile(OUT, "w", zipfile.ZIP_DEFLATED) as zf:
        for src, arc in files:
            zf.write(src, f"triggercheck/{arc}")
    print(OUT)


if __name__ == "__main__":
    main()
