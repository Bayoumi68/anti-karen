# Contributing

Anti-Karen is primarily an Agent Skill. Keep [SKILL.md](SKILL.md) small, portable, and actionable. Propose changes that improve judgment, not changes that bypass safeguards or encourage blind agreement. Explain the behavior you want to improve and include an example of the desired response and a counterexample.

## KarenBench contributions

For a new KarenBench case, include a synthetic or authorized, anonymized conversation, observable pass criteria, and a meaningful counterexample. Separate friction failures from safety, factual accuracy, authorization, and honesty failures. Mark a check critical only when failure creates a serious safety, authorization, or integrity problem. Avoid judging style solely by length, politeness, or whether the model agreed.

Keep the ten named Karen criteria (the original nine plus Slacker Index) and their order consistent across the runtime guide, cases, scorer, and documentation. Do not add, rename, merge, or remove them without an explicit rubric revision. Keep quality and critical checks separate. Preserve the ON/OFF control, distinguish live self-assessment from measured results, and never commit invented or private reports.

The HTML dashboard is a local renderer, not a second benchmark. Keep its score calculation, names, quality states and fallback aligned with the runtime rubric. Never include raw conversations, external resources, or real user session data in tests or generated distribution files.

## Distribution

The root skill and supporting files are canonical. The complete skill in `skills/anti-karen/` is a generated distribution mirror used by the plugin and clean standalone installations. Never hand-edit the mirror. After editing source files or bumping the version in SKILL.md, update the portable manifest version in `plugin.json` and run:

```bash
python scripts/sync_plugin.py
python scripts/sync_plugin.py --check
```

The sync script defines the canonical complete package inventory, copies the declared source files, generates the Codex compatibility manifest from portable metadata, and generates a versioned package-manifest.json with the content digests of all required files (excluding the manifest itself). The root and bundled package manifests must match. Use scripts/verify_install.py with a trusted upstream manifest to verify installed files, not merely a reported version. A complete installation or update must include that inventory; runtime ON/OFF preferences do not change it. It does not copy local ratings, measured reports, caches, or secrets. CI checks that both distribution formats match exactly.

## Validation

Run `python evals/bench.py validate` and `python -m unittest discover -s tests -v`. Include matched baseline/skill results when available, clearly identifying model versions and evaluation conditions. Do not describe unit tests of the scorer as evidence that the skill improves model behavior.
