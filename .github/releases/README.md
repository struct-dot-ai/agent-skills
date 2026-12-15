# Reviewing release downloads

Client plugin marketplace installs from GitHub use the repository tree directly.
Each downloadable GitHub release attaches two separately packaged ZIP archives:

- **Single-plugin archive** (`struct-<version>.zip`, for example
  `struct-0.5.0.zip`): contains the `struct-observability` skill, the MCP
  connection configuration files (`plugins/struct/.mcp.json` and
  `plugins/struct/mcp.json`) for the hosted Struct endpoint, icons and license.
- **Marketplace archive** (`struct-marketplace-<version>.zip`, for example
  `struct-marketplace-0.5.0.zip`): includes the client marketplace catalogs
  (`.agents/plugins/marketplace.json`, `.claude-plugin/marketplace.json` and
  `.cursor-plugin/marketplace.json`) alongside the plugin files and a README
  describing installation from an extracted directory.

## Second-maintainer checksum review

Before publishing a release, have a second maintainer review the versioned
checksum file in a pull request. That reviewer should independently inspect both
archives' contents, compare them to the proposed source revision, confirm both
MCP connection configuration files point to the same hosted Struct endpoint
(`https://api.struct.ai/mcp`), and install both packages in clean profiles. A
filename or a matching version alone does not establish which bytes were
reviewed.

For Struct 0.5.0 the reviewed source is commit
`cae74e772ac31fec91b93788e3769407042b81ce`. From a directory holding both ZIPs,
run this command with the checksum file from the approved default branch:

```sh
sha256sum --check /path/to/agent-skills/.github/releases/struct-v0.5.0.sha256
```

## Required pre-release workflow rehearsal

Local mocked tests (`node .github/tests/review.cjs`) verify the workflow's
embedded JavaScript branches and static YAML invariants, but they cannot prove
GitHub's runtime event filtering, job-level `if` evaluation, live permission
lookups with the `authorize` job's `GITHUB_TOKEN` (`pull-requests: read`), or
end-to-end execution of the pinned Actions and review App tokens.

Before relying on workflow changes in production and before publishing the
release, rehearse the head `.github/workflows/pr-review.yml` on the default
branch of an isolated public repository with equivalent job permissions and a
dedicated test GitHub App (keeping `authorize` free of review secrets):

1. Open both a same-repository pull request and a fork pull request.
2. Submit `/review` and `/review <note>` on the PR Conversation tab as a user
   with current `write`, `maintain` or `admin` access, and as a user with
   `read`, `triage` or no repository access.
3. Exercise a bot `/review` on a same-repository PR (must be allowed), a bot
   `/review` on a fork PR (must be refused), and requests from excluded bots
   (`dependabot[bot]` and the configured `PR_REVIEW_BOT`).
4. Exercise unsupported commands and surfaces: `/reviewer`, a non-leading
   `/review`, a non-PR issue comment, an inline review comment, and a review
   body.
5. Confirm and record sanitized outcomes (no tokens or secrets):
   - Only permitted conversation requests reach `pr-review`; rejected and
     unsupported requests never mint App tokens.
   - Live `getCollaboratorPermissionLevel` calls succeed with both the
     `authorize` job token and the posting App token.
   - Accepted runs execute the pinned Actions, post feedback on the reviewed
     head SHA, and complete the `PR Review` check with `success`.
   - Zero-blocking-finding runs post `APPROVE` + `ai-approved` only for
     same-repository PRs whose author has current write/maintain/admin access
     (or is a same-repository bot), and post `COMMENT` only for fork PRs or
     authors without current write access.

## Repository admin settings check

Before tagging and publishing a release, a repository administrator should
verify:

- The `main` branch ruleset requires a code-owner review, dismisses stale
  approvals on push, requires review conversations to be resolved, and enforces
  linear history.
- Release tags (`struct-v*`) are protected and immutable releases are enabled.
- GitHub Actions repository/organization settings enforce least-privilege
  default `GITHUB_TOKEN` permissions and allow only the expected pinned
  Actions.

## Publishing the release

An authorized publisher should create a draft release at the reviewed source
commit (tag `struct-v0.5.0` at `cae74e772ac31fec91b93788e3769407042b81ce`),
attach the verified files, check the draft, then publish with immutable releases
enabled. Download both public files and run the same `sha256sum --check` command
before linking them from documentation. Stop on a mismatch. Report concerns
privately using the [security policy](../../SECURITY.md). Use a new version for
changed assets.
