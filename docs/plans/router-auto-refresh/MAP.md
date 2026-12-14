# Router auto-refresh map

Checked commit: `562f4a60b1b1048a9142f46e7349a4221c8a75de`

Each prompt runs the same `UserPromptSubmit` script for Codex and Claude. With a root router present, it invokes Jev immediately; it does not check freshness. With no root router, it prints instructions for the current coding turn to inspect and create routers, then route the original task. Hook failure is deliberately fail-open, with a 25-second routing timeout inside a 120-second wrapper (`docs/maps/prompt-hook.md`).

Router documents expose path entries in two sections. The engine resolves a path relative to the router that contains it. Missing listed files become `missing_target`, missing nested router files become `missing_router`, and newly added unlisted paths cannot affect routing until represented in a router (`docs/maps/router-format-resolution.md`). A staleness detector can therefore use the existing explicit missing-path conditions plus safe repository inventory to find unlisted structure.

`git-gps init` already provides bounded, local safe inspection: Git ignore-aware enumeration, secret and binary exclusions, symlink rejection, 1,800-byte excerpts, and a 600-file ceiling. It never generates routers itself or calls a model (`docs/maps/bootstrap-init.md`). Candidate output may be partial at that cap, so absence from its inventory is not authoritative for all large repositories.

Hook behavior is directly covered by `tests/test_codex_hook.py`; bootstrap safeguards by `tests/test_bootstrap.py`. Targeted commands and the broader test-file map are in `docs/maps/tests.md`. README hook/bootstrap claims and likely update points are recorded in `docs/maps/readme.md`, especially the current same-turn bootstrap and no-nested-process wording.

Not inspected: external Codex/Claude hook runtime guarantees or model pricing/routing options.
