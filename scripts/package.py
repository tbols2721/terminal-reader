#!/usr/bin/env python3
"""Build a deterministic, installable ZIP from the committed runtime files."""
import json
from pathlib import Path
import subprocess
import zipfile

root = Path(__file__).resolve().parent.parent
def tracked(name):
    return subprocess.check_output(["git", "show", f"HEAD:{name}"], cwd=root)

manifest = json.loads(tracked("manifest.json"))
package = json.loads(tracked("package.json"))
lock = json.loads(tracked("package-lock.json"))
version = manifest["version"]
assert package["version"] == lock["version"] == lock["packages"][""]["version"] == version
names = [
    "manifest.json", "background.js", "extract.js", "reader.css", "reader.html",
    "reader.js", "sanitize.js", "search.js", "icons/16.png", "icons/32.png",
    "icons/48.png", "icons/128.png", "vendor/Readability.js", "vendor/Readability-LICENSE",
    "LICENSE", "NOTICE.md", "PRIVACY.md",
]
assert manifest["background"]["service_worker"] in names
assert set(manifest["icons"].values()).issubset(names)
assert set(manifest["action"]["default_icon"].values()).issubset(names)
out = root / f"terminal-reader-v{version}.zip"
with zipfile.ZipFile(out, "w", compression=zipfile.ZIP_DEFLATED) as archive:
    for name in sorted(names):
        info = zipfile.ZipInfo(name, date_time=(1980, 1, 1, 0, 0, 0))
        info.compress_type = zipfile.ZIP_DEFLATED
        info.external_attr = 0o100644 << 16
        archive.writestr(info, tracked(name))
print(out.name)
