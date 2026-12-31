# AI pull request review

This repository uses **Struct Review**
([`workflows/struct-review.yml`](./workflows/struct-review.yml) and
[`reviewer/`](./reviewer/README.md)), the same four-job PR reviewer used in
`struct-dot-ai/struct`, adapted for a public plugin, skills and diagnostic script
repository. It reads a pull request, posts structured findings and a verification
matrix as a GitHub review, and can approve eligible changes when
`STRUCT_REVIEW_MODE` is `approve`. **It never replaces a human:** every path
here is in [`CODEOWNERS`](./CODEOWNERS), so a listed human maintainer must approve
every PR before it can merge.

## How to start a review

Post a new top-level comment on the PR's Conversation tab containing `/review`, or
`/review <full-40-char-head-sha>` to pin a specific commit. Opening a PR, marking
it ready, or pushing a new commit does not start a review. Inline review comments
and review bodies do not start one either.

Only a GitHub **User** account with `OWNER`, `MEMBER`, or `COLLABORATOR`
association and current **Maintain** or **Admin** repository permission can
request a review or confirm a product/architecture decision. This applies to both
same-repository branches and forks. GitHub Bot accounts cannot start reviews or
confirm decisions. Account type alone cannot distinguish manual activity from
automation acting through a user account; the workflow verifies the authenticated
account ID and current repository role at both collection and delivery.

## What the reviewer does

1. **begin** (secret-free, `github.token` with `issues: write` and
   `pull-requests: write`): verifies the command, account type, and current
   Maintain/Admin role, selects the PR head commit, and adds an 👀 reaction on the
   triggering comment (or posts a status link if reactions are denied).
2. **progress** (secret-free, `github.token` with `checks: write`): opens an
   `in_progress` **PR Review** check run on the selected head commit.
3. **feedback** (read-only `github.token`, `environment: struct-review`, per-PR
   concurrency with `cancel-in-progress: false`):
   - Pins the current `main` SHA, checks out the pinned `main` commit
     (`persist-credentials: false`), and verifies workflow continuity (that
     `github.sha` is an ancestor of `main` and `.github/workflows/struct-review.yml`
     did not change).
   - Collects PR metadata, discussion, review threads, prior bot receipts, and
     check runs via `github.token`, then fetches the PR head into
     `refs/remotes/pr/head` with per-command read-only credentials.
   - Runs Codex (`gpt-6.1-sol` on Struct's Azure OpenAI via
     `openai/codex-action` v1.16 with `codex-version: 0.160.1`) read-only, with
     no network and no GitHub token.
   - Validates the structured JSON output against `.github/reviewer/schema.json`
     and binds it to the exact reviewed base/head SHAs and input fingerprint.
   - Only after validation succeeds, mints a single short-lived GitHub App token
     scoped strictly to `agent-skills` with `permission-pull-requests: write`,
     rechecks requester authority, PR state, and PR head, and delivers the review.
4. **finish** (secret-free, `github.token` with `issues: write`,
   `pull-requests: write`, `checks: write`): completes the **PR Review** check run
   (`success`, `failure`, or `cancelled`), clears the 👀 reaction, posts a
   sanitized skip or failure notice when no review was delivered, adds 👍 on
   delivery, and applies `ai-approved` only on a verified `APPROVED` receipt.

## When the bot approves

The **PR Review** check on the PR's head commit (owned by GitHub Actions) tracks
progress (`in_progress` to `success`, `failure`, or `cancelled`). Only the review
App's `APPROVED` receipt on the current head commit is authoritative; the
`ai-approved` label is a historical audit marker.

When `STRUCT_REVIEW_MODE` is `approve`, the bot posts an **APPROVE** review only
when all of these conditions hold:

- the review is complete and passes schema and fingerprint validation;
- no finding is a `WARNING` or `ERROR` (`INFO` notes ride along on the approval)
  and every changed product or architecture decision has explicit maintainer
  confirmation;
- at most 1,000 lines changed (additions plus deletions; only verified non-active
  prose files under the top-level `docs/` directory are excluded, and both sides
  of renames/copies must qualify);
- the PR snapshot and patches are complete and the PR's latest commit is still the
  one reviewed;
- the PR's branch is in `struct-dot-ai/agent-skills` (not a fork) and its author
  has a GitHub User account with current `write`, `maintain`, or `admin`
  permission. No GitHub App or Bot PR can earn automated approval in this
  repository.

Otherwise it posts the same findings as a `COMMENT` (or `REQUEST_CHANGES` if the
App previously approved the exact same commit and a new pass finds blockers,
including when `STRUCT_REVIEW_MODE` has since been switched to `feedback`). A PR
from a fork, a Bot/App, or an author without current write access therefore never
gets a bot approval, because its content could have been written to steer the
reviewer.

**The bot's approval is never enough to merge.** The `main` ruleset requires a
code-owner review, [`CODEOWNERS`](./CODEOWNERS) assigns every path to human
maintainers, and GitHub never counts an App's approval as a code-owner review.
Everything in this repository ships directly to customers, so every path stays
owned. The ruleset also dismisses stale approvals when new commits are pushed and
requires every review conversation to be resolved before merge, so resolve the
bot's `INFO` comments and inline decision threads too.

