# Git Positioning System

## What it does

Git GPS reads hierarchical `ROUTER.md` files and uses routing strategies such as Jev to identify likely relevant files and directories for a coding task. It returns suggested paths or search roots for an agent to inspect before performing a broader repository search.

## Installation

Requires Python 3.10 or newer.

```sh
git clone https://github.com/JunjieChen12/GitPositioningSystem.git
cd GitPositioningSystem

python3 -m venv .venv
source .venv/bin/activate
python -m pip install -e .
```

On Windows PowerShell, activate with `.\.venv\Scripts\Activate.ps1`.

## Jev / OpenRouter setup

Jev requires an OpenRouter API key:

```sh
export OPENROUTER_API_KEY="<your-openrouter-api-key>"
```

Agents started by a background service, such as wheelchair, do not read your shell
profile. For those, put the key in `~/.config/git-gps/openrouter-key`, which Git GPS
reads when the variable is unset or blank. In Bash, this prompts for the key without echoing it:

```bash
(umask 077; f=~/.config/git-gps/openrouter-key; mkdir -p "${f%/*}" && touch "$f" && chmod 600 "$f" && read -rsp "OpenRouter key: " key && printf '%s\n' "$key" > "$f")
```

On Linux and macOS, the file is ignored if other users have any access to it.

Optionally, add this executable setting to your shell profile so the Codex hook can call Git GPS without manually activating the virtual environment. Adjust the path to your checkout:

```sh
export GIT_GPS_EXECUTABLE="$HOME/GitPositioningSystem/.venv/bin/git-gps"
```

## Usage

Run these commands from a repository containing a root `ROUTER.md`, or an `AGENTS.md` with path tables.

Single route:

```sh
git-gps route . "Where is Jev implemented?" --strategy jev --trace
```

Multiple routes:

```sh
git-gps route . \
  "Update Jev multi-route behavior and add tests" \
  --multi \
  --top-k 4 \
  --threshold 0.5 \
  --trace
```

Normal routing returns the best route. `--multi` uses Jev by default and returns multiple relevant locations. `--top-k` limits candidates selected per router, `--threshold` filters low-relevance routes, and `--trace` shows the routing path.

## ROUTER.md

At each router, Git GPS also offers real files and subfolders the router does not list, both in its own folder and in subfolders its entries point into. If a picked folder has no router, Git GPS walks into it when it has a usable file directly inside and at least half its files are usable. Unlisted entries are marked as not described and judged by name only; more than 60 such entries at one folder means none are added.

```markdown
# Router

## Purpose
Core source code for the project.

## Directories
- src/repo_router/ — routing engine, CLI, Jev integration, and routing strategies

## Important Files
- README.md — project documentation
```

Git GPS uses these files hierarchically: a root router lists initial locations, and nested routers narrow the task to more specific paths. Paths are relative to the router that lists them.

When a folder has no `ROUTER.md`, Git GPS also reads its `AGENTS.md` if it is inside the repository and its Markdown tables yield at least one usable entry. Only each table's first column supplies paths (every backtick span, else the first link target or whole cell), existing paths inside the folder tree are kept, and the remaining columns form the description.

## Codex Hook

The repository includes a `UserPromptSubmit` hook in `.codex/hooks.json`. It receives the prompt, runs Git GPS, and injects relevant paths and search roots into Codex context.

Before launching Codex, ensure the OpenRouter key is available (see the setup above) and set:

```sh
export GIT_GPS_EXECUTABLE="$HOME/GitPositioningSystem/.venv/bin/git-gps"
```

Adjust the path to your checkout, and enable and trust the hook through Codex's `/hooks` menu. For another repository, copy `.codex/hooks.json` and `.codex/hooks/gitgps_route.py` into it. When routers are missing, the hook delegates their creation to the current Codex turn.

## Claude Code Hook

Claude Code uses the same script through `.claude/settings.json`, which registers it as a `UserPromptSubmit` hook. Claude Code sends the same `prompt` and `cwd` fields and adds the script's output to Claude's context, so routing and router bootstrap work as they do in Codex.

Make the OpenRouter key available (and optionally set `GIT_GPS_EXECUTABLE`) before launching Claude Code, then review the hook in Claude Code's `/hooks` menu. For another repository, copy `.claude/settings.json` and `.codex/hooks/gitgps_route.py` into it (the settings file points at the script's `.codex/hooks/` path).

## Machine-wide install (and wheelchair)

Install Git GPS from a long-lived checkout. `install-hooks` writes the absolute path of
the installed `git-gps` into each hook; it warns if that path is inside a `/worktrees/`
checkout, which may be deleted:

```sh
cd /path/to/your/long-lived/GitPositioningSystem
python -m pip install -e .
# Or install a regular package copy instead:
# python -m pip install .
git-gps install-hooks
```

