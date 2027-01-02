# Changelog

All notable changes to the Struct plugin are documented in this file.

## [0.6.0] - Unreleased

First public release (`struct-v0.5.0` was never released; its unreleased changes are folded in below). Publication date will be set at release time.

### Added

- Replaced `struct-observability` with two task-specific skills with progressive `references/` files:
  - `struct-setup` — workspace and CLI/MCP setup (including `STRUCT_MODE`, `STRUCT_TOKEN_MODE`, and `STRUCT_TOKEN_ORIGIN` for custom and self-hosted endpoints, originally landed in #18), SDK installation, scrubbing, and delivery verification.
  - `struct-debug` — read-only Struct QL queries over existing logs, traces, and metrics, record inspection, observability health reviews, telemetry usage and limits checks, live issue and alert investigation, runtime Struct Observations (SIL authoring, draft/preview/publish/verify/teardown), and merged PR monitor coverage (query workflows merged into `struct-debug` so agents route cleanly without splitting read-only and live-debug tasks).
- Updated Node.js SDK guidance in `struct-setup` to recommend the single `@struct-ai/sdk/start` preload for plain unbundled Node apps, keeping the individual preloads for custom `struct.init()` options and separating Next.js from esbuild/Vite bundled servers.
- Added plugin distribution validation workflow, shared contract (`.github/distribution_contract.py`), and reproducible release archive builder (`.github/releases/build.py`) covering all packaged skills, YAML frontmatter, and progressive reference files (#15, #21).
- Standardized plugin display name to **Struct** across Claude Code, Codex, and Cursor (#6).

### Removed

- Removed the `struct-observability` skill (replaced directly by `struct-setup` and `struct-debug` instead of keeping a deprecated pointer).
