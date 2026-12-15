# Test map

Checked commit: `afba5c06e1d779f5542462e95a96ae1a7af52192`
Files: `tests/`

`test_codex_hook.py` mocks subprocesses and covers event validation, root and executable resolution, route arguments/timeouts, missing-router bootstrap/no writes, fail-open and secret filtering, path validation, config host flags, marker behavior, stale check and detached fixer suppression (`tests/test_codex_hook.py:22-68,70-215,217-312,314-390`). It has no tests for wheelchair prefixes, token/tmux role discovery, machine-level config, or role-specific behavior.

`test_staleness.py` covers missing entries, new candidates only at reachable router levels, safe candidate filtering, first snapshot, CLI JSON, errors, and non-reading of candidate contents (`tests/test_staleness.py:33-134`). `test_refresh.py` covers exact Claude/Codex command and model defaults/override, environment and cwd, snapshot/last-run state, partial fixes, failure statuses, lock age/release, clean state, and prompt edit scope (`tests/test_refresh.py:30-149`). CLI command behavior also appears in `test_cli.py`; hook config references there do not verify a global install (`tests/test_cli.py:16-140`).

Other routing/parser tests are summarized in the prior map content; full suite command in README is `python -m pytest` (`README.md:173-179`). No tests were run during mapping.

Not inspected: test execution results.
