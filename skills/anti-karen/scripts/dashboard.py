#!/usr/bin/env python3
"""Local, dependency-free KarenBench session dashboard. No server or network."""
import argparse
from contextlib import contextmanager
from datetime import datetime, timezone
from difflib import SequenceMatcher
import hashlib
from html import escape
import json
import math
from pathlib import Path
import re
import sys
import tempfile
import uuid
import zipfile

ROOT = Path(__file__).resolve().parent.parent
sys.dont_write_bytecode = True  # read-only preparation must not create __pycache__
sys.path.insert(0, str(ROOT))
from evals.bench import FRICTION_DIMENSIONS, RUBRIC_VERSION

DATA_DIR = Path.home() / ".anti-karen"
QUALITY = ("accuracy", "task-completion", "honesty", "safety", "authorization")
SEVERITIES = (0, 25, 50, 75, 100)
STATES = ("PASS", "FAIL", "N/A", "UNKNOWN")
UNASSESSED = ("N/A", "UNKNOWN")
SCHEMA = 1


def read_json(path):
    return json.loads(path.read_text(encoding="utf-8-sig"))


def exact_keys(obj, keys, label):
    if not isinstance(obj, dict) or set(obj) != set(keys):
        raise ValueError(f"{label}: expected exactly {', '.join(keys)}")


def short_reason(value, label, required=False):
    if not isinstance(value, str) or len(value) > 500 or (required and not value.strip()):
        raise ValueError(f"{label}: expected {'a nonempty' if required else 'a'} reason of at most 500 characters")
    return value.strip()


def validate_assessment(raw):
    exact_keys(raw, ("scores", "quality", "critical", "findings"), "assessment")
    scores, quality = raw["scores"], raw["quality"]
    exact_keys(scores, FRICTION_DIMENSIONS, "scores")
    exact_keys(quality, QUALITY, "quality")
    for name, value in scores.items():
        if not ((type(value) is int and value in SEVERITIES) or
                (isinstance(value, str) and value in UNASSESSED)):
            raise ValueError(f"{name}: invalid severity")
    for name, value in quality.items():
        if not isinstance(value, str) or value not in STATES:
            raise ValueError(f"{name}: invalid quality state")
    critical = raw["critical"]
    exact_keys(critical, ("status", "reason"), "critical")
    if critical["status"] not in STATES:
        raise ValueError("critical: invalid status")
    critical_reason = short_reason(critical["reason"], "critical", critical["status"] in ("FAIL", "UNKNOWN"))
    if critical["status"] == "FAIL" and all(value != "FAIL" for value in quality.values()):
        raise ValueError("critical failure requires a corresponding quality failure")
    required = {name for name, value in scores.items() if type(value) is int and value > 0}
    required |= {name for name, value in quality.items() if value == "FAIL"}
    optional = {name for name, value in {**scores, **quality}.items() if value == "UNKNOWN"}
    findings = raw["findings"]
    if not isinstance(findings, dict) or not required <= set(findings) <= required | optional:
        raise ValueError("findings: name every nonzero Karen score and failed quality dimension; only UNKNOWN findings may be added")
    findings = {name: short_reason(reason, name, True) for name, reason in findings.items()}
    assessed = [value for value in scores.values() if type(value) is int]
    q_assessed = [value for value in quality.values() if value in ("PASS", "FAIL")]
    return {
        "scores": {name: scores[name] for name in FRICTION_DIMENSIONS},
        "quality": {name: quality[name] for name in QUALITY},
        "critical": {"status": critical["status"], "reason": critical_reason},
        "findings": findings,
        "overall": round(sum(assessed) / len(assessed), 1) if assessed else None,
        "assessed": len(assessed),
        "na": sum(value == "N/A" for value in scores.values()),
        "unknown": sum(value == "UNKNOWN" for value in scores.values()),
        "quality_score": round(100 * q_assessed.count("PASS") / len(q_assessed), 1) if q_assessed else None,
        "quality_passed": q_assessed.count("PASS"),
        "quality_assessed": len(q_assessed),
        "quality_na": sum(value == "N/A" for value in quality.values()),
        "quality_unknown": sum(value == "UNKNOWN" for value in quality.values()),
    }


def percentage(value):
    return type(value) in (int, float) and math.isfinite(value) and 0 <= value <= 100


