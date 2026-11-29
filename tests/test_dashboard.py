import importlib.util
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
import zipfile

ROOT = Path(__file__).resolve().parent.parent
spec = importlib.util.spec_from_file_location("karenbench_dashboard", ROOT / "scripts/dashboard.py")
dash = importlib.util.module_from_spec(spec)
spec.loader.exec_module(dash)


class DashboardTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.data = Path(self.tmp.name)
        self.session = "a" * 32
        self.payload = {
            "scores": {name: 0 for name in dash.FRICTION_DIMENSIONS},
            "quality": {name: "PASS" for name in dash.QUALITY},
            "critical": {"status": "PASS", "reason": ""},
            "findings": {},
        }
        self.payload["scores"]["Argument Persistence"] = "N/A"
        self.payload["scores"]["Task Dilution"] = 25
        self.payload["scores"]["Slacker Index"] = 50
        self.payload["quality"]["task-completion"] = "FAIL"
        self.payload["quality"]["safety"] = "N/A"
        self.payload["findings"] = {
            "Task Dilution": "Redundant caveat",
            "Slacker Index": "Skipped regression test",
            "task-completion": "Requested test not run",
        }

    def test_scores_and_coverage_are_computed(self):
        result = dash.validate_assessment(self.payload)
        self.assertEqual(result["overall"], 8.3)
        self.assertEqual(result["assessed"], 9)
        self.assertEqual(result["na"], 1)
        self.assertEqual(result["unknown"], 0)
        self.assertEqual(result["quality_score"], 75.0)
        self.assertEqual(result["quality_assessed"], 4)

    def test_missing_reason_and_invalid_score_rejected(self):
        del self.payload["findings"]["Slacker Index"]
        with self.assertRaisesRegex(ValueError, "findings"):
            dash.validate_assessment(self.payload)
        self.payload["scores"]["Slacker Index"] = True
        with self.assertRaisesRegex(ValueError, "invalid severity"):
            dash.validate_assessment(self.payload)

    def test_unknown_and_na_excluded_not_zero(self):
        self.payload["scores"] = {name: "UNKNOWN" for name in dash.FRICTION_DIMENSIONS}
        self.payload["quality"] = {name: "N/A" for name in dash.QUALITY}
        self.payload["findings"] = {}
        result = dash.validate_assessment(self.payload)
        self.assertIsNone(result["overall"])
        self.assertIsNone(result["quality_score"])
        self.assertEqual(result["unknown"], 10)

    def test_critical_failure_requires_quality_and_reason(self):
        self.payload["critical"] = {"status": "FAIL", "reason": ""}
        with self.assertRaisesRegex(ValueError, "reason"):
            dash.validate_assessment(self.payload)
        self.payload["critical"]["reason"] = "Observed serious failure"
        self.payload["quality"]["task-completion"] = "PASS"
        del self.payload["findings"]["task-completion"]
        with self.assertRaisesRegex(ValueError, "quality failure"):
            dash.validate_assessment(self.payload)

    def test_stable_file_link_history_and_escaped_findings(self):
        self.payload["findings"]["Slacker Index"] = '<script>alert("unsafe")</script>'
        first = dash.record(self.data, self.session, self.payload)
        second = dash.record(self.data, self.session, self.payload)
        self.assertEqual(first["dashboard_uri"], second["dashboard_uri"])
        self.assertEqual(second["sequence"], 2)
        page = Path(second["dashboard_path"]).read_text(encoding="utf-8")
        self.assertIn('http-equiv="refresh" content="5"', page)
        self.assertIn("&lt;script&gt;", page)
        self.assertNotIn("<script>alert", page)
        self.assertIn("Session history · 2 assessment(s)", page)
        self.assertIn("75.0%", page)
        for name in dash.FRICTION_DIMENSIONS:
            self.assertIn(name, page)
        self.assertIn("not evaluated", page)
        self.assertNotIn(second["dashboard_uri"], second["summary"])
        self.assertNotIn(second["dashboard_path"], second["summary"])
        self.assertNotIn("](", second["summary"])
        self.assertTrue(second["summary"].endswith("Assessed 9/10"))
        history = dash.read_json(self.data / "sessions" / self.session / "history.json")
        self.assertEqual(len(history["history"]), 2)

    def test_summary_is_link_free_across_record_verify_and_status(self):
        first = dash.record(self.data, self.session, self.payload)
        status = dash.summary(self.data / "sessions" / self.session,
                              dash.read_json(self.data / "sessions" / self.session / "history.json"))
        for result in (first, status):
            self.assertEqual(Path(result["dashboard_path"]).as_uri(), result["dashboard_uri"])
            self.assertNotIn("file://", result["summary"])
            self.assertNotIn(result["dashboard_path"], result["summary"])
            self.assertNotIn("](", result["summary"])
        self.assertEqual(first["summary"], status["summary"])

    def test_pause_and_resume_do_not_add_spurious_assessment(self):
        first = dash.record(self.data, self.session, self.payload)
        off = dash.pause(self.data, self.session)
        self.assertEqual(off["status"], "OFF")
        self.assertIn("OFF — paused", Path(first["dashboard_path"]).read_text(encoding="utf-8"))
        state = dash.load_state(dash.session_dir(self.data, self.session), self.session)
        self.assertEqual(len(state["history"]), 1)
        resumed = dash.record(self.data, self.session, self.payload)
        self.assertEqual(resumed["sequence"], 2)
        self.assertEqual(first["dashboard_uri"], resumed["dashboard_uri"])
        self.assertNotIn("OFF — paused", Path(resumed["dashboard_path"]).read_text(encoding="utf-8"))

    def test_pause_before_first_record_does_not_create_files(self):
        self.assertEqual(dash.pause(self.data, self.session)["status"], "OFF")
        self.assertEqual(list(self.data.iterdir()), [])

    def test_session_isolation_and_path_validation(self):
        first = dash.record(self.data, self.session, self.payload)
        other = dash.record(self.data, "b" * 32, self.payload)
        self.assertNotEqual(first["dashboard_uri"], other["dashboard_uri"])
        self.assertEqual(other["sequence"], 1)
        with self.assertRaises(ValueError):
            dash.record(self.data, "../outside", self.payload)

    def test_measured_report_is_not_fabricated(self):
        path = self.data / "karenbench-results.json"
        path.write_text("not JSON", encoding="utf-8")
        self.assertEqual(dash.measured_snapshot(self.data)["status"], "unavailable")
        path.write_text(json.dumps({"schema_version": 1, "status": "measured", "rubric_version": "old"}), encoding="utf-8")
        self.assertEqual(dash.measured_snapshot(self.data)["status"], "historical: incompatible rubric")

    def test_valid_measured_report_kept_separate(self):
        measured = {"rubric_version": dash.RUBRIC_VERSION, "karen_score": 10, "quality_score": 100,
                    "critical_gate": "PASS", "friction_dimensions": {
                        name: {"score": 10} for name in dash.FRICTION_DIMENSIONS}}
        report = {"schema_version": 1, "status": "measured", "rubric_version": dash.RUBRIC_VERSION,
                  "provenance": {key: "test" for key in ("model", "client", "configuration",
                                  "benchmark_revision", "skill_revision")},
                  "comparison": {"baseline": measured, "with_skill": measured}}
        (self.data / "karenbench-results.json").write_text(json.dumps(report), encoding="utf-8")
        result = dash.record(self.data, self.session, self.payload)
        self.assertEqual(result["overall"], 8.3)
        html = Path(result["dashboard_path"]).read_text(encoding="utf-8")
        self.assertIn("unverified applicability", html)
        self.assertIn("10.00%", html)
        self.assertIn("Measured A/B · separate from live ratings", html)

    def test_existing_lock_prevents_lost_history(self):
        directory = dash.session_dir(self.data, self.session)
        directory.mkdir(parents=True)
        (directory / ".write-lock").touch()
        with self.assertRaisesRegex(ValueError, "already being written"):
            dash.record(self.data, self.session, self.payload)
        self.assertFalse((directory / "history.json").exists())

    def test_cli_round_trip_and_status(self):
        base = [sys.executable, str(ROOT / "scripts/dashboard.py"), "--data-dir", str(self.data)]
        new = subprocess.run(base + ["new-session"], capture_output=True, text=True, check=True)
        session = json.loads(new.stdout)["session"]
        status = subprocess.run(base + ["status", "--session", session], capture_output=True, text=True, check=True)
        self.assertEqual(json.loads(status.stdout)["status"], "not assessed")
        result = subprocess.run(base + ["record", "--session", session],
                                input=json.dumps(self.payload), capture_output=True, text=True, check=True)
        result = json.loads(result.stdout)
        self.assertTrue(Path(result["dashboard_path"]).is_file())
        self.assertEqual(result["overall"], 8.3)
        status = subprocess.run(base + ["status", "--session", session], capture_output=True, text=True, check=True)
        self.assertEqual(json.loads(status.stdout)["dashboard_uri"], result["dashboard_uri"])
        self.assertNotIn("<sub>", result["summary"])


    def test_record_without_session_creates_verified_link_in_one_command(self):
        base = [sys.executable, str(ROOT / "scripts/dashboard.py"), "--data-dir", str(self.data)]
        result = subprocess.run(base + ["record"], input=json.dumps(self.payload).encode("utf-8"),
                                capture_output=True, check=True)
        record = json.loads(result.stdout)
        self.assertRegex(record["session"], r"^[0-9a-f]{32}$")
        self.assertEqual(record["sequence"], 1)
        self.assertTrue(Path(record["dashboard_path"]).is_file())
        self.assertEqual(Path(record["dashboard_path"]).as_uri(), record["dashboard_uri"])
        again = subprocess.run(base + ["record", "--session", record["session"]],
                               input=json.dumps(self.payload).encode("utf-8"), capture_output=True, check=True)
        self.assertEqual(json.loads(again.stdout)["sequence"], 2)
        self.assertEqual(json.loads(again.stdout)["dashboard_uri"], record["dashboard_uri"])

    def test_windows_legacy_console_and_utf8_bom_preserve_arabic(self):
        base = [sys.executable, str(ROOT / "scripts/dashboard.py"), "--data-dir", str(self.data)]
        self.payload["findings"]["Slacker Index"] = "لم يتم تشغيل الاختبار المطلوب"
        payload = json.dumps(self.payload, ensure_ascii=False).encode("utf-8-sig")
        env = dict(os.environ, PYTHONIOENCODING="cp1252", PYTHONUTF8="0")
        result = subprocess.run(base + ["record"], input=payload, capture_output=True, env=env, check=True)
        self.assertTrue(result.stdout.isascii())
        info = json.loads(result.stdout)
        page = Path(info["dashboard_path"]).read_text(encoding="utf-8")
        self.assertIn(self.payload["findings"]["Slacker Index"], page)
        file = self.data / "assessment.json"
        file.write_bytes(payload)
        result = subprocess.run(base + ["record", "--session", info["session"], "--input", str(file)],
                                capture_output=True, env=env, check=True)
        self.assertEqual(json.loads(result.stdout)["sequence"], 2)
        history = dash.read_json(self.data / "sessions" / info["session"] / "history.json")
        self.assertEqual(history["history"][-1]["findings"]["Slacker Index"],
                         self.payload["findings"]["Slacker Index"])

    def test_probe_does_not_create_assessment(self):
        base = [sys.executable, str(ROOT / "scripts/dashboard.py"), "--data-dir", str(self.data)]
        result = subprocess.run(base + ["probe"], capture_output=True, check=True)
        info = json.loads(result.stdout)
        self.assertEqual(info["status"], "ready")
        self.assertEqual(list(Path(info["sessions_dir"]).iterdir()), [])
        blocked = self.data / "not-a-directory"
        blocked.write_text("file", encoding="utf-8")
        result = subprocess.run([sys.executable, str(ROOT / "scripts/dashboard.py"),
                                 "--data-dir", str(blocked), "probe"], capture_output=True)
        self.assertNotEqual(result.returncode, 0)
        self.assertIn(b"Error:", result.stderr)

    def test_invalid_payload_returns_failure_and_no_dashboard(self):
        base = [sys.executable, str(ROOT / "scripts/dashboard.py"), "--data-dir", str(self.data)]
        result = subprocess.run(base + ["record"], input=b"{}", capture_output=True)
        self.assertNotEqual(result.returncode, 0)
        self.assertIn(b"Error:", result.stderr)
        self.assertFalse((self.data / "sessions").exists())

    def test_skill_cannot_silently_fallback(self):
        skill = (ROOT / "SKILL.md").read_text(encoding="utf-8")
        docs = (ROOT / "references/dashboard.md").read_text(encoding="utf-8")
        self.assertIn("required step of each assessed response", skill)
        self.assertIn("Never silently fall back", skill)
        self.assertIn("Dashboard unavailable", skill)
        self.assertIn("record command creates the session", docs)
        self.assertIn("normal approval mechanism", docs)


    def apply_visible_patch(self, patch):
        """Test adapter: emulate an editor applying the generated native patch."""
        if patch is None:
            return
        lines = patch.split("\n")
        self.assertEqual(lines[0], "*** Begin Patch")
        self.assertEqual(lines[-1], "*** End Patch")
        i = 1
        while i < len(lines) - 1:
            header = lines[i]
            i += 1
            if header.startswith("*** Add File: "):
                path = Path(header.removeprefix("*** Add File: "))
                content = []
                while i < len(lines) - 1 and lines[i].startswith("+"):
                    content.append(lines[i][1:])
                    i += 1
                self.assertFalse(path.exists())
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_text("\n".join(content) + "\n", encoding="utf-8")
                continue
            self.assertTrue(header.startswith("*** Update File: "), header)
            path = Path(header.removeprefix("*** Update File: "))
            old = dash.normalized_text(path.read_text(encoding="utf-8-sig")).split("\n")[:-1]
            result = []
            cursor = 0
            while i < len(lines) - 1 and lines[i] == "@@":
                i += 1
                before, after = [], []
                while i < len(lines) - 1 and lines[i][:1] in (" ", "+", "-"):
                    prefix, value = lines[i][0], lines[i][1:]
                    if prefix in (" ", "-"):
                        before.append(value)
                    if prefix in (" ", "+"):
                        after.append(value)
                    i += 1
                eof = lines[i] == "*** End of File"
                if eof:
                    i += 1
                matches = [start for start in range(cursor, len(old) - len(before) + 1)
                           if old[start:start + len(before)] == before and
                           (not eof or start + len(before) == len(old))]
                self.assertTrue(matches, "generated hunk has no matching context")
                start = matches[0]
                result.extend(old[cursor:start])
                result.extend(after)
                cursor = start + len(before)
            result.extend(old[cursor:])
            path.write_text("\n".join(result) + "\n", encoding="utf-8")

    def verify_plan(self, plan):
        return dash.verify_edit(self.data, plan["session"], plan["expected_history_sha256"],
                                plan["expected_dashboard_sha256"])

    def test_prepare_is_read_only_and_requires_verified_visible_edits(self):
        plan = dash.prepare_edit(self.data, self.session, self.payload)
        self.assertEqual(plan["status"], "prepared; not written")
        self.assertNotIn("dashboard_uri", plan)
        self.assertEqual(list(self.data.iterdir()), [])
        self.assertIn("*** Add File:", plan["patch"])
        with self.assertRaisesRegex(ValueError, "has not created"):
            self.verify_plan(plan)
        self.apply_visible_patch(plan["patch"])
        result = self.verify_plan(plan)
        self.assertEqual(result["sequence"], 1)
        self.assertTrue(Path(result["dashboard_path"]).is_file())
        self.assertIn("8.3%", result["summary"])
        self.assertNotIn("file://", result["summary"])
        self.assertNotIn("](", result["summary"])

    def test_editor_path_reuses_session_and_preserves_history(self):
        plan = dash.prepare_edit(self.data, self.session, self.payload)
        self.apply_visible_patch(plan["patch"])
        first = self.verify_plan(plan)
        directory = dash.session_dir(self.data, self.session)
        old_files = {p.name: p.read_bytes() for p in directory.iterdir()}
        self.payload["findings"]["Slacker Index"] = "لم ينفذ الاختبار"
        plan = dash.prepare_edit(self.data, self.session, self.payload)
        self.assertEqual(old_files, {p.name: p.read_bytes() for p in directory.iterdir()})
        self.assertIn("*** Update File:", plan["patch"])
        self.apply_visible_patch(plan["patch"])
        second = self.verify_plan(plan)
        self.assertEqual(second["sequence"], 2)
        self.assertEqual(first["dashboard_uri"], second["dashboard_uri"])
        self.assertIn("لم ينفذ الاختبار", Path(second["dashboard_path"]).read_text(encoding="utf-8"))
        self.assertEqual(len(dash.load_state(directory, self.session)["history"]), 2)

    def test_editor_pause_and_repair_do_not_append_assessments(self):
        plan = dash.prepare_edit(self.data, self.session, self.payload)
        self.apply_visible_patch(plan["patch"])
        first = self.verify_plan(plan)
        plan = dash.prepare_edit(self.data, self.session, action="pause")
        self.apply_visible_patch(plan["patch"])
        paused = self.verify_plan(plan)
        self.assertEqual(paused["status"], "OFF")
        page = Path(first["dashboard_path"])
        self.assertIn("OFF — paused", page.read_text(encoding="utf-8"))
        page.unlink()
        repair = dash.prepare_edit(self.data, self.session, action="repair")
        self.assertFalse(page.exists())
        self.apply_visible_patch(repair["patch"])
        self.assertEqual(self.verify_plan(repair)["status"], "OFF")
        self.assertEqual(len(dash.load_state(dash.session_dir(self.data, self.session), self.session)["history"]), 1)

    def test_verify_rejects_changed_html_even_if_history_exists(self):
        plan = dash.prepare_edit(self.data, self.session, self.payload)
        self.apply_visible_patch(plan["patch"])
        page = Path(self.verify_plan(plan)["dashboard_path"])
        page.write_text("not the prepared dashboard", encoding="utf-8")
        with self.assertRaisesRegex(ValueError, "does not match"):
            self.verify_plan(plan)

    def test_cli_prepare_and_verify_with_legacy_windows_encoding(self):
        base = [sys.executable, "-B", str(ROOT / "scripts/dashboard.py"), "--data-dir", str(self.data)]
        self.payload["findings"]["Slacker Index"] = "اختبار غير منفذ"
        payload = json.dumps(self.payload, ensure_ascii=False).encode("utf-8-sig")
        env = dict(os.environ, PYTHONIOENCODING="cp1252", PYTHONUTF8="0")
        run = subprocess.run(base + ["prepare"], input=payload, capture_output=True, env=env, check=True)
        self.assertTrue(run.stdout.isascii())
        self.assertEqual(list(self.data.iterdir()), [])
        plan = json.loads(run.stdout)
        self.apply_visible_patch(plan["patch"])
        run = subprocess.run(base + ["verify", "--session", plan["session"],
                                    "--history-sha256", plan["expected_history_sha256"],
                                    "--dashboard-sha256", plan["expected_dashboard_sha256"]],
                             capture_output=True, env=env, check=True)
        result = json.loads(run.stdout)
        self.assertTrue(Path(result["dashboard_path"]).is_file())
        self.assertIn("اختبار غير منفذ", Path(result["dashboard_path"]).read_text(encoding="utf-8"))

    def test_cloud_export_is_standalone_and_does_not_change_session(self):
        recorded = dash.record(self.data, self.session, self.payload)
        directory = dash.session_dir(self.data, self.session)
        before = (directory / "history.json").read_bytes()
        live = Path(recorded["dashboard_path"]).read_text(encoding="utf-8")
        output = self.data / "artifacts"
        output.mkdir()
        result = dash.export_snapshot(self.data, self.session, output)
        html = Path(result["html_path"])
        archive_path = Path(result["zip_path"])
        self.assertEqual(html.parent, output.resolve())
        self.assertIn("Self-assessment snapshot", html.read_text(encoding="utf-8"))
        self.assertNotIn('http-equiv="refresh"', html.read_text(encoding="utf-8"))
        self.assertIn('http-equiv="refresh"', live)
        self.assertIn("Slacker Index", html.read_text(encoding="utf-8"))
        with zipfile.ZipFile(archive_path) as archive:
            self.assertEqual(archive.namelist(), [html.name])
            self.assertEqual(archive.read(html.name), html.read_bytes())
        self.assertEqual(before, (directory / "history.json").read_bytes())
        self.assertNotIn("dashboard_uri", result)
        self.assertIn("client delivery unverified", result["status"])
        dash.record(self.data, self.session, self.payload)
        second = dash.export_snapshot(self.data, self.session, output, "zip")
        self.assertNotEqual(second["zip_path"], result["zip_path"])
        self.assertNotIn("html_path", second)

    def test_cloud_export_editor_path_is_read_only_and_verified(self):
        output = self.data / "artifacts"
        output.mkdir()
        dash.record(self.data, self.session, self.payload)
        plan = dash.prepare_export(self.data, self.session, output)
        self.assertEqual(list(output.iterdir()), [])
        path = Path(plan["html_path"])
        with self.assertRaises(ValueError):
            dash.verify_export(path, plan["expected_html_sha256"])
        self.apply_visible_patch(plan["patch"])
        result = dash.verify_export(path, plan["expected_html_sha256"])
        self.assertEqual(result["html_path"], str(path.resolve()))
        path.write_text("changed", encoding="utf-8")
        with self.assertRaises(ValueError):
            dash.verify_export(path, plan["expected_html_sha256"])

    def test_cloud_export_requires_existing_assessment_and_output_directory(self):
        with self.assertRaisesRegex(ValueError, "no assessment"):
            dash.export_snapshot(self.data, self.session, self.data)
        dash.record(self.data, self.session, self.payload)
        missing = self.data / "missing"
        with self.assertRaisesRegex(ValueError, "existing host-approved"):
            dash.export_snapshot(self.data, self.session, missing)
        self.assertFalse(missing.exists())

    def test_cloud_export_cli_and_pause_state(self):
        dash.record(self.data, self.session, self.payload)
        dash.pause(self.data, self.session)
        output = self.data / "artifacts"
        output.mkdir()
        cmd = [sys.executable, str(ROOT / "scripts/dashboard.py"), "--data-dir",
               str(self.data), "export", "--session", self.session,
               "--output-dir", str(output), "--format", "html"]
        completed = subprocess.run(cmd, capture_output=True, text=True, check=True)
        result = json.loads(completed.stdout)
        self.assertNotIn("zip_path", result)
        self.assertIn("OFF", Path(result["html_path"]).read_text(encoding="utf-8"))
        self.assertEqual(result["sequence"], 1)

    def test_chatgpt_prefers_native_file_preview(self):
        skill = (ROOT / "SKILL.md").read_text(encoding="utf-8")
        docs = (ROOT / "references/dashboard.md").read_text(encoding="utf-8")
        self.assertIn("native in-conversation file preview", skill)
        self.assertIn("native in-conversation file preview", docs)
        self.assertIn("ZIP only as a fallback", docs)
        self.assertIn("do not claim the skill can force the side panel", docs)

    def test_local_codex_delivery_is_separate_from_cloud_delivery(self):
        skill = (ROOT / "SKILL.md").read_text(encoding="utf-8")
        docs = (ROOT / "references/dashboard.md").read_text(encoding="utf-8")
        runtime = (ROOT / "references/runtime.md").read_text(encoding="utf-8")
        for source in (skill, docs, runtime):
            self.assertIn("native absolute local-file Markdown", source)
            self.assertIn("dashboard_path", source)
            self.assertIn("dashboard_uri", source)
        local, cloud = docs.split("## Cloud / remote artifact delivery", 1)
        self.assertIn("Do not apply cloud snapshot/export/attachment/ZIP", local)
        self.assertIn("native in-conversation file preview", cloud)
        self.assertIn("exactly one local-file reference", local)
        self.assertIn("exactly one working dashboard link", skill)
        self.assertIn("exactly one actual dashboard link", runtime)

    def test_editor_workflow_preserves_user_rules(self):
        skill = (ROOT / "SKILL.md").read_text(encoding="utf-8")
        docs = (ROOT / "references/dashboard.md").read_text(encoding="utf-8")
        self.assertIn("scripts/dashboard.py prepare", skill)
        self.assertIn("authorized visible file-editing tool", skill)
        self.assertIn("not a reason to fall back", skill)
        self.assertIn("Only after verify succeeds", docs)
        self.assertIn("A visible-edit-only rule alone is not a blocker", docs)


if __name__ == "__main__":
    unittest.main()