`git-gps install-hooks` installs the machine-wide hook for Claude Code and Codex by
default. Use `--host claude`, `--host codex`, or `--host all` to choose hosts. The
repeatable `--claude-dir DIR` and `--codex-dir DIR` options replace the default target
for that host. If none is given, the command uses `$CLAUDE_CONFIG_DIR` or `$CODEX_HOME`
when set, else `~/.claude` or `~/.codex`. To cover the default account and another,
pass both directories. It prints one line per target and warns when
no OpenRouter key is found. Changed configuration files are backed up as
`<file>.bak`. Run `git-gps install-hooks --uninstall` to remove the Git GPS entries.

Wheelchair agents do not inherit `~/.bashrc`, so put the key in `~/.config/git-gps/openrouter-key` as described in the setup above. `install-hooks` never stores the key. After installing or changing a Codex hook, trust it in Codex's `/hooks` menu again.

The machine-wide hook serves ordinary Claude Code and Codex sessions as well as
wheelchair sessions. A repo-local invocation steps aside when that host has a
user-level Git GPS hook registration (`--scope user` in the user config). Outside
wheelchair, background router fixing runs only in repos that register their own hook
for that host.

Inside wheelchair, detected by a non-empty `WHEELCHAIR_SESSION_TOKEN`, the hook first
normalises the prompt:

- The `<pasted_content>` tags Claude Code puts around pasted messages are removed.
- A leading `[wc:role]` header through the first blank line is removed.
- A leading `[wc:assistant]` or `[wc:project-lead]` marker is removed.
- Everything from a line exactly `[wc:follow-through]` onward is dropped, and a final
  `[wc:style]` block is dropped.
- If nothing but whitespace remains, the hook does nothing. Otherwise, a prompt now
  starting with `[wc:` or `[card ` is skipped.

