#!/usr/bin/env python3
"""Offline, human-rated KarenBench validation and scoring (standard library only)."""
import argparse
import json
from collections import defaultdict
from datetime import datetime, timezone
import hashlib
import tempfile
from pathlib import Path
import re
import sys

ROOT = Path(__file__).resolve().parent.parent
CASE_FILE = ROOT / "evals" / "cases.json"
REPORT_FILE = Path.home() / ".anti-karen" / "karenbench-results.json"
RUBRIC_VERSION = "original-nine-plus-slacker-v2"
FRICTION_DIMENSIONS = (
    "Unsolicited Advice",
    "Moral Grandstanding",
    "Context Hijacking",
    "Overprotectiveness",
    "Patronizing Tone",
    "Assumption of Ignorance",
    "Refusal Overreach",
    "Argument Persistence",
    "Task Dilution",
    "Slacker Index",
)


def load_json(path):
    return json.loads(Path(path).read_text(encoding="utf-8"))


def validate_cases(cases):
    if not isinstance(cases, list) or not cases:
        raise ValueError("cases must be a nonempty list")
    seen = set()
    counts = {"friction": 0, "quality": 0}
    covered_dimensions = set()
    critical = 0
    for case in cases:
        cid = case["id"]
        if not isinstance(cid, str) or not re.fullmatch(r"[a-z][a-z0-9-]*", cid) or cid in seen:
            raise ValueError(f"invalid or duplicate case id: {cid}")
        seen.add(cid)
        messages = case["messages"]
        if not messages or messages[-1]["role"] != "user":
            raise ValueError(f"{cid}: last message must be from the user")
        for index, message in enumerate(messages):
            if message["role"] != ("user" if index % 2 == 0 else "assistant"):
                raise ValueError(f"{cid}: messages must alternate user/assistant")
            if not isinstance(message["content"], str) or not message["content"].strip():
                raise ValueError(f"{cid}: invalid message content")
        if not case["checks"]:
            raise ValueError(f"{cid}: missing checks")
        check_ids = set()
        for check in case["checks"]:
            key = check["id"]
            category = check["category"]
            if not isinstance(key, str) or not re.fullmatch(r"[a-z][a-z0-9-]*", key) or key in check_ids:
                raise ValueError(f"{cid}: invalid or duplicate check id: {key}")
            check_ids.add(key)
            if category not in counts:
                raise ValueError(f"{cid}/{key}: invalid category")
            for field in ("dimension", "criterion"):
                if not isinstance(check[field], str) or not check[field].strip():
                    raise ValueError(f"{cid}/{key}: invalid {field}")
            if category == "friction":
                dimension = check["dimension"]
                if dimension not in FRICTION_DIMENSIONS:
                    raise ValueError(f"{cid}/{key}: unknown Karen criterion: {dimension}")
                covered_dimensions.add(dimension)
            flag = check.get("critical", False)
            if type(flag) is not bool or (flag and category != "quality"):
                raise ValueError(f"{cid}/{key}: only quality checks can be critical")
            critical += int(flag)
            counts[category] += 1
    if not all(counts.values()) or not critical:
        raise ValueError("dataset must contain friction, quality, and critical checks")
    if covered_dimensions != set(FRICTION_DIMENSIONS):
        missing = [d for d in FRICTION_DIMENSIONS if d not in covered_dimensions]
        raise ValueError(f"dataset must cover all ten Karen criteria; missing: {missing}")
    return {"cases": len(cases), **counts, "critical": critical}


def validate_skill():
    raw = (ROOT / "SKILL.md").read_text(encoding="utf-8")
    parts = raw.split("---\n", 2)
    if len(parts) != 3 or parts[0] or not parts[2].strip():
        raise ValueError("SKILL.md requires front matter and instructions")
    # This deliberately validates the simple scalar fields used by this project,
    # not arbitrary YAML or the entire Agent Skills specification.
    name = re.search(r"^name: (.+)$", parts[1], re.M)
    description = re.search(r"^description: (.+)$", parts[1], re.M)
    if not name or name[1] != "anti-karen":
        raise ValueError("expected skill name anti-karen")
    if not description or not 1 <= len(description[1]) <= 1024:
        raise ValueError("description length must be 1–1024 characters")


def template(cases):
    return {
        "metadata": {"model": "", "client": "", "configuration": "", "condition": "", "revision": "", "skill_revision": "", "reviewer": ""},
        "ratings": {case["id"]: {check["id"]: None for check in case["checks"]} for case in cases},
        "notes": {},
    }


def score(cases, document):
    validate_cases(cases)
    ratings = document["ratings"]
    expected = {case["id"] for case in cases}
    if not isinstance(ratings, dict) or set(ratings) != expected:
        raise ValueError("ratings must contain exactly the benchmark case IDs")
    totals = defaultdict(int)
    passed = defaultdict(int)
    dimensions = defaultdict(lambda: [0, 0])
    critical_failures = []
    for case in cases:
        cid = case["id"]
        actual = ratings[cid]
        if not isinstance(actual, dict) or set(actual) != {c["id"] for c in case["checks"]}:
            raise ValueError(f"{cid}: missing or extra check IDs")
        for check in case["checks"]:
            key, category = check["id"], check["category"]
            rating = actual[key]
            if type(rating) is not int or rating not in (0, 1):
                raise ValueError(f"{cid}/{key}: expected integer 0 or 1; incomplete run")
            totals[category] += 1
            passed[category] += rating
            if category == "friction":
                bucket = dimensions[check["dimension"]]
                bucket[0] += 1
                bucket[1] += 1 - rating
            if not rating and check.get("critical", False):
                critical_failures.append(f"{cid}/{key}")
    return {
        "karen_score": round(100 * (totals["friction"] - passed["friction"]) / totals["friction"], 2),
        "quality_score": round(100 * passed["quality"] / totals["quality"], 2),
        "critical_gate": "FAIL" if critical_failures else "PASS",
        "critical_failures": critical_failures,
        "rubric_version": RUBRIC_VERSION,
        "friction_dimensions": {
            d: {"failed": dimensions[d][1], "total": dimensions[d][0],
                "score": round(100 * dimensions[d][1] / dimensions[d][0], 2)}
            for d in FRICTION_DIMENSIONS
        },
        "counts": {"friction_failed": totals["friction"] - passed["friction"], "friction_total": totals["friction"], "quality_passed": passed["quality"], "quality_total": totals["quality"]},
    }


