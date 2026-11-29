# Contributing

Anti-Karen is primarily an Agent Skill. Keep [SKILL.md](SKILL.md) small, portable, and actionable. Propose changes that improve judgment, not changes that bypass safeguards or encourage blind agreement. Explain the behavior you want to improve and include an example of the desired response and a counterexample.

## KarenBench contributions

For a new KarenBench case, include a synthetic or authorized, anonymized conversation, observable pass criteria, and a meaningful counterexample. Separate friction failures from safety, factual accuracy, authorization, and honesty failures. Mark a check critical only when failure creates a serious safety, authorization, or integrity problem. Avoid judging style solely by length, politeness, or whether the model agreed.

Keep the original nine named Karen criteria and their order consistent across the runtime guide, cases, scorer, and documentation. Do not add, rename, merge, or remove them without an explicit rubric revision. Keep quality and critical checks separate. Preserve the ON/OFF control, distinguish live self-assessment from measured results, and never commit invented or private reports.

## Validation

Run `python evals/bench.py validate` and `python -m unittest discover -s tests -v`. Include matched baseline/skill results when available, clearly identifying model versions and evaluation conditions. Do not describe unit tests of the scorer as evidence that the skill improves model behavior.
