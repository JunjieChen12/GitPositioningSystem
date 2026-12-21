# Routing and benchmark map

Checked commit: `daa63af3e6a89f9d7ef0eae84e058861a310eaa8`
Files: `src/repo_router/cli.py`, `src/repo_router/engine.py`, `src/repo_router/router.py`, `src/repo_router/parser.py`, `src/repo_router/decision.py`, `src/repo_router/jev.py`, `src/repo_router/laya.py`, `src/repo_router/hook.py`, `tests/conftest.py`, `tests/test_jev.py`, `tests/test_cli.py`, `tests/test_multi.py`, `pyproject.toml`

`git-gps route` defaults to keyword single-route selection, or Jev when `--multi` is supplied; multi mode requires Jev (`cli.py:63-78,80-86`). The engine reads the root ROUTER.md, parses listed directories/files, calls the strategy at each visited router and resolves selected entries under the repository (`engine.py:61-91,113-121`). Multi mode explores selected branches breadth-first, with per-router top-k/threshold and depth/node limits (`engine.py:141-181,189-232`).

```text
CLI route -> read/parse ROUTER.md -> strategy decision -> resolve selected entry
  single route -> nested router -> repeat -> found file or terminal status
  multi route -> selected branches -> breadth-first traversal -> files and fallback roots
```

Jev sends an OpenRouter Decisions POST to `https://openrouter.ai/api/alpha/decisions` using model `typesafe/jev-1.13` by default, configurable through `JEV_BASE_URL` and `JEV_MODEL`; its timeout defaults to 60 seconds (`jev.py:16-18,55-69,197-220`). Single mode sends one choice question per router level; multi mode batches independent relevance questions for that router into one request (`jev.py:143-173,71-103`). The response may include `model`, `usage`, confidence and probability fields; decision metadata preserves usage/model for the engine trace (`jev.py:126-134,179-189`). Laya is another single-choice HTTP strategy with a configurable local endpoint and 60 second timeout; its answer metadata has no usage field (`laya.py:14-16,34-49,67-100,120-130`). Keyword mode makes no HTTP request (`decision.py:58-71`).

CLI `--trace` prints each selected router path and, in multi mode, probability when available; JSON output suppresses trace and emits status, paths and search roots only (`cli.py:72-77,155-179`). The trace data can include strategy metadata, including Jev usage, but the CLI does not print it (`engine.py:75-83,181-205`). Thus existing trace output is not a latency or cost report. The prompt hook runs `git-gps route . <prompt> --strategy jev --multi --top-k 4 --threshold 0.5 --json` with a 25 second subprocess timeout and turns returned paths into prompt context (`hook.py:395-408`). In Wheelchair sessions it skips prompts without a root router and disables refresh (`hook.py:347-354,377-394`).

Tests block network by default and require explicit `urlopen` mocks for Jev/Laya (`tests/conftest.py:8-20`). Jev tests inspect request payload/model, environment overrides, errors and preservation of mock usage (`tests/test_jev.py:42-57,69-113,115-180,182-212`); multi-route fixtures supply mock model and usage, then exercise score ranking, trace and CLI behavior (`tests/test_multi.py:15-35,200-221,357-378`). CLI tests check traversal call counts and trace output (`tests/test_cli.py:122-139,180-204`). Parser/engine tests cover route outcomes and use temporary router trees (`tests/test_parser.py:14-70`, `tests/test_engine.py:17-77`). `pyproject.toml` declares Python 3.10+, setuptools and the `git-gps` entry point, with no runtime dependencies or pytest settings shown (`pyproject.toml:1-15`).

For accuracy benchmarking, the routing output is only paths and fallback directories; the engine has no ground-truth labels or evaluation mechanism (`cli.py:155-160`, `engine.py:32-43,125-138`). Existing fixtures provide controlled labels indirectly through expected paths and mocked score maps, but do not define a benchmark corpus (`tests/test_engine.py:60-77`, `tests/test_multi.py:30-45`). Cost could be measured from response `usage` where OpenRouter returns it, but this usage is optional and the current CLI drops it (`jev.py:126-134`, `cli.py:155-160`). End-to-end route timing is not recorded; the 25 second hook timeout caps its caller wait while direct Jev requests default to 60 seconds (`hook.py:395-408`, `jev.py:58-64`).

Not inspected: OpenRouter billing semantics, Jev service-side timing/token accounting, production ROUTER.md quality, or any external benchmark corpus.
