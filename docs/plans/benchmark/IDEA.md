---
slug: benchmark
status: confirmed   # draft | confirmed
mode: two-part   # thorough | two-part | proof-of-concept
created: 2026-12-20
---

# Benchmark Git GPS performance

## What we're building

A benchmark you run with one command. It feeds Git GPS a set of sample coding tasks whose right answers (the folders and files that matter) are known, and reports three things: how often Git GPS pointed to the right places, how long each route took, and what the AI calls cost.

## Why — the problem

There is no way today to see how Git GPS performs. Without a number, you can't tell whether it helps, whether a change made it better or worse, or what it costs to run.

## What good looks like

- One command runs the whole benchmark and prints a short report.
- The report shows how often the suggested places contained the right files, the typical and slowest route times, and the total and per-route cost.
- Running it again later, after a change, gives numbers you can compare with the earlier run.
- Adding a new sample task means writing down the task and its right answer, nothing more.

## Not doing

- Comparing Git GPS against other tools, or against an agent with no routing.
- Running the benchmark automatically on every pull request.
- Making Git GPS itself faster or more accurate; this only measures it.

## Constraints

- Real routes call a paid AI service (OpenRouter), so each run costs money and needs the key.
