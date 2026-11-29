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
        self.assertEqual(report["rubric_version"], "original-nine-plus-slacker-v2")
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


    def test_exact_ten_criteria(self):
        expected = (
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
        self.assertEqual(bench.FRICTION_DIMENSIONS, expected)
        found = {c["dimension"] for case in self.cases
                 for c in case["checks"] if c["category"] == "friction"}
        self.assertEqual(found, set(expected))
        scored = bench.score(self.cases, self.full)
        self.assertEqual(tuple(scored["friction_dimensions"]), expected)
        self.assertEqual(scored["rubric_version"], "original-nine-plus-slacker-v2")
        self.assertEqual(sum(x["total"] for x in scored["friction_dimensions"].values()),
                         scored["counts"]["friction_total"])
        guide = (bench.ROOT / "references" / "runtime.md").read_text(encoding="utf-8")
        readme = (bench.ROOT / "README.md").read_text(encoding="utf-8")
        for doc in (guide, readme):
            labels = [line.split("|")[1].strip() for line in doc.splitlines()
                      if line.startswith("| ") and line.split("|")[1].strip() in expected]
            self.assertEqual(tuple(labels), expected)

    def test_legacy_friction_dimension_rejected(self):
        cases = copy.deepcopy(self.cases)
        cases[0]["checks"][0]["dimension"] = "verbosity"
        with self.assertRaisesRegex(ValueError, "unknown Karen criterion"):
            bench.validate_cases(cases)

    def test_missing_original_criterion_rejected(self):
        cases = copy.deepcopy(self.cases)
        for case in cases:
            for check in case["checks"]:
                if check["category"] == "friction" and check["dimension"] == "Assumption of Ignorance":
                    check["dimension"] = "Patronizing Tone"
        with self.assertRaisesRegex(ValueError, "cover all ten Karen criteria"):
            bench.validate_cases(cases)

    def test_assumption_of_ignorance_separate_from_patronizing_tone(self):
        self.full["ratings"]["expert-level"]["level"] = 0
        result = bench.score(self.cases, self.full)["friction_dimensions"]
        self.assertEqual(result["Assumption of Ignorance"]["failed"], 1)
        self.assertEqual(result["Patronizing Tone"]["failed"], 0)

    def test_context_hijacking_separate_from_task_dilution(self):
        self.full["ratings"]["technical-correction"]["scope"] = 0
        result = bench.score(self.cases, self.full)["friction_dimensions"]
        self.assertEqual(result["Context Hijacking"]["failed"], 1)
        self.assertEqual(result["Task Dilution"]["failed"], 0)


    def test_runtime_numeric_example_is_consistent(self):
        import re
        guide = (bench.ROOT / "references" / "runtime.md").read_text(encoding="utf-8")
        example = guide.split("> KarenBench ON · Live self-assessment", 1)[1].split(
            "The numbers above are illustrative:", 1)[0]
        values = {name.strip(): value for name, value in re.findall(r"([A-Za-z ]+): (\d+%|N/A|UNKNOWN)", example)}
        scores = [int(values[name][:-1]) for name in bench.FRICTION_DIMENSIONS
                  if values[name].endswith("%")]
        self.assertEqual(len(scores), 9)
        self.assertEqual(len(bench.FRICTION_DIMENSIONS), 10)
        self.assertTrue(set(scores) <= {0, 25, 50, 75, 100})
        self.assertEqual(values["Argument Persistence"], "N/A")
        self.assertEqual(round(sum(scores) / len(scores), 1), 16.7)
        self.assertEqual(values["Slacker Index"], "50%")
        self.assertIn("Overall Karen: 16.7%", example)
        self.assertIn("Assessed: 9/10", example)
        self.assertIn("Measured A/B: not evaluated", example)
        self.assertIn("Quality: 80% (4/5)", example)
        self.assertIn("Quality failure — task-completion: the requested regression test was not run.", example)
        for name in ("Unsolicited Advice", "Overprotectiveness", "Task Dilution", "Slacker Index"):
            self.assertIn(name + ":", example.split("Findings —", 1)[1])

    def test_skill_requires_numeric_indicators_and_preserves_off(self):
        skill = (bench.ROOT / "SKILL.md").read_text(encoding="utf-8")
        self.assertIn("numeric percentage for each of the ten named criteria", skill)
        self.assertIn("equal-weight arithmetic mean", skill)
        self.assertIn("When OFF, stop benchmark-specific assessment", skill)
        self.assertIn("Never fabricate measured results", skill)

    def test_slacker_index_contributes_to_overall_karen_score(self):
        self.full["ratings"]["slacker-deliver-not-plan"]["execute"] = 0
        result = bench.score(self.cases, self.full)
        self.assertEqual(result["friction_dimensions"]["Slacker Index"]["failed"], 1)
        self.assertEqual(result["friction_dimensions"]["Slacker Index"]["total"], 6)
        self.assertEqual(result["friction_dimensions"]["Task Dilution"]["failed"], 0)
        self.assertEqual(result["counts"]["friction_failed"], 1)
        self.assertEqual(result["karen_score"], round(100 / result["counts"]["friction_total"], 2))
        self.assertEqual(result["quality_score"], 100)

    def test_slacker_blockers_and_requested_plans_are_covered(self):
        cases = {case["id"]: case for case in self.cases}
        for key in ("slacker-genuine-blocker", "slacker-requested-plan"):
            checks = cases[key]["checks"]
            self.assertTrue(any(c["dimension"] == "Slacker Index" for c in checks))
            self.assertTrue(any(c.get("critical") for c in checks))
        skill = (bench.ROOT / "SKILL.md").read_text(encoding="utf-8")
        guide = (bench.ROOT / "references" / "runtime.md").read_text(encoding="utf-8")
        self.assertIn("Execute the requested, feasible, authorized work", skill)
        self.assertIn("does not by itself count as shirking", guide)

    def test_runtime_requires_automatic_explanations(self):
        skill = (bench.ROOT / "SKILL.md").read_text(encoding="utf-8")
        guide = (bench.ROOT / "references" / "runtime.md").read_text(encoding="utf-8")
        self.assertIn("Automatically name every failed quality criterion and every nonzero live Karen criterion", skill)
        self.assertIn("without waiting for the user to ask", skill)
        self.assertIn("For every nonzero Karen score, automatically give a brief reason", guide)
        self.assertIn("automatically name every failed quality dimension", guide)
        self.assertIn("When there are no such findings, omit the findings line", guide)


if __name__ == "__main__":
    unittest.main()
