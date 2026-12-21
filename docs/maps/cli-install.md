# CLI and installation map

Checked commit: `daa63af3e6a89f9d7ef0eae84e058861a310eaa8`
Files: `pyproject.toml`, `src/repo_router/cli.py`, `README.md`

`pyproject.toml` exposes `git-gps` as `repo_router.cli:main` and discovers packages from `src` (`pyproject.toml:5-15`). The CLI registers `init`, `stale`, `refresh-routers`, `hook`, `install-hooks`, `inspect`, and `route` (`cli.py:42-78`). Route selects keyword, Laya or Jev; multi requires Jev and defaults to Jev when no strategy is supplied (`cli.py:80-86,137-153`). JSON reports status and paths/search roots; `--trace` prints decisions but JSON suppresses trace (`cli.py:155-179`).

```text
pip install project -> git-gps entry point -> parse command
  route -> choose strategy -> route or multi-route -> text/JSON output
  hook -> prompt event handler
  init / stale / refresh-routers / install-hooks / inspect -> command handler
```

README contains installation, hook setup, key configuration, bootstrap, refresh and test instructions (`README.md:76-92,94-179`). Package metadata declares Python 3.10+ and setuptools; no runtime dependencies or pytest configuration appear in `pyproject.toml:1-15`.

Not inspected: package publishing or installed wheel behavior.
