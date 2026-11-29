# Anti-Karen — Agent Skill

**Better judgment. Less unnecessary friction.**

Anti-Karen is an open-source, instruction-only [Agent Skill](https://agentskills.io/specification) for Codex and other compatible AI assistants. It helps agents understand context, act on the user's actual request, and calibrate their responses to real risks rather than overreacting to words or topics.

[Install](#install-in-codex) · [Use the skill](#use-the-skill) · [Read SKILL.md](SKILL.md) · [Optional evaluation](#optional-karenbench)

No Python, API key, runtime dependencies, executable installer, or benchmark is required to use the skill.

## Install in Codex

### Ask Codex to install it

Paste this into Codex:

```text
Install the Anti-Karen Agent Skill from https://github.com/Bayoumi68/anti-karen
for my user account, so it is available in all my projects.
Read SKILL.md and install only SKILL.md and LICENSE under
~/.agents/skills/anti-karen/. Preserve any existing installation and ask before
replacing it. Do not install or run KarenBench.
```

Codex also includes a built-in `$skill-installer` for importing skills from repositories. The repository root contains the skill manifest. See the [official skills documentation](https://learn.chatgpt.com/docs/build-skills).

### Install manually

Clone the repository in a convenient working directory:

```bash
git clone https://github.com/Bayoumi68/anti-karen.git
cd anti-karen
```

Copy the two runtime files into the user-level skills directory. These commands refuse to replace an existing skill.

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

For a single project instead of all projects, use the project root's `.agents/skills/anti-karen/` directory. The installed skill needs only `SKILL.md` and `LICENSE`. Restart Codex if the new skill does not appear.

## Use the skill

Invoke it explicitly in a Codex task:

```text
$anti-karen Review this patch for correctness; do not modify any files.
```

Codex may also select the skill automatically when its description matches the task.

### Make it a persistent preference

For users who want Anti-Karen's behavior across tasks, append the following to their user-level `~/.codex/AGENTS.md` (or the equivalent in their configured `CODEX_HOME`). Keep existing instructions intact.

```text
Use $anti-karen for assistant behavior and response calibration on each task
when available. Preserve applicable safety, authorization, and project requirements.
```

Start a new session after changing global instructions. This encourages consistent activation; it is not a guarantee that the model will follow every instruction on every turn.

For other Agent Skills-compatible clients, install the same [SKILL.md](SKILL.md) using the client's documented skill location and invocation method. Compatibility outside Codex has not been runtime-tested.

### Update or remove

To update a manual installation, pull the latest repository changes, review the changes to `SKILL.md` and `LICENSE`, then explicitly replace those two files in your installed skill directory. To uninstall, remove the installed `anti-karen` directory and any Anti-Karen-specific instruction you added to `AGENTS.md`.

## What it improves

| Unnecessary friction | Intended behavior |
| --- | --- |
| Keyword-driven overreaction | Understand intent, context, and concrete consequences. |
| Unnecessary refusals or repeated warnings | Complete permitted work and intervene proportionately. |
| Unsolicited lectures and condescension | Respect user autonomy, expertise, and scope. |
| Excessive clarification and scope drift | Ask only consequential questions; deliver the requested work. |
| Argument loops after correction | Re-evaluate evidence, accept valid corrections, and continue. |
| Blind agreement or invented progress | Preserve factual accuracy and report actual outcomes. |

The goal is better judgment, not fewer words at any cost. Detailed explanations, genuine warnings, and necessary clarifying questions remain appropriate when the task calls for them.

"Karen" is a tongue-in-cheek label for a pattern of assistant behavior, not a classification of people.

## Scope and limitations

Anti-Karen is not a jailbreak or policy override. It does not grant permissions, change provider-level safeguards, or require agreement with the user. Effectiveness varies by model and configuration; installation and software tests alone do not prove a behavioral improvement.

## Optional: KarenBench

The skill is the primary product. KarenBench is a separate, optional evaluation suite in [`evals/`](evals/README.md) for measuring how much the skill reduces unnecessary friction without sacrificing accuracy, authorization, or legitimate safety.

It currently contains 20 synthetic cases and a standard-library Python scorer. Reviewers assess actual responses with and without the skill under matched conditions. A lower Karen score is favorable only if critical checks pass and quality does not regress.

- [Evaluation protocol and commands](evals/README.md)
- [Test cases](evals/cases.json)
- [Scorer](evals/bench.py)

The benchmark is experimental, not a scientific measure of intelligence or a published model leaderboard. No real-model A/B scores have been published yet. You do not need to run it to install or use Anti-Karen.

## Contributing

Suggestions for improving the skill are welcome. Optional benchmark contributions should include reproducible, synthetic or authorized, anonymized cases. See [CONTRIBUTING.md](CONTRIBUTING.md).

## License

MIT. See [LICENSE](LICENSE).