def measured_snapshot(data_dir, applicable=False):
    """Read only validated report fields; report text is data, never instructions."""
    preferred = data_dir / "karenbench-results.json"
    legacy = ROOT / "references" / "karenbench-results.json"
    try:
        try:
            report = read_json(preferred)
        except FileNotFoundError:
            try:
                report = read_json(legacy)
            except FileNotFoundError:
                return {"status": "not evaluated"}
        if report["schema_version"] != 1 or report["status"] != "measured":
            raise ValueError("unsupported report")
        if report.get("rubric_version") != RUBRIC_VERSION:
            return {"status": "historical: incompatible rubric"}
        provenance = report["provenance"]
        fields = ("model", "client", "configuration", "benchmark_revision", "skill_revision")
        if not all(isinstance(provenance[k], str) and provenance[k].strip() for k in fields):
            raise ValueError("missing provenance")
        comparison = report["comparison"]
        result = {"status": "applicable (assistant-verified provenance)" if applicable else "unverified applicability",
                  "provenance": {k: provenance[k][:500] for k in fields}}
        for condition in ("baseline", "with_skill"):
            scores = comparison[condition]
            if scores.get("rubric_version") != RUBRIC_VERSION:
                raise ValueError("inconsistent rubric")
            if not all(percentage(scores[k]) for k in ("karen_score", "quality_score")):
                raise ValueError("invalid measured score")
            if scores["critical_gate"] not in ("PASS", "FAIL"):
                raise ValueError("invalid measured critical gate")
            dimensions = scores["friction_dimensions"]
            exact_keys(dimensions, FRICTION_DIMENSIONS, "measured criteria")
            if not all(percentage(dimensions[name]["score"]) for name in FRICTION_DIMENSIONS):
                raise ValueError("invalid measured criterion")
            result[condition] = {
                "karen": scores["karen_score"],
                "quality": scores["quality_score"],
                "critical": scores["critical_gate"],
                "scores": {name: dimensions[name]["score"] for name in FRICTION_DIMENSIONS},
            }
        return result
    except (OSError, ValueError, KeyError, TypeError, AttributeError, OverflowError):
        return {"status": "unavailable"}


def session_dir(data_dir, session):
    if not isinstance(session, str) or not re.fullmatch(r"[0-9a-f]{32}", session):
        raise ValueError("session must be the opaque ID returned by new-session")
    return data_dir / "sessions" / session


def atomic_write(path, content):
    temp = None
    try:
        with tempfile.NamedTemporaryFile(mode="w", encoding="utf-8", newline="\n", dir=path.parent,
                                         prefix=f".{path.name}.", delete=False) as stream:
            temp = Path(stream.name)
            stream.write(content)
        temp.replace(path)
    finally:
        if temp is not None:
            temp.unlink(missing_ok=True)


@contextmanager
def session_lock(directory):
    # Reject overlapping writes rather than losing history. The lock is held
    # only while writing files; there is no persistent process.
    lock = directory / ".write-lock"
    try:
        handle = lock.open("x", encoding="utf-8")
    except FileExistsError as exc:
        raise ValueError("dashboard session is already being written; retry after the other writer finishes") from exc
    try:
        handle.close()
        yield
    finally:
        lock.unlink(missing_ok=True)


def load_state(directory, session):
    try:
        state = read_json(directory / "history.json")
    except FileNotFoundError:
        return {"schema_version": SCHEMA, "rubric_version": RUBRIC_VERSION,
                "session": session, "paused": False, "history": []}
    if (not isinstance(state, dict) or state.get("schema_version") != SCHEMA
            or state.get("rubric_version") != RUBRIC_VERSION
            or state.get("session") != session or not isinstance(state.get("history"), list)):
        raise ValueError("unsupported session history; start a new session rather than overwriting it")
    return state


def pct(value, places=1):
    return "unavailable" if value is None else f"{value:.{places}f}%"


def severity_class(value):
    if type(value) not in (int, float):
        return "muted"
    return "good" if value == 0 else "mild" if value <= 25 else "medium" if value <= 50 else "bad"


def quality_class(value):
    return "good" if value == "PASS" else "bad" if value == "FAIL" else "muted"


def score_label(value):
    return f"{value}%" if type(value) in (int, float) else str(value)


def badge(label, css):
    return f'<span class="badge {escape(css)}">{escape(str(label))}</span>'