## Live verification

A PR that changes behavior should show the change running for real, or in the
closest simulation possible, beyond unit tests and CI. Add a
`## Live verification` section to the PR description with the method,
environment, steps and results. The reviewer reports a `WARNING` when that is
missing or does not cover what the diff changed, and an `ERROR` when the evidence
shows credentials, tokens or real customer data. For changes to documentation,
tests, comments or formatting only, write
`Live verification: not needed — <reason>`.

- **Skill or plugin changes**: install the plugin or skill cleanly in a supported
  coding agent (Claude Code, Codex, or Cursor), run the task it describes, and
  record the observed behavior.
- **Python checker changes**: run the script against real Python interpreters
  covering both healthy and mismatched environments, and verify checksums.
- **Workflow, reviewer, or release-tooling changes**: run `python3 -B -m unittest
  discover -s .github/reviewer`, `node .github/tests/review.cjs`, `python3 -I
  .github/tests/distribution.py`, `python3 -I .github/tests/releases.py -v` (on
  a reviewed checkout containing the pinned release source commit), and
  `actionlint` locally, and rehearse live GitHub event, environment, token, and
  App-posting behavior in an isolated public repository (see
  [`.github/releases/README.md`](./releases/README.md)).

## Automated CI and plugin validation

- **[Plugin validation](./workflows/distribution.yml)** checks the marketplace
  catalogs, manifests, MCP settings, packaged files, skill header and license.
- **[CI Status](./workflows/ci.yml)** runs `actionlint`, the Python and Node
  reviewer test suites, and the distribution workflow tests.

Both run on same-repository PRs, merge groups, and pushes to `main`. Fork PRs skip
the PR job and must pass validation in the merge queue after code-owner review.
Before enabling workflows, follow the
[repository controls](./releases/README.md#repository-controls-and-rehearsal). A
skipped PR job alone gives no evidence about package contents or workflow safety.

## Safety in a public repository

- **Maintainer-only review trigger.** A PR conversation comment runs the
  default-branch workflow. `begin`, `progress`, and `finish` hold no secrets and
  are outside the `struct-review` environment. Only `feedback` enters the
  `struct-review` environment, which must be restricted to `main`.
- **Nothing from the PR is executed.** The `feedback` job pins and checks out
  `main`, verifies workflow continuity, reads the PR head as Git objects, and
  installs or builds nothing. Codex loads its instruction files and config from
  the trusted `main` commit, never from the PR.
- **Minimal tokens and strict isolation.** The `feedback` job keeps read-only
  `github.token` permissions. Codex runs with no GitHub token, no network,
  `:read-only` permissions, and `drop-sudo`. The single GitHub App token is minted
  only after Codex exits and `run.py validate` succeeds, scoped solely to
  `agent-skills` with `permission-pull-requests: write`. Check runs, reactions,
  status comments, and labels are handled by `github.token` in separate
  secret-free jobs. Invalid model output fails validation without posting raw
  transcripts.
- **Prompt injection is the remaining exposure.** The diff, description and
  comments are untrusted text anyone can write. Crafted text could make the
  reviewer miss a problem or write a misleading summary, but it cannot reach
  secrets, the network, or write tokens. Model prose is escaped as plain text and
  external links are stripped. The bot never approves forks, bots, or authors
  without current write access, a human code owner must approve every PR, and
  approvals are dismissed on push. The reviewer is instructed to report prompt
  injection attempts as `ERROR`.

## Setup and failures

See [`.github/reviewer/README.md`](./reviewer/README.md#maintainer-setup) for full
environment, secret, variable, and GitHub App setup:

- Repository variable: `STRUCT_REVIEW_MODE` (`feedback` or `approve`).
- `struct-review` environment (deployment branch policy restricted to `main`):
  - Variables: `STRUCT_REVIEW_CLIENT_ID`, `STRUCT_REVIEW_APP_SLUG`,
    `STRUCT_REVIEW_AZURE_RESOURCE`
  - Secrets: `STRUCT_REVIEW_PRIVATE_KEY`, `STRUCT_REVIEW_AZURE_KEY`
- GitHub App permissions on `agent-skills`: `Metadata: Read-only` and
  `Pull requests: Read and write` (`Checks: Write` is no longer needed once older
  reviewer workflows are retired across repositories).

| Symptom | Cause | Fix |
|---|---|---|
| `/review` does nothing | `STRUCT_REVIEW_MODE` unset, commenter not a User with OWNER/MEMBER/COLLABORATOR association and Maintain/Admin role, or comment not on a PR | Check `STRUCT_REVIEW_MODE`, requester role, and exact `/review` command syntax |
| "Review skipped" comment | PR is draft/closed/not targeting `main`, workflow changed on `main`, head moved before collection, or inputs changed before delivery | Inspect the linked run, resolve the cause, and comment `/review` again |
| "PR review failed" comment | Missing secret/variable, Azure/Codex error, malformed structured output, or timeout (30 minutes) | Read the run log, fix, and comment `/review` |
| "Feedback on `<sha>` only. The PR head changed." | A push landed during analysis | Comment `/review` again on the new head commit |
