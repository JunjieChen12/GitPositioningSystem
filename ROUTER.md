# Router

## Purpose
Git Positioning System is a repo-routing tool for AI coding agents.

## Directories
- src/ — main application code
- tests/ — automated tests
- docs/ — feature maps and plan records
- benchmarks/ — task sets for `git-gps bench`
- benchmarks/ — benchmark task sets for `git-gps bench`
- .codex/ — Codex hook registration and the hook wrapper script used by both Codex and Claude Code

## Important Files
- README.md — explains the project and how to use it
- CONTRIBUTING.md — contribution rules, including keeping routers up to date
- pyproject.toml — Python project configuration and dependencies
- .claude/settings.json — registers the Git GPS prompt hook for Claude Code in this repository
- .gitignore — files git ignores, such as build output and generated package metadata