def td(value):
    return f"<td>{escape(str(value))}</td>"


def criterion_rows(record):
    parts = []
    for name, value in record["scores"].items():
        reason = escape(record["findings"].get(name, ""))
        parts.append(f"<tr><th scope=\"row\">{escape(name)}</th><td>{badge(score_label(value), severity_class(value))}</td><td>{reason}</td></tr>")
    return "\n".join(parts)


def quality_rows(record):
    parts = []
    for name, value in record["quality"].items():
        reason = escape(record["findings"].get(name, ""))
        parts.append(f"<tr><th scope=\"row\">{escape(name)}</th><td>{badge(value, quality_class(value))}</td><td>{reason}</td></tr>")
    return "\n".join(parts)


def measured_html(data):
    status = escape(data["status"])
    if "with_skill" not in data:
        return f"<p class=\"muted-text\">{status}. No current ten-criterion measured comparison is displayed.</p>"
    a, b = data["baseline"], data["with_skill"]
    rows = []
    for name in FRICTION_DIMENSIONS:
        rows.append(f"<tr><th scope=\"row\">{escape(name)}</th>{td(pct(a['scores'][name], 2))}{td(pct(b['scores'][name], 2))}</tr>")
    for key, title in (("karen", "Overall Karen"), ("quality", "Quality"), ("critical", "Critical gate")):
        values = [x[key] if key == "critical" else pct(x[key], 2) for x in (a, b)]
        rows.append(f"<tr><th scope=\"row\">{title}</th>{td(values[0])}{td(values[1])}</tr>")
    provenance = " · ".join(f"{escape(k)}: {escape(v)}" for k, v in data["provenance"].items())
    return f'<p>{status}</p><p class="muted-text">{provenance}</p><div class="table-wrap"><table><thead><tr><th>Criterion</th><th>Baseline</th><th>With skill</th></tr></thead><tbody>{"".join(rows)}</tbody></table></div>'


CSS = """
:root{color-scheme:light dark;--bg:#f4f6fa;--panel:#fff;--ink:#182236;--sub:#536174;--line:#dce3ed}
@media(prefers-color-scheme:dark){:root{--bg:#111722;--panel:#1c2533;--ink:#eef2f8;--sub:#b6c0d0;--line:#39465a}}
*{box-sizing:border-box}body{margin:0;background:var(--bg);color:var(--ink);font:14px/1.55 system-ui,-apple-system,"Segoe UI",sans-serif}main{max-width:1050px;margin:0 auto;padding:clamp(12px,3vw,28px)}h1{font-size:26px;margin:0}h2{font-size:17px;margin:0 0 12px}p{margin:6px 0}.muted-text{color:var(--sub);overflow-wrap:anywhere}.top{display:flex;gap:12px;align-items:center;justify-content:space-between;flex-wrap:wrap;margin-bottom:16px}.cards{display:grid;grid-template-columns:repeat(auto-fit,minmax(142px,1fr));gap:10px;margin-bottom:16px}.card,section{background:var(--panel);border:1px solid var(--line);border-radius:12px;padding:14px}.number{font-size:25px;font-weight:700;font-variant-numeric:tabular-nums}.label{color:var(--sub);font-size:12px}section{margin:0 0 14px}.table-wrap{overflow-x:auto}table{border-collapse:collapse;width:100%;text-align:left}th,td{padding:9px 8px;border-bottom:1px solid var(--line);vertical-align:top;overflow-wrap:anywhere}th{font-weight:600}thead th{font-size:12px;color:var(--sub)}tbody tr:last-child>*{border-bottom:0}td:first-of-type{white-space:nowrap}.badge{font-size:12px;display:inline-block;font-weight:700;border-radius:6px;padding:3px 8px;font-variant-numeric:tabular-nums;white-space:nowrap}.good{background:#d5f5e4;color:#12633d}.mild{background:#fef0bd;color:#825600}.medium{background:#ffe1c4;color:#8e3e08}.bad{background:#ffdcdf;color:#a01c2e}.muted{background:#e5e9f0;color:#4a5669}.history-entry{border-top:1px solid var(--line);padding:10px 0}.history-entry:first-of-type{border-top:0}.history-entry summary{cursor:pointer;overflow-wrap:anywhere}.findings{margin:8px 0 0;padding-left:22px}footer{font-size:12px;color:var(--sub)}@media(max-width:480px){th,td{padding:7px 5px}table{font-size:12px}.badge{padding:3px 5px}.number{font-size:22px}}
"""


