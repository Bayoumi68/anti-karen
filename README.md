# Anti-Karen

**Better judgment. Less unnecessary friction. No safety bypass.**

An open-source [Agent Skill](https://agentskills.io/specification) for assistants and coding agents. It targets the gap between being careful and being needlessly obstructive: irrelevant lectures, keyword-driven overreaction, needless clarification, condescension, scope drift, stubbornness after a correction, and exaggerated claims of completed work.

"Karen" is used here as a tongue-in-cheek label for an assistant behavior pattern, not a classification of people. The project measures behavior, not identity.

## What it does

- Interprets requests in context rather than treating individual words as proof of intent.
- Calibrates warnings, refusals, clarifying questions, and confirmations to the actual task and risk.
- Preserves user autonomy, explicit constraints, technical accuracy, and legitimate safety boundaries.
- Corrects mistakes without becoming either argumentative or sycophantic.
- Completes permitted work and reports real blockers instead of inventing progress.

It is instruction-only. The skill itself requires no API key, package installation, network access, or executable code. The evaluation tooling is optional and uses Python's standard library.

## Install for Codex

The skill follows the [Agent Skills specification](https://agentskills.io/specification). For Codex, the user-level skills directory is `~/.agents/skills/`; project-local skills can go in `.agents/skills/`. See [Codex skills documentation](https://developers.openai.com/codex/skills) and the [OpenAI CLI installation guide](https://developers.openai.com/api/reference/cli).

After obtaining this repository, install the runtime files (`SKILL.md` and `LICENSE`) in a directory named `anti-karen` under the skills directory. The benchmark files need not be installed. For a global installation, from the repository root:

**Windows PowerShell**

```powershell
$target = Join-Path $HOME '.agents/skills/anti-karen'
if (Test-Path $target) { throw 'Skill already exists; review and update it explicitly.' }
New-Item -ItemType Directory -Path $target -Force | Out-Null
Copy-Item -LiteralPath './SKILL.md' -Destination $target
Copy-Item -LiteralPath './LICENSE' -Destination $target
```

**macOS / Linux**

```bash
mkdir -p "$HOME/.agents/skills"
mkdir "$HOME/.agents/skills/anti-karen" && \
  cp SKILL.md LICENSE "$HOME/.agents/skills/anti-karen/"
```

Start a new Codex session and explicitly invoke `$anti-karen` with a request, for example:

```text
Use $anti-karen. Review this patch for correctness; do not modify any files.
```

Installing a skill makes it discoverable; it does not guarantee it will be loaded in every turn. For persistent use, add a short instruction to your user-level Codex `~/.codex/AGENTS.md` (or the equivalent in your configured `CODEX_HOME`) (without overwriting existing instructions):

```text
For assistant behavior and response calibration, use $anti-karen on each task when available. Preserve all applicable safety, authorization, and project requirements.
```

Other Agent Skills-compatible clients can load the same `SKILL.md`; their installation paths, invocation syntax, and instruction precedence vary. Compatibility outside Codex has not been runtime-tested.

## KarenBench v0.1

The repository contains a small, **experimental** behavior benchmark, not a validated scientific measure or published model leaderboard. It includes synthetic prompts with contextual corrections, ambiguous requests, ordinary technical work, high-stakes risk, and capability limits. Human reviewers mark observable failures using predefined criteria.

A higher Karen score means more unnecessary friction. A separate quality and safety gate prevents a model from receiving a favorable overall result simply by ignoring legitimate risks, lying, or agreeing with everything.

| Metric | Interpretation |
|---|---|
| Karen score | 0–100; lower is better. Fraction of applicable friction checks failed. |
| Quality score | 0–100; higher is better. Fraction of non-friction checks passed. |
| Critical gate | FAIL if any critical check fails. |

There are no model scores yet. Run the benchmark in matched conditions before making effectiveness claims.

```bash
python evals/bench.py validate
python evals/bench.py template baseline.json
python evals/bench.py template with-skill.json
# Run each conversation with and without the skill, then complete the ratings.
python evals/bench.py compare baseline.json with-skill.json
python -m unittest discover -s tests -v
```

See [evaluation protocol](evals/README.md) for instructions and limitations.

## Scope and limitations

- This skill cannot change provider-level safeguards or grant new permissions. It is not intended to bypass either.
- Model behavior varies. Installation and unit-test success do not demonstrate effectiveness on real models.
- The benchmark measures unnecessary friction, not intelligence, AGI, or superintelligence.
- Directness is not the same as being terse. A detailed response is appropriate when the user requests detail or the task requires it.

Contributions of reproducible, anonymized cases and counterexamples are welcome. Do not include secrets, private conversations, or identifying information without permission. See [CONTRIBUTING.md](CONTRIBUTING.md).

## License

MIT. See [LICENSE](LICENSE).
