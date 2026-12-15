# CLI and installation map

Checked commit: `afba5c06e1d779f5542462e95a96ae1a7af52192`
Files: `pyproject.toml`, `src/repo_router/cli.py`, `README.md`

`pyproject.toml` exposes `git-gps` as `repo_router.cli:main` and installs packages from `src` (`pyproject.toml:5-15`). The CLI registers `init`, `stale`, `refresh-routers`, `inspect`, and `route`; refresh requires host `claude` or `codex`, and route selects keyword or Jev multi-routing (`src/repo_router/cli.py:32-63`). `stale` and refresh find repository root and return concise errors; route emits JSON with status, relevant paths and search roots (`:91-112,127-143`).

```text
pip install project -> git-gps entry point -> parse command
  init / stale / refresh-routers / inspect / route -> command handler
```

README installation instructions are in its initial installation section; hook setup is currently repo-local: copy `.codex/hooks.json` plus the script for Codex, or `.claude/settings.json` plus the script for Claude (`README.md:76-92`). The README also documents executable override, API key, bootstrap, refresh and tests (`:80-92,94-171`). No machine-wide hook installer is exposed by the CLI or documented; global Codex configuration is external to this repository.

Not inspected: package publishing or installed wheel behavior.