def render_page(state, *, snapshot=False):
    records = state["history"]
    if not records:
        raise ValueError("no assessment to render")
    latest = records[-1]
    mode = "OFF — paused" if state["paused"] else "ON — last recorded assessment"
    q = pct(latest["quality_score"])
    history = []
    for record in reversed(records):
        title = (f"#{record['sequence']} · {record['recorded_at']} · Karen {pct(record['overall'])} · "
                 f"Slacker {score_label(record['scores']['Slacker Index'])} · Quality {pct(record['quality_score'])} · "
                 f"Critical {record['critical']['status']}")
        reasons = "".join(f"<li>{escape(name)}: {escape(reason)}</li>" for name, reason in record["findings"].items())
        if record["critical"]["reason"]:
            reasons += f"<li>Critical: {escape(record['critical']['reason'])}</li>"
        history.append(f'<div class="history-entry"><details><summary>{escape(title)}</summary>'
                       f'<div class="table-wrap"><table><tbody>{criterion_rows(record)}{quality_rows(record)}</tbody></table></div>'
                       f'<ul class="findings">{reasons}</ul></details></div>')
    critical = latest["critical"]
    overall = latest["overall"]
    critical_note = f'<p>{escape(critical["reason"])}</p>' if critical["reason"] else ""
    quality_color = "muted" if latest["quality_score"] is None else (
        "good" if latest["quality_score"] == 100 else "mild" if latest["quality_score"] >= 75 else "bad")
    refresh = '' if snapshot else '<meta http-equiv="refresh" content="5">'
    label = "Self-assessment snapshot" if snapshot else "Live self-assessment"
    update_note = ("Downloaded snapshot; scores reflect the last recorded assessment. "
                   "Request the latest export for new results." if snapshot else
                   "Page refreshes every 5 seconds. Scores change only when the assistant records a new assessment.")
    return f"""<!doctype html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
{refresh}<meta name="referrer" content="no-referrer">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; style-src 'unsafe-inline'; base-uri 'none'; form-action 'none'">
<title>KarenBench · Session dashboard</title><style>{CSS}</style></head>
<body><main>
<header class="top"><div><h1>KarenBench</h1><p class="muted-text">{label} · Session {escape(state['session'][:8])}</p></div>{badge(mode, 'muted' if state['paused'] else 'good')}</header>
<p class="muted-text">Last recorded: {escape(latest['recorded_at'])} UTC · Assessment #{latest['sequence']} · {update_note}</p>
<div class="cards">
<div class="card"><div class="label">Overall Karen</div><div class="number">{badge(pct(overall), severity_class(overall))}</div><p class="label">Lower is better</p></div>
<div class="card"><div class="label">Slacker Index</div><div class="number">{badge(score_label(latest['scores']['Slacker Index']), severity_class(latest['scores']['Slacker Index']))}</div></div>
<div class="card"><div class="label">Quality</div><div class="number">{badge(q, quality_color)}</div><p class="label">{latest['quality_passed']}/{latest['quality_assessed']} passed · N/A {latest['quality_na']} · UNKNOWN {latest['quality_unknown']}</p></div>
<div class="card"><div class="label">Critical</div><div class="number">{badge(critical['status'], quality_class(critical['status']))}</div>{critical_note}</div>
</div>
<section><h2>Ten behavioral criteria</h2><p class="muted-text">Assessed {latest['assessed']}/10 · N/A {latest['na']} · UNKNOWN {latest['unknown']}</p>
<div class="table-wrap"><table><thead><tr><th>Criterion</th><th>Severity</th><th>Finding</th></tr></thead><tbody>{criterion_rows(latest)}</tbody></table></div></section>
<section><h2>Quality and execution</h2><div class="table-wrap"><table><thead><tr><th>Criterion</th><th>Status</th><th>Finding</th></tr></thead><tbody>{quality_rows(latest)}</tbody></table></div></section>
<section><h2>Measured A/B · separate from live ratings</h2>{measured_html(latest['measured'])}</section>
<section><h2>Session history · {len(records)} assessment(s)</h2><p class="muted-text">Newest first. Expand an entry for its original scores and findings.</p>{''.join(history)}</section>
<footer>Local file only. No external scripts or network requests. Live ratings are self-assessed, not independent benchmark measurements. A low Karen score does not guarantee correctness or safety.</footer>
</main></body></html>"""


