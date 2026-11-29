#!/usr/bin/env python3
"""Read-only verification of an installed Anti-Karen skill against an upstream release."""
import argparse
import hashlib
import json
from pathlib import Path, PurePosixPath
import re
import sys

ROOT = Path(__file__).resolve().parent.parent
MANIFEST = ROOT / "package-manifest.json"
REQUIRED = {
    "SKILL.md", "LICENSE", "README.md", "CONTRIBUTING.md",
    "references/runtime.md", "references/dashboard.md", "scripts/dashboard.py",
    "scripts/verify_install.py", "tests/test_dashboard.py",
    "evals/README.md", "evals/bench.py", "evals/cases.json", "tests/test_bench.py",
}


def load_manifest(path):
    data = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(data, dict) or data.get("schema_version") != 1 or \
            data.get("name") != "anti-karen" or data.get("distribution") != "skills/anti-karen" or \
            data.get("digest") != "sha256-lf" or not isinstance(data.get("version"), str):
        raise ValueError("unsupported upstream package manifest")
    files = data.get("files")
    if not isinstance(files, dict) or not REQUIRED <= set(files):
        raise ValueError("upstream manifest omits required release components")
    for name, digest in files.items():
        rel = PurePosixPath(name)
        if (not name or rel.is_absolute() or any(p in ("", ".", "..") for p in name.split("/"))
                or ":" in name or "\\" in name or "\x00" in name
                or name == "package-manifest.json"
                or not isinstance(digest, str) or not re.fullmatch(r"[a-f0-9]{64}", digest)):
            raise ValueError("invalid upstream manifest file entry")
    return data


def digest(path):
    return hashlib.sha256(path.read_bytes().replace(b"\r\n", b"\n")).hexdigest()


def verify(installed, upstream_manifest=MANIFEST):
    expected = load_manifest(upstream_manifest)
    installed = installed.resolve()
    missing, modified, unreadable = [], [], []
    for name, expected_digest in expected["files"].items():
        path = installed / name
        try:
            if not path.resolve().is_relative_to(installed):
                unreadable.append(name)
            elif digest(path) != expected_digest:
                modified.append(name)
        except FileNotFoundError:
            missing.append(name)
        except OSError:
            unreadable.append(name)
    try:
        current = load_manifest(installed / "package-manifest.json")
        manifest_matches = current == expected
    except (OSError, ValueError, TypeError, KeyError):
        manifest_matches = False
    version = None
    try:
        skill = (installed / "SKILL.md").read_text(encoding="utf-8")
        match = re.search(r'^  version: "([^"]+)"$', skill, re.M)
        version = match[1] if match else None
    except (OSError, ValueError):
        pass
    return {
        "name": expected["name"],
        "expected_version": expected["version"],
        "installed_version": version,
        "complete": (version == expected["version"] and manifest_matches and
                     not (missing or modified or unreadable)),
        "required_file_count": len(expected["files"]) + 1,
        "manifest_matches": manifest_matches,
        "missing": missing,
        "modified": modified,
        "unreadable": unreadable,
        "runtime_setting": "not verified by file inventory",
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--installed", required=True, type=Path)
    parser.add_argument("--manifest", type=Path, default=MANIFEST,
                        help="manifest from the trusted current upstream release")
    args = parser.parse_args()
    try:
        result = verify(args.installed, args.manifest)
        print(json.dumps(result, ensure_ascii=True, indent=2))
        return 0 if result["complete"] else 1
    except (OSError, ValueError, TypeError, KeyError) as exc:
        print("Error: " + json.dumps(str(exc), ensure_ascii=True), file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
