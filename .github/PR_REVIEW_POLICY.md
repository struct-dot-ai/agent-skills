# AI pull request review

This repository has an AI reviewer, the **PR Review** workflow
([`workflows/pr-review.yml`](./workflows/pr-review.yml)). It reads a pull request, posts findings as review comments, and
approves when it finds nothing that blocks. **It never replaces a human:** every
path here is in [`CODEOWNERS`](./CODEOWNERS), so a listed maintainer must approve
every PR before it can merge.

## How to start a review

Start a comment on the PR's Conversation tab with `/review`. Add optional
instructions after the command. Opening a PR or pushing a new commit does not
start a review. Inline review comments and review bodies do not start one either.

A GitHub User account with write, maintain or admin permission can request a review.
This applies to both branches and forks. GitHub Bot accounts cannot start reviews.
Account type alone cannot distinguish manual activity from automation acting
through a user account.
The workflow checks current repository permissions even for organization members.

## What the reviewer does

1. The **authorize** job checks the rules above. It has no secrets.
2. The **pr-review** job saves PR metadata, comments, reviews, commits and
   checks to files, checks out the **base** commit, opens an `in_progress`
   `PR Review` check on the PR's head commit using a short-lived `checks: write`
   App token, and revokes both pre-review tokens. A failure to confirm
   revocation stops the review.
3. Codex (`gpt-6.1-sol` on Struct's Azure OpenAI) reviews the three-dot diff
   between the base and the PR. It runs read-only, with no network and no GitHub
   token.
4. After Codex exits, trusted steps mint short-lived App tokens to post the
   result as the review App (`struct-review[bot]`, `pull-requests: write`) and
   complete the `PR Review` check run (`checks: write`). Each finding starts
   with ℹ️ **INFO**, ⚠️ **WARNING** or ❌ **ERROR**.

## When the bot approves

The `PR Review` check on the PR's head commit (owned by `struct-review[bot]`)
tracks progress (`in_progress` to `success`, `failure`, or `cancelled`). The
reviewer posts its decision directly on the PR and attempts to add the existing
`ai-approved` label after approval. Only the review on the current revision is
authoritative.

The bot posts an **APPROVE** review when all these conditions hold.

- no finding is a WARNING or ERROR (INFO notes ride along on the approval);
- at most 1,000 lines changed (additions plus deletions; files inside any
  `docs/` folder do not count);
- the PR's latest commit is still the one it reviewed;
- the PR's branch is in this repository and its author has a GitHub User account with
  write, maintain or admin permission.

Otherwise it posts the same findings as a comment. A PR from a fork or from an
author without current write access therefore never gets a bot approval, because
its content could have been written to steer the reviewer.

**The bot's approval is never enough to merge.** The `main` ruleset requires a
code-owner review, `CODEOWNERS` assigns every path to human maintainers, and
GitHub never counts an App's approval as a code-owner review.
The ruleset also dismisses approvals when new commits are pushed, and
requires every review conversation to be resolved before merge, so resolve the
bot's INFO comments too.

## Live verification

A PR that changes behavior should show the change running for real, or in the
closest simulation possible, beyond unit tests and CI. Add a
`## Live verification` section to the PR description with the method,
environment, steps and results. The reviewer reports a WARNING when that is
missing or does not cover what the diff changed, and an ERROR when the evidence
shows credentials, tokens or real customer data. For changes to documentation,
tests, comments or formatting only, write
`Live verification: not needed — <reason>`.

For workflow and release-tooling changes, run
`python3 -I .github/tests/distribution.py`,
`python3 -I .github/tests/releases.py -v` (on a reviewed checkout containing the
pinned release source commit), and `node .github/tests/review.cjs` locally, and
rehearse live GitHub event, token and App-posting behavior in an isolated public
repository (see [`.github/releases/README.md`](./releases/README.md)). Live
verification for a skill change is installing the skill in a coding agent,
running the task it describes, and showing what the agent did.

## Plugin validation

[Plugin validation](./workflows/distribution.yml) checks the marketplace
catalogs, manifests, MCP settings, packaged files, skill header and license.
It runs on same-repository PRs, merge groups and pushes to main. Fork PRs
skip the PR job. The queued merge must pass validation. Before enabling
the workflow, follow the [repository controls](./releases/README.md#repository-controls-and-rehearsal).
A skipped PR job alone gives no evidence about package contents.

## Safety in a public repository

- **Maintainer review for forks.** A PR conversation comment runs the
  default-branch workflow. The authorization job has read-only access and no
  review credentials. The review job runs only after authorization.
- **Nothing from the PR is executed.** The job checks out the base branch, reads
  the PR as git objects, and installs or builds nothing. Codex loads its
  instruction files and config from the base branch, never from the PR.
- **Minimal tokens.** The workflow uses a read-only default token and scopes
  each App token to this repository. Write tokens are minted only outside
  inference and split by least privilege: `checks: write` only for the
  `PR Review` check run, and `pull-requests: write` only for posting feedback
  after the model exits. Pre-review tokens (including the start check token)
  are revoked with verified HTTP 204 responses before Codex starts. Invalid
  model output produces a failure notice without posting the raw response. The
  Azure OpenAI key stays in the Codex action's proxy.
- **Prompt injection is the remaining exposure.** The diff, description and
  comments are text the model reads, and anyone can write them. Crafted text
  could make the reviewer miss a problem, write a misleading summary, or post an
  odd comment as the bot. It cannot reach secrets, the network or the
  repository. The bot never approves a fork PR or a PR from an author without
  current write access, a human code owner must approve every PR, and approvals
  are dismissed on push.
  The reviewer is told to report instructions aimed at it as an ERROR.

## Setup and failures

Organization secrets, shared with this repository:
`PR_REVIEW_GH_APP_CLIENT_ID`, `PR_REVIEW_GH_APP_PRIVATE_KEY` (the review App)
and `AZURE_OPENAI_KEY`. The App needs Pull requests and Checks write access,
plus read access to Contents, Metadata and Issues. No App token needs Contents
or Issues write access. Keep the default Actions token read-only. Without the
organization variable `PR_REVIEW_BOT`, the workflow assumes the review App's
login is `struct-review[bot]`.

| Symptom | Cause | Fix |
|---|---|---|
| `/review` does nothing | Commenter not accepted, or the comment is not on a PR | Read the authorize job's notice |
| Setup stops before review | App permission, configuration or revocation failure | Inspect the failed Actions step and confirm the installation scope |
| "PR review failed" comment | Codex error, malformed output or posting failure | Read the run log, fix, comment `/review` |
| "The PR head moved" | A push landed while the review started | Comment `/review` again |
| "Not approving: reviewed … but HEAD is now …" | A push landed during the review | Comment `/review` again |