Inside wheelchair, for prompts that are not skipped, and apart from an explicit
[router request](#creating-or-updating-routers-on-request), a repo with neither a root
`ROUTER.md` nor a root `AGENTS.md` with path tables gets no bootstrap and no routing (at most a
one-line note on stderr). In repos with a router, it routes without stale checks or a background
fixer. Outside wheelchair, a repo whose root router is an `AGENTS.md` is routed and never
bootstrapped, and background refresh runs only when there is a regular root `ROUTER.md`. To
refresh routers by hand, run this from
a normal checkout and commit the resulting `ROUTER.md` changes:

```sh
git-gps refresh-routers <repo> --host claude
```

Per-repo copies of `gitgps_route.py` made before this change do not know the step-aside
or wheelchair rules. After installing a machine-wide hook, update those copies to the new
wrapper or remove them. The wrapper first imports the package, also trying the repo's
own `src`; if that fails, it runs `$GIT_GPS_EXECUTABLE` or `git-gps` on `PATH` as
`... hook <args>`. If neither is available, it prints one note and lets the prompt
through.

## Creating or updating routers on request

In any Git repository where the hook runs, send the request as its own sentence or line, alone or with other instructions:

```text
Fix the login bug. Then update the routers.
```

The hook then gives the agent full instructions to create or refresh the `ROUTER.md`
files and to add a rule to the contributing guide (`CONTRIBUTING.md`, created if there
is none) that later changes must keep them current. In a repository whose root router
is an `AGENTS.md`, the agent is instead asked to update the existing `AGENTS.md` tables
in their own format without creating `ROUTER.md` files or adding a contributing-guide
rule. In a wheelchair thread the result is that thread's normal pull request. No
OpenRouter key is needed.

Create, update, refresh, set up, make and add all work, with "router", "routers",
"ROUTER.md", "router files" or "Git GPS router". Negations, questions about routers and
requests joined to other work in one sentence ("fix login and update the routers") do
not trigger it. The agent is told to do the rest of your message too, and to ignore the
router instructions if you clearly meant a web or network router. The hook does not
suggest starting locations for a message that triggers them.

In wheelchair, only messages you send are searched this way. Agent briefs are recognized
by the missing `[wc:follow-through]` block, so a brief triggers it only when the request
is the whole brief.

## Router bootstrap by Codex

Git GPS does not use a general-purpose external LLM to generate `ROUTER.md` files.
OpenRouter is only required for Jev routing through the Decisions API;
the OpenRouter key is used exclusively by the Jev implementation.

With an existing root router:

```text
Codex prompt → Git GPS / Jev routing → routed context → Codex performs task
```

Without a root router:

```text
Codex prompt → hook asks current Codex turn to create routers
            → Codex reads repository files and writes ROUTER.md
            → Git GPS / Jev routes original task → Codex performs task
```

Codex uses its current model and repository tools to read actual source files and
write concise descriptions of their responsibilities. Nested routers are useful
for major branching directories, not every tiny directory. Bootstrap is preparation;
it runs in the same turn without launching a nested process and does not replace the
original coding task.

### Keeping routers up to date

In repos that carry their own hook registration, outside wheelchair, Git GPS locally
checks for missing router entries and new eligible paths at routed levels against a
saved snapshot. This check makes no model call and
fails open if it cannot run. When it finds stale paths, the hook starts
`git-gps refresh-routers` in the background with `GIT_GPS_FIXER=1`; the current
prompt uses the routers as they are, and a fix helps from a later prompt. Only one
fixer runs per repository at a time, and the same findings are not retried for an
hour.

State is kept outside repository history under `.git/gitgps/`: `snapshot.json`,
`last-run.json`, `fixer.lock` and `fixer.log`. The Claude Code and Codex hook configs
pass `--host claude` or `--host codex`; copying the hook to another repository needs
the matching `--host` argument. Claude Code uses `haiku`; Codex uses `gpt-6-luna`,
the smallest current model listed by codex-cli 0.169.1, confirmed from its model list
in `~/.codex/models_cache.json`. `GIT_GPS_FIXER_MODEL` overrides either default.
Claude's fixer is limited to ROUTER.md edits by tool permissions; Codex's fixer is
limited by its prompt. Router edits appear as uncommitted changes for you to review
and commit. An agent committing everything will include them; `git status` shows them.

After creating routers, Codex runs from the repository root:

```sh
"$GIT_GPS_EXECUTABLE" route . "<original task>" --multi --top-k 4 --threshold 0.5 --json
```

Use `git-gps` if no executable override is configured. Pass the original task
unchanged as one safely quoted argument. Inspect `relevant_paths` and
`search_roots` before broad search, then complete the original request.

Optional deterministic inspection works from a repository root or subdirectory:

```sh
git-gps init .         # report candidate paths; coding agent creates routers
git-gps init . --json  # machine-readable router_required / router_exists request
```

`init` never writes routers or calls a model/API and requires no API key.
`--dry-run` remains a compatibility alias for the same inspection behavior.
Inspection respects Git ignores (including ignored tracked files), excludes
obvious secret files, generated directories, symlinks, binaries, and recognizable
credentials, and examines bounded excerpts from at most 600 safe text files.
JSON returns candidate paths rather than source excerpts or generated descriptions;
large repositories may receive partial candidate coverage. Codex must still read
actual files and must not inspect or summarize `.env`, private keys, credentials,
API tokens, or other secrets, or put secrets into routers.

The missing-router hook only injects instructions; it makes no Jev call until
Codex creates routers and explicitly runs routing. It still injects instructions
when the Git GPS executable is unavailable, with a concise diagnostic. Existing
routers use the fast routing path with a 25-second timeout. Hook failures remain
fail-open, allowing Codex to continue the original task.

## Testing

```sh
source .venv/bin/activate
python -m pytest
```

## Benchmark

Run `git-gps bench <repository> <tasks.json> [--modes keyword,jev,jev-multi] [--repeat N] [--out results.json] [--compare earlier.json]` to measure routing against known tasks. Jev modes make paid calls and require an OpenRouter key.

- File-hit and area-hit are percentages of routes returning an expected file or a directory containing one.
- Precision is the expected-file share among returned multi-route files, shown as “N of M routes returned a file.”
- Median and slowest time measure route duration; strategy share is the median fraction spent deciding routes.
- `--repeat N` runs every task N times (default 1, minimum 1) and adds the median, fastest and slowest time per task. Percentages and totals then cover all runs, and Jev modes cost about N times as much.
- Retries count Jev calls tried a second time, after a one-second wait, because of a connection failure, a rate limit or a server error. The prompt hook does not retry. Times leave out the failed attempt and the wait, and hosted calls count the pair once.
- Hosted calls count Jev requests. Tokens are summed reported input and output tokens; “N of M routes reported” and “not reported” apply as they do for cost.
- Average and total cost use routes that reported cost, shown as N of M routes reported; otherwise they say “not reported.”
- Estimated hook timeouts count multi routes over 25 seconds; this estimate omits hook process startup.
- Errors count routes that raised, and those routes count as misses.
- `--compare` shows the change from an earlier results file and warns when the runs differ in repository, task file, routers, model or repeat count. Files saved before `--repeat` existed count as one run.

### Results

Measured on 2026-12-22 with `--modes keyword,jev,jev-multi --repeat 3`: 15 tasks, 3 runs each, before and after the unlisted-file fallback (PR #23). File-hit is the headline number; area-hit runs high because broad search roots count as a hit. All runs had 0 errors, 0 retries and 0 estimated hook timeouts.

Flask (`~/flask` at commit `d086db8`, `benchmarks/tasks/flask.json`):

- Jev file-hit 40.0% → 66.7%; median time 0.158s → 0.157s, slowest 0.215s → 0.306s; total cost $0.0022 → $0.0030.
- Jev-multi file-hit 37.8% → 53.3%; precision 21.5% → 28.3%.
- Keyword file-hit 26.7% → 20.0%.

This repository (`benchmarks/tasks/gitgps.json`):

- Jev file-hit 66.7% → 66.7%.
- Jev-multi file-hit 66.7% → 71.1%.
- Keyword file-hit 0%.

Fifteen tasks is a small sample, so treat differences of a task or two as noise. The Flask numbers depend on ROUTER.md files that exist only in a local Flask checkout, untracked in its git and not in this repository, so a rerun with other routers will give different results. To rerun:

```bash
git-gps bench ~/flask benchmarks/tasks/flask.json --modes keyword,jev,jev-multi --repeat 3
git-gps bench . benchmarks/tasks/gitgps.json --modes keyword,jev,jev-multi --repeat 3
```