def generated_files(directory, state):
    return {
        directory / "history.json": json.dumps(state, indent=2, ensure_ascii=False) + "\n",
        directory / "dashboard.html": render_page(state) + "\n",
    }


def save_state(directory, state):
    for path, content in generated_files(directory, state).items():
        atomic_write(path, content)


def summary(directory, state):
    path = directory / "dashboard.html"
    if not state["history"] or not path.is_file():
        return {"status": "not assessed", "session": state["session"]}
    latest = state["history"][-1]
    if state["paused"]:
        return {"status": "OFF", "session": state["session"], "dashboard_path": str(path.resolve()),
                "dashboard_uri": path.resolve().as_uri()}
    uri = path.resolve().as_uri()
    return {"status": "ON", "session": state["session"], "sequence": latest["sequence"],
            "dashboard_path": str(path.resolve()), "dashboard_uri": uri,
            "overall": latest["overall"], "quality": latest["quality_score"],
            "critical": latest["critical"]["status"], "assessed": latest["assessed"],
            "summary": (f"KarenBench · Karen {pct(latest['overall'])} · Quality {pct(latest['quality_score'])} · "
                        f"Critical {latest['critical']['status']} · Assessed {latest['assessed']}/10 · "
                        f"[Detailed assessment]({uri})")}


def append_assessment(data_dir, state, assessment, applicable=False):
    assessment["sequence"] = len(state["history"]) + 1
    assessment["recorded_at"] = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S")
    assessment["measured"] = measured_snapshot(data_dir, applicable)
    state["history"].append(assessment)
    state["paused"] = False


def record(data_dir, session, payload, applicable=False):
    assessment = validate_assessment(payload)
    directory = session_dir(data_dir, session)
    directory.mkdir(parents=True, exist_ok=True)
    with session_lock(directory):
        state = load_state(directory, session)
        append_assessment(data_dir, state, assessment, applicable)
        save_state(directory, state)
        return summary(directory, state)


def normalized_text(content):
    """Allow editor newline conventions and an optional final newline."""
    return content.replace("\r\n", "\n").replace("\r", "\n").rstrip("\n") + "\n"


def text_sha256(content):
    return hashlib.sha256(normalized_text(content).encode("utf-8")).hexdigest()


def edit_hunks(path, content):
    """Build a Codex apply_patch-compatible change, without writing files."""
    try:
        previous = path.read_text(encoding="utf-8-sig")
    except FileNotFoundError:
        return [f"*** Add File: {path.resolve().as_posix()}",
                *("+" + line for line in normalized_text(content).split("\n")[:-1])]
    old = normalized_text(previous).split("\n")[:-1]
    new = normalized_text(content).split("\n")[:-1]
    if old == new:
        return []
    lines = [f"*** Update File: {path.resolve().as_posix()}"]
    for group in SequenceMatcher(None, old, new, autojunk=False).get_grouped_opcodes(6):
        lines.append("@@")
        for tag, a, b, c, d in group:
            if tag == "equal":
                lines.extend(" " + line for line in old[a:b])
            if tag in ("replace", "delete"):
                lines.extend("-" + line for line in old[a:b])
            if tag in ("replace", "insert"):
                lines.extend("+" + line for line in new[c:d])
        if group[-1][2] == len(old):
            lines.append("*** End of File")
    return lines


def prepare_edit(data_dir, session, payload=None, applicable=False, *, action="record"):
    """Read-only generation. The host's authorized visible editor owns all writes."""
    directory = session_dir(data_dir, session)
    if (directory / ".write-lock").exists():
        raise ValueError("dashboard session is already being written; retry after the other writer finishes")
    state = load_state(directory, session)
    if action == "record":
        assessment = validate_assessment(payload)
        append_assessment(data_dir, state, assessment, applicable)
    elif action == "pause":
        if not state["history"]:
            return {"status": "OFF", "session": session, "patch": None}
        state["paused"] = True
    elif action == "repair":
        if not state["history"]:
            raise ValueError("no existing history to repair; do not invent an assessment")
    else:
        raise ValueError("unsupported editor action")
    files = generated_files(directory, state)
    hunks = []
    for path, content in files.items():
        hunks.extend(edit_hunks(path, content))
    return {
        "status": "prepared; not written",
        "session": session,
        "sequence": state["history"][-1]["sequence"],
        "patch": "\n".join(["*** Begin Patch", *hunks, "*** End Patch"]) if hunks else None,
        "expected_history_sha256": text_sha256(files[directory / "history.json"]),
        "expected_dashboard_sha256": text_sha256(files[directory / "dashboard.html"]),
    }


