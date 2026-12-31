# Reviewing release downloads

Client plugin marketplace installs from GitHub use the repository tree directly.
Each downloadable GitHub release attaches two separately packaged ZIP archives:

- **Single-plugin archive** (`struct-<version>.zip`, for example
  `struct-0.5.0.zip`): contains the packaged skills (`struct-setup`,
  `struct-debug`, `struct-query`, their `references/` files, and the deprecated
  `struct-observability` pointer in `0.6.0`; `struct-observability` only in
  `0.5.0`), the portable `plugin.json` and `mcp.json` connection configuration
  for the hosted Struct endpoint, icons and license.
- **Marketplace archive** (`struct-marketplace-<version>.zip`, for example
  `struct-marketplace-0.5.0.zip`): includes the client marketplace catalogs
  (`.agents/plugins/marketplace.json`, `.claude-plugin/marketplace.json` and
  `.cursor-plugin/marketplace.json`) alongside the plugin files and a README
  describing installation from an extracted directory.

## Building the release archives

Both archives are built deterministically from Git blobs using Python 3.10 or later
and its standard library only (sorted archive entries, fixed `1980-01-01 00:00:00`
timestamps, Unix mode `0644`, and `DEFLATE` level 6). The builder validates the selected
commit against the shared distribution contract (`.github/distribution_contract.py`)
before writing any archive, and rewrites omitted relative `README.md` links (such
as `python/v3/struct-python-check.py`) to the pinned source commit on GitHub so
extracted marketplace archives contain no broken relative links.

