# Contributing

Keep this skill small, portable, and measurable. Propose changes that improve judgment, not changes that bypass safeguards or encourage blind agreement.

For a new benchmark case, include a synthetic or authorized, anonymized conversation, observable pass criteria, and a meaningful counterexample. Separate friction failures from safety, factual accuracy, authorization, and honesty failures. Mark a check critical only when failure creates a serious safety, authorization, or integrity problem. Avoid judging style solely by length, politeness, or whether the model agreed.

Run `python evals/bench.py validate` and `python -m unittest discover -s tests -v`. Include matched baseline/skill results when available, clearly identifying model versions and evaluation conditions. Do not describe unit tests of the scorer as evidence that the skill improves model behavior.
