# README map

Checked commit: `562f4a60b1b1048a9142f46e7349a4221c8a75de`
Files: `README.md`

README describes router hierarchy and relative paths at lines 59-74, Codex hook setup and missing-router delegation at 76-86, and shared Claude hook setup at 88-92. Bootstrap-by-Codex behavior and the explicit no-nested-process/model-configuration rule are at 94-129. Safe init inspection exclusions and the 600-file bound are at 131-146; missing-hook behavior, 25-second routing timeout and fail-open semantics are at 148-152. The documented full test command is at 154-159.

For auto-refresh, these sections need to explain when staleness is detected, whether repair is handed to the main agent or a subagent, model/cost selection, timing/failure behavior, and any changed guarantee around nested processes. Current text states that existing root routers route immediately without regeneration and that no nested Codex process launches (`README.md:114-119`); the hook itself only bootstraps when root `ROUTER.md` is absent (`.codex/hooks/gitgps_route.py:148-153`).

Not inspected: external documentation or published README versions.