For Struct 0.5.0 the reviewed source tree is commit
`dbfa198b277def624f8e0589a87ec7cda83312bf` (which includes the `STRUCT_MODE` +
custom address skill update from PR #18 and the distribution validation/reviewer
hardening from PR #15). From a clean checkout of this repository, rebuild both
ZIPs and verify them against the approved checksum file:

```sh
python3 -I .github/releases/build.py \
  --ref dbfa198b277def624f8e0589a87ec7cda83312bf \
  --out ./dist \
  --check .github/releases/struct-v0.5.0.sha256
```

To run the release builder test suite locally (requires a reviewed checkout
whose Git history contains the pinned source commit
`dbfa198b277def624f8e0589a87ec7cda83312bf`, as `Plugin validation` does not run
this suite):

```sh
python3 -I .github/tests/releases.py -v
```

## Second-maintainer checksum review

Before publishing a release, have a second maintainer review the versioned
checksum file in a pull request. That reviewer should independently rebuild or
inspect both archives' contents, compare them to the proposed source revision,
confirm all MCP connection configurations point to the same hosted Struct
endpoint (`https://api.struct.ai/mcp`), and install both packages in clean
profiles. A filename or a matching version alone does not establish which bytes
were reviewed.

From a directory holding both ZIPs (such as `./dist`), verify the digests with
the checksum file from the approved default branch:

```sh
sha256sum --check /path/to/agent-skills/.github/releases/struct-v0.5.0.sha256
```

On macOS, use `shasum -a 256 --check` in place of `sha256sum --check`.

## Required pre-release workflow rehearsal

Local mocked tests (`python3 -B -m unittest discover -s .github/reviewer` and
`node .github/tests/review.cjs`) verify the workflow's static YAML invariants,
job boundaries, policy logic, and subprocess handoffs, but they cannot prove
GitHub's runtime event filtering, job-level `if` evaluation, `struct-review`
environment branch restrictions, live `GITHUB_TOKEN` collaborator permission and
GraphQL lookups, or end-to-end execution of the pinned Actions and review App
token.

Before relying on workflow changes in production and before publishing the
release, rehearse the head `.github/workflows/struct-review.yml` and
`.github/reviewer/` on the default branch of an isolated public repository with
equivalent job permissions, a `struct-review` environment restricted to `main`,
and a dedicated test GitHub App (keeping `begin`, `progress`, and `finish` free of
review secrets):

1. Open both a same-repository pull request and a fork pull request.
2. Submit `/review` and `/review <full-head-sha>` on the PR Conversation tab as a
   user with current `maintain` or `admin` access, and as a user with `write`,
   `read`, `triage`, or no repository access.
3. Exercise a bot `/review` on a same-repository PR and on a fork PR (both must be
   refused).
4. Exercise unsupported commands and surfaces: `/reviewer`, a non-leading
   `/review`, an abbreviated SHA, a non-PR issue comment, an inline review
   comment, and a review body.
5. Confirm and record sanitized outcomes (no tokens or secrets):
   - Only permitted Maintain/Admin user conversation requests reach `feedback`;
     rejected and unsupported requests never enter the `struct-review`
     environment or mint App tokens.
   - Live collaborator permission lookups and GraphQL thread reads succeed with
     `github.token`.
   - Accepted runs add 👀 via `begin`, open and complete the `PR Review` check on
     the reviewed head SHA via `progress`/`finish`, run Codex read-only without a
     GitHub token, mint a single `permission-pull-requests: write` App token only
     after `run.py validate`, and deliver the review as `STRUCT_REVIEW_APP_SLUG[bot]`.
   - Pushes before collection skip cleanly; pushes during analysis post
     feedback-only on the reviewed commit; cancelled/failed runs still close the
     check run and clear 👀; and malformed model output fails validation without
     posting raw transcripts.
   - With `STRUCT_REVIEW_MODE=approve`, zero-blocking-finding runs with all
     decisions confirmed post `APPROVE` only for same-repository PRs whose author
     has a GitHub User account with current `write`/`maintain`/`admin` access.
     Forks, bots, and authors without write access receive comments only.

## Repository controls and rehearsal

The workflow files and the repository settings work together. Record the date,
reviewer, tested revision and results privately. Keep tokens and customer data
out of evidence.

1. Before enabling PR workflows, require GitHub Actions approval for **all
   outside collaborators**, including returning contributors. Inspect the
   workflow diff and new commits before approval. A fork can change its copy
   of a workflow, so a job condition alone cannot enforce this policy.
   Use GitHub-hosted runners, read-only default tokens, no default PR approval,
   no secrets or write tokens for forks and full commit pins for allowed actions.
2. Check that a fork PR does not start plugin validation or CI before review. In
   both workflows the PR job skips forks. Confirm a same-repository PR and each
   queued merge run **Plugin validation** and **CI Status**. Try an invalid MCP
   endpoint in the rehearsal repository and verify the queue rejects the change.
   Require both checks from GitHub Actions in the main ruleset after they have
   run. Keep the merge queue and require one independent human code-owner review,
   dismissal of stale approvals, resolved conversations, linear history and
   protection against force pushes and deletion. Review bypasses explicitly.
3. Limit workflow edits, installed Apps, repository administration and release
   access to the people and systems that need them. Require strong two-factor
   authentication, prefer passkeys or security keys, and review recovery
   access and developer device security. Remove unused access and credentials.
4. Restrict release-tag creation to designated publishers. Protect existing
   release tags against updates and deletions in a separate rule with no
   bypass. Enable immutable releases before publication. Keep the independent
   checksum review even with these controls.
5. Enable Dependabot alerts, secret scanning, push protection and private
   vulnerability reporting. Assign owners to triage alerts and weekly
   dependency PRs. Review action changes and their pinned revisions before
   merging. Arrange an independent security review of the release source and
   packages. Resolve significant findings before publication.

## Publishing the release

An authorized publisher should create a draft release at the reviewed source
commit (tag `struct-v0.5.0` at `dbfa198b277def624f8e0589a87ec7cda83312bf`),
attach the verified files, check the draft, then publish with immutable releases
enabled. Download both public files and run the same `sha256sum --check` command
before linking them from documentation. Stop on a mismatch. Report concerns
privately using the [security policy](../../SECURITY.md). Use a new version for
changed assets.
