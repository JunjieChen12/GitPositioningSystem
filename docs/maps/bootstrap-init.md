# Bootstrap and init map

Checked commit: `562f4a60b1b1048a9142f46e7349a4221c8a75de`
Files: `src/repo_router/bootstrap.py`, `src/repo_router/cli.py`

`git-gps init` delegates to `bootstrap_repository`; it reports either a usable root router or candidate directories/files and never writes routers or calls a model/API (`cli.py:63-81`, `bootstrap.py:102-127`). An existing unusable or symlink root router produces a sanitized repair-manually error (`bootstrap.py:108-120`). For a missing router, inspection starts from Git-visible cached and untracked/nonignored paths (`:53-60`), then explicitly checks ignore rules so even ignored tracked files are excluded (`:62-68`).

```text
init -> locate Git root -> root router usable? -> report exists
                         -> otherwise enumerate safe files -> candidate list
```

Inspection excludes generated directories, `.env` variants, secret-like names, private keys/certificates, unsafe path components, symlinks, unsupported extensions and binary/control-containing text (`bootstrap.py:11-24,40-50,74-95`). It reads at most 1,800 bytes per eligible file and includes at most 600 excerpts (`:23-24,82-97`). Secret-content patterns cause the entire candidate excerpt to be skipped (`:18-21,93-95`). JSON returns candidate paths/inspection keys, not source excerpts; actual file reading and writing remain the coding agent's responsibility (`:102-107,122-127`).

These safeguards offer a local basis for a staleness check, but `inspect_repository` excludes `ROUTER.md` and does not itself compare router entries to discovered candidates. A cheap check can reuse its safe candidate list, while separately comparing parsed listed paths for missing targets; it must account for the 600-file cap and partial coverage.

Not inspected: README presentation of init (mapped separately).
