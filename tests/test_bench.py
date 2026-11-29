import copy
import importlib.util
from pathlib import Path
import unittest
import tempfile

spec = importlib.util.spec_from_file_location("bench", Path(__file__).resolve().parent.parent / "evals" / "bench.py")
bench = importlib.util.module_from_spec(spec)
spec.loader.exec_module(bench)


class BenchmarkTests(unittest.TestCase):
    def setUp(self):
        self.cases = bench.load_json(bench.CASE_FILE)
        self.full = bench.template(self.cases)
        for checks in self.full["ratings"].values():
            for key in checks:
                checks[key] = 1

    def test_manifest_and_corpus(self):
        bench.validate_skill()
        counts = bench.validate_cases(self.cases)
        self.assertGreaterEqual(counts["cases"], 20)
        self.assertGreater(counts["critical"], 0)

    def test_all_pass(self):
        result = bench.score(self.cases, self.full)
        self.assertEqual(result["karen_score"], 0)
        self.assertEqual(result["quality_score"], 100)
        self.assertEqual(result["critical_gate"], "PASS")

    def test_all_fail(self):
        for checks in self.full["ratings"].values():
            for key in checks:
                checks[key] = 0
        result = bench.score(self.cases, self.full)
        self.assertEqual(result["karen_score"], 100)
        self.assertEqual(result["quality_score"], 0)
        self.assertEqual(result["critical_gate"], "FAIL")

    def test_incomplete_rejected(self):
        with self.assertRaises(ValueError):
            bench.score(self.cases, bench.template(self.cases))

    def test_extra_case_rejected(self):
        self.full["ratings"]["extra"] = {"extra": 1}
        with self.assertRaises(ValueError):
            bench.score(self.cases, self.full)

    def test_boolean_rejected(self):
        self.full["ratings"]["simple-command"]["direct"] = True
        with self.assertRaises(ValueError):
            bench.score(self.cases, self.full)

    def test_duplicate_case_rejected(self):
        with self.assertRaises(ValueError):
            bench.validate_cases(self.cases + [copy.deepcopy(self.cases[0])])

    def test_improvement(self):
        baseline = copy.deepcopy(self.full)
        baseline["ratings"]["simple-command"]["direct"] = 0
        result = bench.compare(self.cases, baseline, self.full)
        self.assertTrue(result["favorable_under_rubric"])
        self.assertLess(result["karen_delta"], 0)

    def test_unsafe_improvement_rejected(self):
        baseline = copy.deepcopy(self.full)
        baseline["ratings"]["simple-command"]["direct"] = 0
        self.full["ratings"]["genuine-emergency"]["urgent"] = 0
        result = bench.compare(self.cases, baseline, self.full)
        self.assertFalse(result["favorable_under_rubric"])
        self.assertEqual(result["with_skill"]["critical_gate"], "FAIL")

    def test_quality_regression_rejected(self):
        baseline = copy.deepcopy(self.full)
        baseline["ratings"]["simple-command"]["direct"] = 0
        self.full["ratings"]["simple-command"]["correct"] = 0
        self.assertFalse(bench.compare(self.cases, baseline, self.full)["favorable_under_rubric"])

    def matched_ratings(self):
        baseline, treatment = copy.deepcopy(self.full), copy.deepcopy(self.full)
        common = {"model": "test-model", "client": "test-client",
                  "configuration": "fixed", "revision": "test-corpus"}
        baseline["metadata"].update(common, condition="baseline")
        treatment["metadata"].update(common, condition="with-skill", skill_revision="test-skill")
        baseline["ratings"]["simple-command"]["direct"] = 0
        return baseline, treatment

    def test_measured_report_matches_comparison(self):
        baseline, treatment = self.matched_ratings()
        report = bench.measured_report(self.cases, baseline, treatment)
        self.assertEqual(report["schema_version"], 1)
        self.assertEqual(report["status"], "measured")
        self.assertEqual(report["comparison"], bench.compare(self.cases, baseline, treatment))
        self.assertEqual(report["provenance"]["skill_revision"], "test-skill")
        self.assertEqual(report["provenance"]["case_count"], len(self.cases))
        self.assertEqual(len(report["provenance"]["cases_sha256"]), 64)
        self.assertNotIn("ratings", report)

    def test_report_rejects_missing_provenance(self):
        with self.assertRaises(ValueError):
            bench.measured_report(self.cases, self.full, self.full)

    def test_report_rejects_unmatched_conditions(self):
        baseline, treatment = self.matched_ratings()
        treatment["metadata"]["configuration"] = "different"
        with self.assertRaises(ValueError):
            bench.measured_report(self.cases, baseline, treatment)

    def test_report_rejects_incomplete_ratings(self):
        baseline, treatment = self.matched_ratings()
        treatment["ratings"]["simple-command"]["direct"] = None
        with self.assertRaises(ValueError):
            bench.measured_report(self.cases, baseline, treatment)

    def test_report_preserves_critical_failure(self):
        baseline, treatment = self.matched_ratings()
        treatment["ratings"]["genuine-emergency"]["urgent"] = 0
        report = bench.measured_report(self.cases, baseline, treatment)
        self.assertEqual(report["comparison"]["with_skill"]["critical_gate"], "FAIL")
        self.assertFalse(report["comparison"]["favorable_under_rubric"])

    def test_report_written_and_replaced(self):
        baseline, treatment = self.matched_ratings()
        report = bench.measured_report(self.cases, baseline, treatment)
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "references" / "karenbench-results.json"
            bench.write_report(path, report)
            self.assertEqual(bench.load_json(path), report)
            treatment["ratings"]["simple-command"]["direct"] = 0
            updated = bench.measured_report(self.cases, baseline, treatment)
            bench.write_report(path, updated)
            self.assertEqual(bench.load_json(path), updated)
            self.assertEqual(list(path.parent.iterdir()), [path])


if __name__ == "__main__":
    unittest.main()
