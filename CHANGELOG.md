# Changelog

All notable changes to the Struct plugin are documented in this file.

## [0.6.0] - Unreleased

First public release (`struct-v0.5.0` was never released; its unreleased changes are folded in below). Publication date will be set at release time.

### Added

- Split `struct-observability` into three task-specific skills with progressive `references/` files:
  - `struct-setup` — workspace and CLI/MCP setup (including `STRUCT_MODE`, `STRUCT_TOKEN_MODE`, and `STRUCT_TOKEN_ORIGIN` for custom and self-hosted endpoints, originally landed in #18), SDK installation, scrubbing, and delivery verification.
  - `struct-debug` — live issue and alert investigation, runtime Struct Observations (SIL authoring, draft/preview/publish/verify/teardown), and merged PR monitor coverage.
  - `struct-query` — read-only Struct QL queries over existing logs, traces, and metrics, record inspection, observability health reviews, and telemetry usage checks.
- Updated Node.js SDK guidance in `struct-setup` to recommend the single `@struct-ai/sdk/start` preload for plain unbundled Node apps, keeping the individual preloads for custom `struct.init()` options and separating Next.js from esbuild/Vite bundled servers.
- Added plugin distribution validation workflow, shared contract (`.github/distribution_contract.py`), and reproducible release archive builder (`.github/releases/build.py`) covering all packaged skills, YAML frontmatter, and progressive reference files (#15, #21).
- Standardized plugin display name to **Struct** across Claude Code, Codex, and Cursor (#6).

### Deprecated

- `struct-observability` is now a thin compatibility pointer routing to `struct-setup`, `struct-debug`, and `struct-query`. It stays through `0.6.x` with removal planned for `0.7.0`.
