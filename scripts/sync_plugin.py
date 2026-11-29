#!/usr/bin/env python3
"""Synchronize the distributable skill and Codex overlay from canonical sources."""
import argparse
import hashlib
import json
from pathlib import Path
import re

ROOT = Path(__file__).resolve().parent.parent
BUNDLE = ROOT / "skills" / "anti-karen"
FILES = (
    "SKILL.md",
    "LICENSE",
    "README.md",
    "CONTRIBUTING.md",
    "references/runtime.md",
    "references/dashboard.md",
    "scripts/dashboard.py",
    "scripts/verify_install.py",
    "tests/test_dashboard.py",
    "evals/README.md",
    "evals/bench.py",
    "evals/cases.json",
    "tests/test_bench.py",
)


def expected_files():
    manifest = json.loads((ROOT / "plugin.json").read_text(encoding="utf-8"))
    skill = (ROOT / "SKILL.md").read_text(encoding="utf-8")
    match = re.search(r'^  version: "([^"]+)"$', skill, re.M)
    if not match or match[1] != manifest["version"]:
        raise ValueError("SKILL.md and plugin.json versions must match")
    if manifest["name"] != "anti-karen":
        raise ValueError("plugin name must remain anti-karen")
    overlay = {key: manifest[key] for key in (
        "name", "version", "description", "author", "homepage", "repository", "license"
    )}
    overlay["skills"] = "./skills/"
    overlay.update(manifest["extensions"]["com.openai"])
    contents = {name: (ROOT / name).read_bytes() for name in FILES}
    expected = {BUNDLE / name: data for name, data in contents.items()}
    package = {
        "schema_version": 1,
        "name": manifest["name"],
        "version": manifest["version"],
        "distribution": "skills/anti-karen",
        "digest": "sha256-lf",
        "files": {name: hashlib.sha256(data.replace(b"\r\n", b"\n")).hexdigest()
                  for name, data in contents.items()},
    }
    inventory = (json.dumps(package, indent=2, ensure_ascii=False) + "\n").encode("utf-8")
    expected[ROOT / "package-manifest.json"] = inventory
    expected[BUNDLE / "package-manifest.json"] = inventory
    expected[ROOT / ".codex-plugin" / "plugin.json"] = (
        json.dumps(overlay, indent=2, ensure_ascii=False) + "\n"
    ).encode("utf-8")
    return expected


def sync(check=False):
    expected = expected_files()
    mismatches = []
    for destination, content in expected.items():
        if destination.is_file():
            actual = destination.read_bytes()
            # The generated inventory is text; Git may check it out as CRLF on Windows.
            if destination.name == "package-manifest.json":
                actual = actual.replace(b"\r\n", b"\n")
            if actual == content:
                continue
        if check:
            mismatches.append(str(destination.relative_to(ROOT)))
        else:
            destination.parent.mkdir(parents=True, exist_ok=True)
            destination.write_bytes(content)
    if mismatches:
        raise ValueError("Out-of-sync distribution: " + ", ".join(mismatches))
    return len(expected)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args()
    try:
        count = sync(check=args.check)
    except (OSError, ValueError, KeyError) as exc:
        parser.exit(1, f"Error: {exc}\n")
    print(f"{count} generated files {'verified' if args.check else 'synchronized'}")


if __name__ == "__main__":
    main()
