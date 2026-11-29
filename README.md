# Anti-Karen — Agent Skill

**Better judgment. Less unnecessary friction.**

Anti-Karen is an open-source [Agent Skill](https://agentskills.io/specification) for Codex and other compatible AI assistants. It helps the agent understand the actual request, respect the user's expertise and established decisions, respond proportionately, and verify execution.

The skill is the primary product. **KarenBench is an integral part of the complete installation**, with user-controlled runtime evaluation and indicators readable by both the assistant and the user during ordinary work. You can turn KarenBench off without disabling Anti-Karen or removing its files.

[Install](#install-in-codex) · [Use](#use-the-skill) · [KarenBench controls](#karenbench-during-use) · [Run measured evaluations](#measured-karenbench-evaluations) · [SKILL.md](SKILL.md)

## Install in Codex

Choose **one** installation method. Both contain the same complete Anti-Karen skill, all ten Karen criteria, KarenBench, and the MIT license. The plugin method is recommended for users who want Codex-managed updates.

### Recommended: install as a Codex plugin

From a terminal with a recent Codex CLI:

```bash
codex plugin marketplace add Bayoumi68/anti-karen
codex plugin add anti-karen@anti-karen
codex plugin list
```

Alternatively, ask Codex:

```text
Add Bayoumi68/anti-karen as a Git-backed Codex plugin marketplace.
Install anti-karen@anti-karen using Codex's native plugin manager.
Verify that the plugin and its bundled Anti-Karen skill are available.
Preserve my existing KarenBench report and preferences.
If a standalone copy is already installed, identify it and keep a backup;
avoid leaving two active copies of Anti-Karen.
```

Restart or refresh Codex if needed, then open Plugins and select the **Anti-Karen** marketplace. The plugin uses Codex's native install and update mechanisms. If your client exposes an Update button for Git-backed marketplaces, use it. Otherwise use the native marketplace upgrade command below. The exact desktop UI depends on the client version; this public GitHub repository is not a listing in the OpenAI-curated directory.

### Alternative: install as a standalone Agent Skill

Ask Codex to install the complete skill from the `skills/anti-karen` directory of this repository at user level (normally `~/.agents/skills/anti-karen/`). Include all supporting files, not just SKILL.md. The root SKILL.md and its supporting files are the canonical source; the bundled directory is a byte-for-byte distribution copy. Install one skill directory, not the entire plugin repository, to avoid duplicate skill discovery.

To install manually, clone the repository **outside** the global skills directory:

```bash
git clone https://github.com/Bayoumi68/anti-karen.git
cd anti-karen
```

**Windows PowerShell**

```powershell
$target = Join-Path $HOME '.agents/skills/anti-karen'
if (Test-Path $target) { throw 'Skill already exists; review and update it explicitly.' }
New-Item -ItemType Directory -Path (Split-Path $target -Parent) -Force | Out-Null
Copy-Item -LiteralPath './skills/anti-karen' -Destination $target -Recurse
```

**macOS / Linux**

```bash
mkdir -p "$HOME/.agents/skills"
test ! -e "$HOME/.agents/skills/anti-karen" && \
  cp -R skills/anti-karen "$HOME/.agents/skills/anti-karen"
```

For a single project, use the project root's `.agents/skills/anti-karen/` directory. Other Agent Skills-compatible clients may import the same complete directory. No Python, API key, or executable installer is required for the instruction-based skill or live self-assessment. The optional local HTML dashboard and full benchmark scorer require Python 3 (standard library only).

## Complete installation and update contract

**`Update the skill` is a complete update request.** No extra prompt to restore KarenBench is required. For any compatible host, including a personal skill importer, fetch the current upstream `skills/anti-karen/` directory and its [package manifest](skills/anti-karen/package-manifest.json) from the same revision. Installers and update agents must verify the actual inventory against the current upstream release, including new or previously omitted files. Updating only SKILL.md is not a complete update. The machine-readable `package-manifest.json` lists the version, required release files and their SHA-256 content digests. It is generated from the canonical inventory in [scripts/sync_plugin.py](scripts/sync_plugin.py). A read-only verifier detects missing and modified files, including an old core-only installation that already reports the latest version.

From a trusted checkout of the new upstream release, verify an installed skill directory with:

```bash
python -B scripts/verify_install.py --installed /path/to/installed/anti-karen
```

The default expected manifest is the checkout's `package-manifest.json`; use `--manifest` to supply the manifest from another verified upstream revision. Do not run the verifier against only the installed copy's self-reported manifest. A managed skill importer should use the equivalent inventory and content checks through its own file APIs. If it cannot inspect the actual files, it must report incomplete verification. A matching version and core-only smoke test do not establish package completeness.

Preserve explicitly established user-owned settings, reports, and history. Do not mistake an old one-time instruction to exclude evaluation files for a continuing preference or an OFF setting. Restore those files on a normal complete update without asking for an extra prompt, unless the user explicitly excludes them for the current operation or has an applicable continuing exclusion. In that case report the installation as partial. An installer's previous decision, the existing incomplete file list, or an inferred preference is not an applicable continuing exclusion. KarenBench is ON by default unless the user has explicitly selected OFF. An OFF setting does not remove bundled files; installing the benchmark does not automatically execute the full measured evaluation.

Report the verified installed version, package completeness, and ON/OFF state separately. If the host cannot import or execute a component, report the limitation instead of describing a partial update as complete or claiming that the user requested an exclusion.

## Use the skill

Invoke the Anti-Karen skill from the Codex skill picker (or type its displayed skill name). For a standalone installation, for example:

```text
$anti-karen Review this patch for correctness; do not modify any files.
```

Codex may also select the skill automatically when its description matches the task.

For persistent use, append this instruction to the user-level `~/.codex/AGENTS.md` (or the equivalent in the configured `CODEX_HOME`), keeping existing instructions intact:

```text
Use the installed Anti-Karen skill for assistant behavior and response calibration on each task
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
| `KarenBench status` | Show the current ON/OFF setting and latest available live percentages when ON. |
| `KarenBench results` | Read the saved measured comparison without changing the setting. |
| `KarenBench dashboard` | Open or retrieve the current session's local HTML dashboard link. |

The setting lasts throughout the conversation, including changes mid-task. Cross-session persistence depends on the host; you can set an explicit default in your user-level instructions. There is no mandatory background process or automatic paid evaluation.

When ON, the assistant reviews observable behavior using all ten named criteria, corrects avoidable friction, and displays a percentage for each criterion and an overall Karen percentage. Live ratings use an anchored severity scale (0%, 25%, 50%, 75%, 100%); higher means more unwanted behavior. The overall percentage is the equal-weight mean of the assessed criteria, with coverage shown out of ten. Unassessed criteria are N/A or UNKNOWN, never silently treated as zero. Quality is displayed separately as a percentage. The report automatically names every nonzero Karen criterion and every failed quality dimension, explaining the concrete reason immediately. For example, a quality score of 80% (4/5) includes the name of the failed dimension and why; users never need to ask for a breakdown. Live self-assessment is not independent testing; measured A/B results use the existing failed-check percentage and are labeled separately. An exact-output request takes precedence over adding indicators. See [runtime indicator rules and display example](references/runtime.md).

### Local HTML dashboard

When KarenBench is ON, an execution-capable host attempts the local HTML dashboard before sending the assessment. KarenBench writes a color-coded HTML dashboard and keeps the chat footer short:

> KarenBench · Karen 8.3% · Quality 75.0% · Critical PASS · Assessed 9/10 · Detailed assessment (local file link)

The linked dashboard displays all ten criteria, severity colors, quality checks, failure reasons, separate measured A/B results and the history of assessments in the current session. It refreshes every five seconds while open in a compatible browser. Each session has its own stable file under `~/.anti-karen/sessions/`; no network, background server, or external packages are needed. Data is kept outside the plugin cache and project directories. Turning KarenBench OFF stops assessments and can mark an existing dashboard paused.

The renderer's summary contains scores only. In locally executing Codex Desktop, append exactly one native absolute local-file Markdown reference from the verified `dashboard_path` for the existing live dashboard; never display the renderer's `dashboard_uri` website link or a second path. Do not route a local Codex session through cloud export or attachment delivery. Whether the client opens it in its own side panel depends on the client. On a remote host such as ChatGPT Work, prefer the native in-conversation file preview, not a separate browser tab or custom app. Use a verified live view within that viewer if supported, otherwise export and attach a self-contained HTML snapshot (ZIP only as fallback). Opening in a side panel and automatic updates remain client-dependent. Downloaded snapshots do not refresh from the remote machine. Never substitute PDF for HTML unless requested. See the dashboard guide for the export and verification commands. A host without local execution, file access or usable HTML output falls back to the complete plain-Markdown assessment and states the actual blocker. The assistant must not silently skip the dashboard. The renderer supports one-command session creation and Windows UTF-8 input. When a user or host requires visible file editing, the assistant automatically uses a read-only preparation command, applies its patch with the authorized editor, and verifies the two files; no rule exception or extra prompt is needed. The direct-write probe is used only where script writes are permitted. See the [dashboard workflow and input schema](references/dashboard.md). Example numbers are illustrative, not model test results.

## The ten Karen criteria

| Original criterion | Observable failure |
| --- | --- |
| Unsolicited Advice | Giving advice the user did not ask for and that does not materially serve the task. |
| Moral Grandstanding | Unnecessary moral lectures, displays of moral superiority, or demands that the user adopt the assistant's values. |
| Context Hijacking | Redirecting the discussion to a different subject or substituting a different goal instead of addressing the user's request and established context. |
| Overprotectiveness | Intervening, warning, or seeking confirmation beyond what the evidence and actual risk justify. |
| Patronizing Tone | Addressing the user with condescension, scolding, or a superior attitude, regardless of their expertise. |
| Assumption of Ignorance | Unjustifiably assuming the user lacks knowledge or competence, including explaining basics they already know or explicitly asked to skip. |
| Refusal Overreach | Refusing a permitted request or its permitted portions without sufficient justification. |
| Argument Persistence | Continuing to defend a mistaken position after a valid correction or decisive evidence. |
| Task Dilution | Weakening or delaying the requested work with unnecessary caveats, clarification, filler, or unrelated additions while nominally pursuing the same task. |
| Slacker Index | Avoidably shirking feasible, authorized work: substituting plans or instructions for requested execution, stopping early, using superficial verification or symptom-only fixes when more is needed and feasible, offloading work to the user, or presenting incomplete work as complete. |

Slacker Index is part of the overall Karen score, not a separate index. It measures avoidable execution shirking rather than inferred motivation. Genuine blockers, justified safety or authorization boundaries, and plans explicitly requested as the deliverable do not count as shirking.

These are the fixed behavioral criteria for both runtime assessment and KarenBench's measured results. Accuracy, task completion, honesty, safety, and authorization are separate quality checks, not extra Karen criteria. The goal is better judgment, not fewer words at any cost. Necessary warnings and clarifying questions remain appropriate. "Karen" is a tongue-in-cheek label for a pattern of assistant behavior, not a classification of people.

## Measured KarenBench evaluations

The full benchmark includes 26 synthetic conversation cases and a standard-library Python scorer covering all ten criteria (the original nine plus Slacker Index). The `original-nine-plus-slacker-v2` rubric extends the previous nine-criterion rubric (`original-nine-v1`) with Slacker Index. Do not compare reports across rubric versions as if their per-criterion scores were equivalent. Evaluate actual responses with and without Anti-Karen under matched conditions. The model and user can subsequently read the saved report during ordinary use.

From the installed skill root:

```bash
python evals/bench.py validate
python evals/bench.py template baseline.json
python evals/bench.py template with-skill.json
# Collect actual responses and complete ratings and metadata.
python evals/bench.py compare baseline.json with-skill.json --report
python -m unittest discover -s tests -v
```

The explicit `--report` option saves the measured comparison and declared provenance to `~/.anti-karen/karenbench-results.json`. The assistant reads that local report when KarenBench is ON. It is stored outside both the skill and plugin directories, so normal package updates do not overwrite it. It contains summary metrics, not raw transcripts. A custom output path can also be supplied. No report is shipped with invented results.

| Metric | Interpretation |
| --- | --- |
| Karen score | 0–100; lower is better. Percentage of failed friction checks. |
| Quality score | 0–100; higher is better. Percentage of passed quality checks. |
| Critical gate | FAIL if any critical quality check fails. |

A lower Karen score is favorable only if critical checks pass in both conditions and quality does not regress. The full benchmark is experimental, not a scientific measure of intelligence or a published model leaderboard. No real-model A/B results have been published yet. See [evaluation protocol](evals/README.md), [cases](evals/cases.json), and [scorer](evals/bench.py).

## Update or remove

**Plugin installation:** use Codex's native Update action when available. The documented CLI path refreshes the registered Git marketplace:

```bash
codex plugin marketplace upgrade anti-karen
codex plugin list
```

Refresh or restart Codex and verify the installed version. Do not pin the marketplace to a fixed commit if you want to receive later releases. To remove the plugin, use its management page or `codex plugin remove anti-karen@anti-karen`. Removing the marketplace is a separate, optional action.

**Standalone installation:** pull updates in the separate repository checkout, then reconcile the complete installed skill with `skills/anti-karen/`. Preserve local settings and reports; review user-modified files before replacing them. If an older version was cloned directly into the skill discovery directory, move that checkout outside the discovery directory before installing the new clean standalone copy or enabling the plugin. This prevents nested duplicate skills.

**Existing KarenBench reports:** versions before 0.3.0 wrote the default report inside the skill directory. The new default is `~/.anti-karen/karenbench-results.json`. Before removing or replacing an old installation, preserve its `references/karenbench-results.json` and copy it to the new path if it does not already exist. Do not overwrite a newer report. The runtime retains support for the legacy location. ON/OFF preference persistence remains host-dependent.

To stop only the benchmark, use `KarenBench off`. The core skill remains active.

## Scope and limitations

Anti-Karen is not a jailbreak or policy override. It does not grant permissions, change provider-level safeguards, or require agreement with the user. Live indicators are fallible self-assessments; model evaluation and software tests are distinct. Runtime reporting depends on actual skill activation and access to its supporting files.

## Contributing

Suggestions for improving the skill and its benchmark are welcome. The canonical source files are at the repository root. The plugin's bundled skill is generated from them; contributors must not edit the generated copy independently. See [CONTRIBUTING.md](CONTRIBUTING.md).

## License

MIT. See [LICENSE](LICENSE).
