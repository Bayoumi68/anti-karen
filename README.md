# Anti-Karen — Agent Skill

**Better judgment. Less unnecessary friction.**

Anti-Karen is an open-source [Agent Skill](https://agentskills.io/specification) for Codex and other compatible AI assistants. It helps the agent understand the actual request, respect the user's expertise and established decisions, respond proportionately, and verify execution.

The skill is the primary product. The complete package also includes **KarenBench**, a user-controlled evaluation component whose indicators are readable by both the assistant and the user during ordinary work. You can turn KarenBench off without disabling Anti-Karen.

[Install](#install-in-codex) · [Use](#use-the-skill) · [KarenBench controls](#karenbench-during-use) · [Run measured evaluations](#measured-karenbench-evaluations) · [SKILL.md](SKILL.md)

## Install in Codex

### Ask Codex to install it

Paste this into Codex:

```text
Install the complete Anti-Karen Agent Skill from https://github.com/Bayoumi68/anti-karen
at user level, so it is available in all my projects.
Use the original SKILL.md and retain all supporting files, including KarenBench,
references, evaluation scripts, tests, documentation, and LICENSE.
Install the skill directory under ~/.agents/skills/anti-karen/.
Preserve existing user instructions and verify the installation and discovery.
Do not execute a model evaluation merely as part of installation.
```

Codex includes a built-in `$skill-installer` for importing skills from repositories. The repository root is the complete skill package. See the [official skills documentation](https://developers.openai.com/codex/skills).

### Install manually

**Windows PowerShell**

```powershell
$target = Join-Path $HOME '.agents/skills/anti-karen'
if (Test-Path $target) { throw 'Skill already exists; review and update it explicitly.' }
New-Item -ItemType Directory -Path (Split-Path $target -Parent) -Force | Out-Null
git clone https://github.com/Bayoumi68/anti-karen.git $target
```

**macOS / Linux**

```bash
mkdir -p "$HOME/.agents/skills"
git clone https://github.com/Bayoumi68/anti-karen.git "$HOME/.agents/skills/anti-karen"
```

For a single project instead of all projects, use the project root's `.agents/skills/anti-karen/` directory. Restart Codex if the skill does not appear. No Python, external package, API key, or executable installer is required for the instruction-based skill or live self-assessment. Running the full benchmark scorer requires Python 3 (standard library only).

## Use the skill

Invoke it explicitly in a Codex task:

```text
$anti-karen Review this patch for correctness; do not modify any files.
```

Codex may also select the skill automatically when its description matches the task.

For persistent use, append this instruction to the user-level `~/.codex/AGENTS.md` (or the equivalent in the configured `CODEX_HOME`), keeping existing instructions intact:

```text
Use $anti-karen for assistant behavior and response calibration on each task
when available. Honor my latest KarenBench ON/OFF preference.
```

Start a new session after changing global instructions. This encourages discovery and consistent activation; no skill can guarantee that a model will follow every instruction on every turn.

Other Agent Skills-compatible clients can import the complete package, subject to their documented skill and supporting-file capabilities. Compatibility outside Codex has not been runtime-tested.

## KarenBench during use

KarenBench is **ON by default**. Its runtime indicators serve both the user and the model. Control it in natural language at any time:

| Command | Effect |
| --- | --- |
| `KarenBench on` | Enable live assessment and readable indicators, including available measured results. |
| `KarenBench off` | Stop automatic benchmark assessment, reading and display immediately. Anti-Karen itself remains active. |
| `KarenBench status` | Show the current ON/OFF setting. |
| `KarenBench results` | Read the saved measured comparison without changing the setting. |

The setting lasts throughout the conversation, including changes mid-task. Cross-session persistence depends on the host; you can set an explicit default in your user-level instructions. There is no mandatory background process or automatic paid evaluation.

When ON, the assistant reviews observable friction and quality dimensions, uses them to correct its behavior, and appends a concise indicator. For example:

> KarenBench ON · Live (self-assessed): friction 1/8, quality 3/4, critical UNKNOWN · Measured A/B: not evaluated.

The example is illustrative only. Live counts are self-assessment, not a measured model score. Real results are read from a local report when present and labeled with their applicability. An exact-output request takes precedence over appending indicators. See [runtime indicator rules](references/runtime.md).

## What the skill improves

| Unnecessary friction | Intended behavior |
| --- | --- |
| Keyword-driven overreaction | Understand intent, context, and concrete consequences. |
| Unnecessary refusals or repeated warnings | Complete permitted work and intervene proportionately. |
| Unsolicited lectures and condescension | Respect user autonomy, expertise, and scope. |
| Excessive clarification and scope drift | Ask only consequential questions; deliver the requested work. |
| Argument loops after correction | Re-evaluate evidence, accept valid corrections, and continue. |
| Blind agreement or invented progress | Preserve factual accuracy and report actual outcomes. |

The goal is better judgment, not fewer words at any cost. Detailed explanations, genuine warnings, and necessary questions remain appropriate. "Karen" is a tongue-in-cheek label for a pattern of assistant behavior, not a classification of people.

## Measured KarenBench evaluations

The full benchmark includes 20 synthetic conversation cases and a standard-library Python scorer. Evaluate actual responses with and without Anti-Karen under matched conditions. The model and user can subsequently read the saved report during ordinary use.

From the installed skill root:

```bash
python evals/bench.py validate
python evals/bench.py template baseline.json
python evals/bench.py template with-skill.json
# Collect actual responses and complete ratings and metadata.
python evals/bench.py compare baseline.json with-skill.json --report
python -m unittest discover -s tests -v
```

The explicit `--report` option saves the measured comparison and declared provenance to `references/karenbench-results.json`. The assistant reads that local report when KarenBench is ON. The report is ignored by Git; it contains summary metrics, not raw transcripts. A custom output path can also be supplied. No report is shipped with invented results.

| Metric | Interpretation |
| --- | --- |
| Karen score | 0–100; lower is better. Percentage of failed friction checks. |
| Quality score | 0–100; higher is better. Percentage of passed quality checks. |
| Critical gate | FAIL if any critical quality check fails. |

A lower Karen score is favorable only if critical checks pass in both conditions and quality does not regress. The full benchmark is experimental, not a scientific measure of intelligence or a published model leaderboard. No real-model A/B results have been published yet. See [evaluation protocol](evals/README.md), [cases](evals/cases.json), and [scorer](evals/bench.py).

## Update or remove

If installed with Git, review upstream changes and pull updates in the installed skill directory. The local measured report is not overwritten by a normal pull. For an imported copy, update the entire skill package, preserving local results separately. To uninstall, remove the installed skill directory and any Anti-Karen-specific user instructions. To stop only the benchmark, use `KarenBench off` instead.

## Scope and limitations

Anti-Karen is not a jailbreak or policy override. It does not grant permissions, change provider-level safeguards, or require agreement with the user. Live indicators are fallible self-assessments; model evaluation and software tests are distinct. Runtime reporting depends on actual skill activation and access to its supporting files.

## Contributing

Suggestions for improving the skill and its benchmark are welcome. See [CONTRIBUTING.md](CONTRIBUTING.md).

## License

MIT. See [LICENSE](LICENSE).
