# Remediation 1: benchmark

Verification attempt 1 checked `ff3e50f`. Verdict: FAIL.

## Gap list (verbatim)

GAP: Report (stdout) — `_print_report` crashes with `TypeError` when `mode == "jev-multi"` and no route returns a file (`s["average_precision"]` is `None`), aborting the report before errors, comparison, and `--out` are written — `src/repo_router/benchmark.py:194` (`f"{s['average_precision']:.1%}"`); reproduced against both a search-root-only `jev-multi` result (`paths=[]`, `search_roots=["."]`) and a raising `jev-multi` strategy (`RuntimeError("network down")`), both printing `jev-multi: 1 tasks; file-hit 0.0%; area-hit 0.0%;` and raising `TypeError: unsupported format string passed to NoneType.__format__`.

## Tasks

### R1: no crash when no jev-multi route returned a file
Ownership: `src/repo_router/benchmark.py`, `tests/test_benchmark.py`, `docs/plans/benchmark/reports/R1.md`.

Fix: in `_print_report`, format `average_precision` as "not reported" when it is None, the same way `average_cost` is. Keep the "(N of M routes returned a file)" note.

Test: add one test in `tests/test_benchmark.py`. Run `benchmark.main([... "--modes", "jev-multi", "--out", <tmp>])` with a fake `JevRoutingStrategy` whose `decide_many` raises `RuntimeError("network down")`, and patch `openrouter_api_key` to return a key. Assert exit 0, assert stdout contains `average precision not reported (0 of 1 routes returned a file)` and the error, and assert the `--out` file was written. Use the existing fake and tree helpers in the file.

Validation: `PYTHONPATH=src python3 -m pytest -q tests/test_benchmark.py` and `PYTHONPATH=src python3 -m pytest -q`.