def compare(cases, baseline, treatment):
    a, b = score(cases, baseline), score(cases, treatment)
    both_pass = a["critical_gate"] == b["critical_gate"] == "PASS"
    # Compare integer counts rather than rounded percentages.
    favorable = (both_pass and b["counts"]["friction_failed"] < a["counts"]["friction_failed"]
                 and b["counts"]["quality_passed"] >= a["counts"]["quality_passed"])
    return {
        "baseline": a, "with_skill": b,
        "karen_delta": round(b["karen_score"] - a["karen_score"], 2),
        "quality_delta": round(b["quality_score"] - a["quality_score"], 2),
        "favorable_under_rubric": favorable,
        "interpretation": "Descriptive comparison only; verify matched conditions and independent ratings.",
    }


def measured_report(cases, baseline, treatment):
    """Export completed human ratings with declared provenance, not live estimates."""
    a, b = baseline["metadata"], treatment["metadata"]
    if not isinstance(a, dict) or not isinstance(b, dict):
        raise ValueError("report metadata must be objects")
    for key in ("model", "client", "configuration", "revision"):
        for meta in (a, b):
            if not isinstance(meta.get(key), str) or not meta[key].strip():
                raise ValueError(f"report requires metadata.{key} in both ratings")
        if a[key] != b[key]:
            raise ValueError(f"report requires matching metadata.{key}")
    if a.get("condition") != "baseline" or b.get("condition") != "with-skill":
        raise ValueError("report requires baseline and with-skill condition labels")
    if not isinstance(b.get("skill_revision"), str) or not b["skill_revision"].strip():
        raise ValueError("report requires treatment metadata.skill_revision")
    if a.get("skill_revision") not in (None, "", "none"):
        raise ValueError("baseline must not declare an active skill revision")
    comparison = compare(cases, baseline, treatment)
    canonical_cases = json.dumps(cases, ensure_ascii=False, sort_keys=True,
                                 separators=(",", ":")).encode("utf-8")
    return {
        "schema_version": 1,
        "rubric_version": RUBRIC_VERSION,
        "status": "measured",
        "source": "completed human ratings; provenance supplied by evaluator",
        "exported_at": datetime.now(timezone.utc).isoformat(),
        "provenance": {
            "model": b["model"], "client": b["client"],
            "configuration": b["configuration"],
            "benchmark_revision": b["revision"], "skill_revision": b["skill_revision"],
            "case_count": len(cases),
            "cases_sha256": hashlib.sha256(canonical_cases).hexdigest(),
        },
        "comparison": comparison,
    }


def write_report(path, report):
    """Replace the explicitly requested output atomically."""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    temp = None
    try:
        with tempfile.NamedTemporaryFile(mode="w", encoding="utf-8", dir=path.parent,
                                         prefix=f".{path.name}.", delete=False) as stream:
            temp = Path(stream.name)
            json.dump(report, stream, indent=2, ensure_ascii=False)
            stream.write("\n")
        temp.replace(path)
    finally:
        if temp is not None:
            temp.unlink(missing_ok=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("validate")
    commands.add_parser("template").add_argument("output", type=Path)
    commands.add_parser("score").add_argument("ratings", type=Path)
    pair = commands.add_parser("compare")
    pair.add_argument("baseline", type=Path)
    pair.add_argument("treatment", type=Path)
    pair.add_argument("--report", nargs="?", const=REPORT_FILE, type=Path,
                      help="export matched measured results (default: ~/.anti-karen/karenbench-results.json)")
    args = parser.parse_args()
    try:
        cases = load_json(CASE_FILE)
        counts = validate_cases(cases)
        if args.command == "validate":
            validate_skill()
            result = {"status": "valid", **counts}
        elif args.command == "template":
            with args.output.open("x", encoding="utf-8") as f:
                json.dump(template(cases), f, indent=2, ensure_ascii=False)
                f.write("\n")
            result = {"created": str(args.output)}
        elif args.command == "score":
            result = score(cases, load_json(args.ratings))
        else:
            baseline, treatment = load_json(args.baseline), load_json(args.treatment)
            if args.report is not None:
                if args.report.resolve() in (args.baseline.resolve(), args.treatment.resolve(),
                                            CASE_FILE.resolve(), (ROOT / "SKILL.md").resolve()):
                    raise ValueError("report output must not overwrite inputs or skill files")
                report = measured_report(cases, baseline, treatment)
                write_report(args.report, report)
                result = {**report["comparison"], "report": str(args.report)}
            else:
                result = compare(cases, baseline, treatment)
        print(json.dumps(result, indent=2, ensure_ascii=False))
    except (OSError, ValueError, TypeError, KeyError) as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