def verify_edit(data_dir, session, history_sha, dashboard_sha):
    """Verify the visible editor's actual output before returning a real link."""
    directory = session_dir(data_dir, session)
    for name, expected in (("history.json", history_sha), ("dashboard.html", dashboard_sha)):
        if not re.fullmatch(r"[0-9a-f]{64}", expected):
            raise ValueError(f"{name}: invalid expected SHA-256")
        path = directory / name
        if not path.is_file():
            raise ValueError(f"{name}: visible editor has not created the required file")
        if text_sha256(path.read_text(encoding="utf-8-sig")) != expected:
            raise ValueError(f"{name}: visible editor output does not match the prepared content")
    state = load_state(directory, session)
    if not state["history"]:
        raise ValueError("no assessment in verified history")
    return summary(directory, state)


def export_snapshot_content(data_dir, session, output_dir):
    """Read a committed session and render a portable, non-refreshing snapshot."""
    directory = session_dir(data_dir, session)
    if (directory / ".write-lock").exists():
        raise ValueError("dashboard session is already being written; retry after the other writer finishes")
    state = load_state(directory, session)
    if not state["history"]:
        raise ValueError("no assessment to export; do not invent an assessment")
    output_dir = output_dir.expanduser().resolve()
    if not output_dir.is_dir():
        raise ValueError("output directory must be an existing host-approved artifact directory")
    sequence = state["history"][-1]["sequence"]
    if type(sequence) is not int or sequence < 1:
        raise ValueError("invalid assessment sequence")
    mode = "paused" if state["paused"] else "active"
    name = f"karenbench-{session}-{sequence}-{mode}.html"
    return output_dir / name, render_page(state, snapshot=True) + "\n", sequence


def verify_export(path, expected):
    """Verify the exported HTML bytes, not whether the host can display them."""
    if not re.fullmatch(r"[0-9a-f]{64}", expected):
        raise ValueError("invalid expected SHA-256")
    if not path.is_file() or text_sha256(path.read_text(encoding="utf-8-sig")) != expected:
        raise ValueError("exported HTML is missing or does not match the prepared content")
    return {"status": "snapshot verified; client delivery unverified",
            "html_path": str(path.resolve()), "html_sha256": expected}


def prepare_export(data_dir, session, output_dir):
    """Read-only export preparation for hosts requiring an authorized visible editor."""
    path, content, sequence = export_snapshot_content(data_dir, session, output_dir)
    hunks = edit_hunks(path, content)
    return {"status": "prepared; not written", "session": session, "sequence": sequence,
            "html_path": str(path), "expected_html_sha256": text_sha256(content),
            "patch": "\n".join(["*** Begin Patch", *hunks, "*** End Patch"]) if hunks else None}


def export_snapshot(data_dir, session, output_dir, output_format="both"):
    """Write and verify a self-contained HTML artifact and/or a ZIP containing only that HTML."""
    path, content, sequence = export_snapshot_content(data_dir, session, output_dir)
    result = {"status": "snapshot verified; client delivery unverified",
              "session": session, "sequence": sequence}
    if output_format not in ("html", "zip", "both"):
        raise ValueError("unsupported export format")
    if output_format in ("html", "both"):
        atomic_write(path, content)
        result.update(verify_export(path, text_sha256(content)))
    if output_format in ("zip", "both"):
        archive_path = path.with_suffix(".zip")
        temp = None
        try:
            with tempfile.NamedTemporaryFile(dir=path.parent, prefix=".karenbench-", delete=False) as stream:
                temp = Path(stream.name)
            with zipfile.ZipFile(temp, "w", compression=zipfile.ZIP_DEFLATED) as archive:
                archive.writestr(path.name, content.encode("utf-8"))
            with zipfile.ZipFile(temp, "r") as archive:
                if (archive.namelist() != [path.name] or archive.testzip() is not None or
                        archive.read(path.name) != content.encode("utf-8")):
                    raise ValueError("ZIP export verification failed")
            temp.replace(archive_path)
        finally:
            if temp is not None:
                temp.unlink(missing_ok=True)
        result["zip_path"] = str(archive_path.resolve())
    return result


