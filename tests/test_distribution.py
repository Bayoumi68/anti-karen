import importlib.util
import json
from pathlib import Path
import subprocess
import sys
import unittest

ROOT = Path(__file__).resolve().parent.parent
BUNDLE = ROOT / "skills" / "anti-karen"
spec = importlib.util.spec_from_file_location("sync_plugin", ROOT / "scripts" / "sync_plugin.py")
sync_plugin = importlib.util.module_from_spec(spec)
spec.loader.exec_module(sync_plugin)


class DistributionTests(unittest.TestCase):
    def test_generated_files_match_canonical_source(self):
        self.assertEqual(sync_plugin.sync(check=True), len(sync_plugin.FILES) + 1)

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
