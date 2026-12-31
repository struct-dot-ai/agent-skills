# Changelog

All notable changes to the Struct plugin are documented in this file.

## [0.6.0] - Unreleased

### Added

- Split `struct-observability` into three task-specific skills with progressive `references/` files:
  - `struct-setup` — workspace and CLI/MCP setup (including `STRUCT_MODE` for custom and self-hosted endpoints), SDK installation, scrubbing, and delivery verification.
  - `struct-debug` — live issue and alert investigation, runtime Struct Observations (SIL authoring, draft/preview/publish/verify/teardown), and merged PR monitor coverage.
  - `struct-query` — read-only Struct QL queries over existing logs, traces, and metrics, record inspection, observability health reviews, and telemetry usage checks.
- Updated Node.js SDK guidance in `struct-setup` to recommend the single `@struct-ai/sdk/start` preload for plain unbundled Node apps, keeping the individual preloads for custom `struct.init()` options.
- Expanded `Plugin validation` (`.github/workflows/distribution.yml` and `.github/tests/distribution.py`) to validate all packaged skills, their YAML frontmatter, and their progressive reference files.

### Deprecated

- `struct-observability` is now a thin compatibility pointer routing to `struct-setup`, `struct-debug`, and `struct-query`, and will be removed in a later release.

## [0.5.0]

- Added `STRUCT_MODE` / `STRUCT_TOKEN_MODE` / `STRUCT_TOKEN_ORIGIN` guidance for custom Struct endpoints (#18).
- Added plugin distribution validation workflow and tests (#15).
- Standardized plugin display name to **Struct** across Claude Code, Codex, and Cursor (#6).
