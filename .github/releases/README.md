# Reviewing release downloads

Client plugin marketplace installs from GitHub use the repository tree directly.
Each downloadable GitHub release attaches two separately packaged ZIP archives:

- **Single-plugin archive** (`struct-<version>.zip`, for example
  `struct-0.5.0.zip`): contains the `struct-observability` skill, the portable
  `mcp.json` connection configuration for the hosted Struct endpoint, icons and license.
- **Marketplace archive** (`struct-marketplace-<version>.zip`, for example
  `struct-marketplace-0.5.0.zip`): includes the client marketplace catalogs
  (`.agents/plugins/marketplace.json`, `.claude-plugin/marketplace.json` and
  `.cursor-plugin/marketplace.json`) alongside the plugin files and a README
  describing installation from an extracted directory.

## Second-maintainer checksum review

Before publishing a release, have a second maintainer review the versioned
checksum file in a pull request. That reviewer should independently inspect both
archives' contents, compare them to the proposed source revision, confirm all
MCP connection configurations point to the same hosted Struct endpoint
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

Local offline tests (`python3 -I .github/tests/distribution.py`,
`python3 -I .github/reviewer/mapper.py check --root .`,
`python3 -B -m unittest discover -s .github/reviewer`, and
`python3 -B .github/reviewer/test_trial.py`) verify the distribution checks,
workflow structure, authorization logic and review delivery policy, but they
cannot prove GitHub's runtime event filtering, live permission lookups or
end-to-end execution of the pinned Actions and review App tokens.

Before relying on review workflow changes in production and before publishing
the release, verify `.github/workflows/struct-review.yml` following the
[operator guide](../reviewer/README.md#verify-event-delivery):

1. Confirm `STRUCT_REVIEW_MODE` is configured as intended (`feedback` for
   rehearsal, `approve` for eligible approvals) and that the `struct-review`
   environment is restricted to `main`.
2. Verify `/review` and `/review <full-head-sha>` on a ready pull request:
   - Only a human user with current `maintain` or `admin` permission can start
     a review; `write`, `triage`, `read`, none and Bot accounts are ignored.
   - Opening a PR, marking it ready or pushing commits never starts a review.
   - External contributors, forks and PRs opened by any GitHub App receive
     comments only, never an automated approval.
   - Eligible same-repository PRs from contributors with current write,
     maintain or admin permission receive `APPROVE` + `ai-approved` only in
     `approve` mode when there are no warnings, errors, unconfirmed decisions
     or size/completeness holds.
3. Audit the `main` branch ruleset with
   `gh api repos/struct-dot-ai/agent-skills/rules/branches/main | python3 .github/reviewer/rollout.py`.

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
2. Check that a fork PR does not start plugin validation before review. In the
   standard workflow the PR job skips forks. Confirm a same-repository PR and
   each queued merge run **Plugin validation**. Try an invalid MCP endpoint in
   the rehearsal repository and verify the queue rejects the change. Require
   the check from GitHub Actions in the main ruleset after it has run. Keep the
   merge queue and require one independent human code-owner review, dismissal
   of stale approvals, resolved conversations, linear history and protection
   against force pushes and deletion. Review bypasses explicitly.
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
commit (tag `struct-v0.5.0` at `cae74e772ac31fec91b93788e3769407042b81ce`),
attach the verified files, check the draft, then publish with immutable releases
enabled. Download both public files and run the same `sha256sum --check` command
before linking them from documentation. Stop on a mismatch. Report concerns
privately using the [security policy](../../SECURITY.md). Use a new version for
changed assets.