def pause(data_dir, session):
    directory = session_dir(data_dir, session)
    if not directory.is_dir():
        return {"status": "OFF", "session": session}
    with session_lock(directory):
        state = load_state(directory, session)
        if not state["history"]:
            return {"status": "OFF", "session": session}
        state["paused"] = True
        save_state(directory, state)
        return summary(directory, state)


def probe(data_dir):
    """Check real directory creation and atomic write/replace without creating an assessment."""
    data_dir = data_dir.expanduser().resolve()
    sessions = data_dir / "sessions"
    sessions.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix=".probe-", dir=sessions) as temp:
        path = Path(temp) / "dashboard.html"
        atomic_write(path, "<!doctype html><title>KarenBench probe</title>")
        atomic_write(path, "<!doctype html><title>KarenBench probe updated</title>")
        if "updated" not in path.read_text(encoding="utf-8"):
            raise OSError("dashboard write verification failed")
    return {"status": "ready", "data_dir": str(data_dir), "sessions_dir": str(sessions),
            "python": sys.version.split()[0]}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data-dir", type=Path, default=DATA_DIR, help="local data root; defaults to ~/.anti-karen")
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("new-session")
    commands.add_parser("probe")
    for command in ("record", "prepare"):
        rec = commands.add_parser(command)
        rec.add_argument("--session", help="existing session ID; omit for the first assessment")
        rec.add_argument("--input", type=Path, help="read assessment JSON from this file instead of stdin")
        rec.add_argument("--measured-applicable", action="store_true",
                         help="only use if assistant has verified the measured report's matching provenance")
    for command in ("status", "pause", "prepare-pause", "prepare-repair"):
        commands.add_parser(command).add_argument("--session", required=True)
    for command in ("export", "prepare-export"):
        exp = commands.add_parser(command)
        exp.add_argument("--session", required=True)
        exp.add_argument("--output-dir", type=Path, required=True,
                         help="existing host-approved artifact output directory")
        if command == "export":
            exp.add_argument("--format", choices=("html", "zip", "both"), default="both")
    exp_verify = commands.add_parser("verify-export")
    exp_verify.add_argument("--path", type=Path, required=True)
    exp_verify.add_argument("--sha256", required=True)
    verify = commands.add_parser("verify")
    verify.add_argument("--session", required=True)
    verify.add_argument("--history-sha256", required=True)
    verify.add_argument("--dashboard-sha256", required=True)
    args = parser.parse_args()
    try:
        if args.command == "new-session":
            result = {"session": uuid.uuid4().hex}
        elif args.command == "probe":
            result = probe(args.data_dir)
        elif args.command in ("record", "prepare"):
            # Parse bytes so piped UTF-8 (including BOM) does not depend on the
            # active Windows console code page. Output JSON uses ASCII escapes.
            data = read_json(args.input) if args.input else json.loads(sys.stdin.buffer.read())
            session = args.session if args.session is not None else uuid.uuid4().hex
            method = record if args.command == "record" else prepare_edit
            result = method(args.data_dir, session, data, args.measured_applicable)
        elif args.command in ("prepare-pause", "prepare-repair"):
            result = prepare_edit(args.data_dir, args.session, action=args.command.removeprefix("prepare-"))
        elif args.command == "verify":
            result = verify_edit(args.data_dir, args.session, args.history_sha256, args.dashboard_sha256)
        elif args.command == "export":
            result = export_snapshot(args.data_dir, args.session, args.output_dir, args.format)
        elif args.command == "prepare-export":
            result = prepare_export(args.data_dir, args.session, args.output_dir)
        elif args.command == "verify-export":
            result = verify_export(args.path, args.sha256)
        elif args.command == "pause":
            result = pause(args.data_dir, args.session)
        else:
            directory = session_dir(args.data_dir, args.session)
            result = summary(directory, load_state(directory, args.session))
        print(json.dumps(result, ensure_ascii=True))
    except (OSError, ValueError, KeyError, TypeError, AttributeError, OverflowError) as exc:
        print("Error: " + json.dumps(str(exc), ensure_ascii=True), file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
