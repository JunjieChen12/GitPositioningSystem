# Remediation 1 (verification attempt 1, verifier gemini-3.8-flash-high, commit 8a6761f)

## Gaps (verbatim)

GAP: S7 #4b — `test_unlisted_escape_path_adds_no_covered_folder` never checks that `../outside.py` added no covered folder or unlisted entries from outside the repository; it creates no sibling file outside `tmp_path` and uses `AllEntries()`, asserting only `RouterError("leaves repository")`, which passes regardless of whether `..` was scanned. (The production guard in `src/repo_router/engine.py:53` and `:61` does work.) — `tests/test_multi.py:271-275`

GAP: S7 #5 — `test_unlisted_eligibility_filters` omits two of the seven required filter cases: a symlink child and `__pycache__/`. (`test_symlinked_covered_folder_does_not_expose_outside_files` only checks a symlinked covered folder, and `test_safe_path_checks_repository_relative_child` only checks `build/`.) (The production filters in `src/repo_router/engine.py:30` and `:35` do work.) — `tests/test_engine.py:322-335`

Rare paths: none. Both are must-fix (S7 is the Spec's required test list).

## Task T3 (light) — complete the two tests

Plan slug: `unlisted-file-fallback`. Task id: `T3`. Lead session: `wc-c3d8e12b8f66-lead`.

Ownership boundary: `tests/test_engine.py`, `tests/test_multi.py`, and your report `docs/plans/unlisted-file-fallback/reports/T3.md`. Change no production code.

1. `tests/test_multi.py`, `test_unlisted_escape_path_adds_no_covered_folder` (~line 271): make the repository a subfolder, e.g. `repo = tmp_path / "repo"`, and create `tmp_path / "outside.py"` and `tmp_path / "other.py"` beside it. Use a recording strategy: a small class whose `decide_many` saves `[e.path for e in entries]` in `self.calls` and returns `list(entries)`. Keep the `pytest.raises(RouterError, match="leaves repository")` assertion, and afterwards assert `strategy.calls[0] == ["../outside.py"]`, so `other.py` and any `../` entry other than the listed one are not offered.
2. `tests/test_engine.py`, `test_unlisted_eligibility_filters` (~line 326): also create a `__pycache__` directory holding `x.py`, and a symlink child `link.py` pointing at `config.py` (`(self.root / "link.py").symlink_to(self.root / "config.py")`). The final assertion stays `["listed.py", "config.py"]`.

Validation (worktree root; paste the output in the report):
`PYTHONPATH=src /home/junjie/GitPositioningSystem/.venv/bin/python -m pytest -q`

Also prove the new assertions bite. Temporarily remove the `continue` on the symlink check in `engine.py`'s `_scan_folder` and run the engine test, which must fail. Then temporarily drop the `startswith("..")` check in `_unlisted_entries` and run the multi test, which must fail. Restore both, never commit them, and paste the failing lines in the report. If the same gate fails twice, stop and report rather than iterating. Commit with `wc.js git commit --paths <file>`, one file per call, and check `git status` afterwards.

List each decision you made that this brief did not settle, one line each, naming the file or piece of the design it affected. Write 'none' if there were none.
