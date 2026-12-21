# Bootstrap and init map

Checked commit: `09238d0f63f374b13cb5a1a541a05acd7e08c9e4`
Files: `src/repo_router/bootstrap.py`, `src/repo_router/cli.py`

`git-gps init` delegates to `bootstrap_repository`; it reports either a usable root router or candidate directories/files and never writes routers or calls a model/API (`cli.py:44-47,99-116`, `bootstrap.py:102-127`). An existing unusable or symlink root router produces a sanitized repair-manually error (`bootstrap.py:108-120`). For a missing router, inspection starts from Git-visible cached and untracked/nonignored paths (`:53-60`), then explicitly checks ignore rules so even ignored tracked files are excluded (`:62-68`).

```text
init -> locate Git root -> root router usable? -> report exists
                         -> otherwise enumerate safe files -> candidate list
```

Inspection excludes generated directories (`SKIP_DIRS`), `.env` variants, secret-like names, private keys/certificates, unsafe path components (including `" — "` and `\`), symlinks, unsupported extensions (outside `TEXT_SUFFIXES` and `Dockerfile`/`Makefile`/`Procfile`), and binary/control-containing text (`bootstrap.py:11-24,40-50,74-95`). It reads at most 1,800 bytes per eligible file and includes at most 600 excerpts (`:23-24,82-97`). Secret-content patterns cause the entire candidate excerpt to be skipped (`:18-21,93-95`). JSON returns candidate paths/inspection keys, not source excerpts; actual file reading and writing remain the coding agent's responsibility (`:102-107,122-127`).

`staleness.py` already imports and reuses `bootstrap._safe_path` and `bootstrap.TEXT_SUFFIXES` (along with the same `Dockerfile`/`Makefile`/`Procfile` check and `ROUTER.md` exclusion) without reading file contents or applying the 600-file cap (`staleness.py:48-94`). Note `_safe_path` is a private helper by naming convention, and it excludes `" — "` because routers use it as the entry delimiter.

Not inspected: README presentation of init or `tests/test_bootstrap.py`.
