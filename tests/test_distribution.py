import importlib.util
import json
from pathlib import Path
import subprocess
import shutil
import tempfile
import sys
import unittest

ROOT = Path(__file__).resolve().parent.parent
BUNDLE = ROOT / "skills" / "anti-karen"
spec = importlib.util.spec_from_file_location("sync_plugin", ROOT / "scripts" / "sync_plugin.py")
sync_plugin = importlib.util.module_from_spec(spec)
spec.loader.exec_module(sync_plugin)


class DistributionTests(unittest.TestCase):
    def test_generated_files_match_canonical_source(self):
        self.assertEqual(sync_plugin.sync(check=True), len(sync_plugin.FILES) + 3)

    def test_one_discoverable_skill_in_plugin_bundle(self):
        self.assertEqual(list((ROOT / "skills").rglob("SKILL.md")), [BUNDLE / "SKILL.md"])
        for filename in ("LICENSE", "references/runtime.md", "evals/bench.py",
                         "evals/cases.json", "evals/README.md", "tests/test_bench.py",
                         "references/dashboard.md", "scripts/dashboard.py", "tests/test_dashboard.py"):
            self.assertTrue((BUNDLE / filename).is_file(), filename)

    def test_complete_update_contract_and_runtime_setting_are_separate(self):
        skill = (BUNDLE / "SKILL.md").read_text(encoding="utf-8")
        readme = (BUNDLE / "README.md").read_text(encoding="utf-8")
        self.assertIn("complete current release", skill)
        self.assertIn("not a permanent exclusion", skill)
        self.assertIn("Install the bundled KarenBench even when", skill)
        self.assertIn("otherwise KarenBench is ON by default", skill)
        self.assertIn("Never attribute an exclusion to the user", skill)
        self.assertIn("Updating only SKILL.md is not a complete update", readme)
        self.assertIn("package completeness, and ON/OFF state separately", readme)
        for filename in sync_plugin.FILES:
            self.assertTrue((BUNDLE / filename).is_file(), filename)

    def test_upstream_manifest_verifies_complete_and_incomplete_installations(self):
        upstream = ROOT / "package-manifest.json"
        manifest = json.loads(upstream.read_text(encoding="utf-8"))
        self.assertEqual(set(manifest["files"]), set(sync_plugin.FILES))
        self.assertEqual(manifest["version"], json.loads((ROOT / "plugin.json").read_text(encoding="utf-8"))["version"])
        cmd = [sys.executable, "-B", str(ROOT / "scripts/verify_install.py"),
               "--manifest", str(upstream), "--installed"]
        with tempfile.TemporaryDirectory() as tmp:
            target = Path(tmp) / "anti-karen"
            target.mkdir()
            # A version-correct but core-only skill is the regression case.
            shutil.copy2(BUNDLE / "SKILL.md", target / "SKILL.md")
            incomplete = subprocess.run(cmd + [str(target)], capture_output=True, text=True)
            self.assertEqual(incomplete.returncode, 1)
            result = json.loads(incomplete.stdout)
            self.assertEqual(result["installed_version"], manifest["version"])
            self.assertFalse(result["complete"])
            self.assertIn("evals/bench.py", result["missing"])
            self.assertIn("references/runtime.md", result["missing"])
            self.assertIn("scripts/dashboard.py", result["missing"])
            self.assertFalse(result["manifest_matches"])
            # A complete update repairs the missing files without touching user data.
            user_file = target / "user-settings.json"
            user_file.write_text('{"KarenBench":"OFF"}', encoding="utf-8")
            shutil.copytree(BUNDLE, target, dirs_exist_ok=True)
            verified = subprocess.run(cmd + [str(target)], capture_output=True, text=True, check=True)
            result = json.loads(verified.stdout)
            self.assertTrue(result["complete"])
            self.assertEqual(result["required_file_count"], len(sync_plugin.FILES) + 1)
            self.assertEqual(user_file.read_text(encoding="utf-8"), '{"KarenBench":"OFF"}')
            self.assertEqual(result["runtime_setting"], "not verified by file inventory")
            # The release manifest and version alone do not prove the installed content.
            (target / "evals/bench.py").write_text("# stale", encoding="utf-8")
            stale = subprocess.run(cmd + [str(target)], capture_output=True, text=True)
            self.assertEqual(stale.returncode, 1)
            self.assertIn("evals/bench.py", json.loads(stale.stdout)["modified"])

    def test_update_request_is_sufficient(self):
        skill = (BUNDLE / "SKILL.md").read_text(encoding="utf-8")
        self.assertIn("Update the skill", skill)
        self.assertIn("No additional request to include KarenBench is needed", skill)
        self.assertIn("upstream** manifest", skill)
        self.assertIn("core-only smoke test is not sufficient", skill)
        self.assertIn('update-mode: "complete-release"', skill)

    def test_marketplace_resolves_to_portable_plugin(self):
        manifest = json.loads((ROOT / "plugin.json").read_text(encoding="utf-8"))
        overlay = json.loads((ROOT / ".codex-plugin/plugin.json").read_text(encoding="utf-8"))
        market = json.loads((ROOT / ".agents/plugins/marketplace.json").read_text(encoding="utf-8"))
        self.assertEqual(market["name"], manifest["name"])
        self.assertEqual(len(market["plugins"]), 1)
        entry = market["plugins"][0]
        self.assertEqual(entry["name"], manifest["name"])
        self.assertEqual(entry["source"], {"source": "local", "path": "./"})
        self.assertEqual(entry["policy"]["installation"], "AVAILABLE")
        self.assertEqual(manifest["version"], overlay["version"])
        self.assertEqual(overlay["skills"], "./skills/")
        self.assertEqual(manifest["extensions"]["com.openai"]["interface"], overlay["interface"])

    def test_bundled_benchmark_uses_persistent_report_outside_package(self):
        spec = importlib.util.spec_from_file_location("bundled_bench", BUNDLE / "evals/bench.py")
        bench = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(bench)
        self.assertEqual(bench.REPORT_FILE, Path.home() / ".anti-karen/karenbench-results.json")
        self.assertFalse(bench.REPORT_FILE.is_relative_to(BUNDLE))
        self.assertFalse((BUNDLE / "references/karenbench-results.json").exists())
        result = subprocess.run([sys.executable, str(BUNDLE / "evals/bench.py"), "validate"],
                                capture_output=True, text=True, check=True)
        self.assertEqual(json.loads(result.stdout)["cases"], 26)


if __name__ == "__main__":
    unittest.main()
