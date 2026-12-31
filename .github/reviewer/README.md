# Running Struct Review

The [workflow](../workflows/struct-review.yml) uses a read-only Codex Action with
the Azure OpenAI Responses API. The reviewer reads the three-dot diff and follows
source references directly in Git. A separate policy validates the output and
decides whether the GitHub App may approve. The reviewer cannot merge. Every path
in this repository is in [CODEOWNERS](../CODEOWNERS), so a human code owner must
still approve before merge. See the [review policy](../PR_REVIEW_POLICY.md).

The first and final jobs (`begin` and `finish`) use the workflow token with issue
and pull request write permissions for reactions, labels and status comments. The
check job (`progress`) uses `checks: write` and `contents: read`. The final job
can also close the check. All three run only trusted workflow code on separate
runners without environment credentials. The analysis job (`feedback`) retains
read-only workflow permissions. The first runner checks the requester, selects the
head and tries to add 👀 to the command. If GitHub denies the reaction, it tries
to post a short acknowledgment linking the run. GitHub can queue this first
runner. Once it finishes, the **PR Review** check and analysis can start in
parallel. Cleanup uses the selected head even if the check runner loses its
outputs after a push. An authorized stale request gets a short reason and a run
link. Cleanup also reports failure, cancellation or skipped delivery. Unrelated
comments and requests from unauthorized users stay silent.

If the progress reaction ID is lost, cleanup searches the triggering comment's
eyes reactions across pages and removes only the workflow bot's reaction. A thumbs
up records delivery, including feedback-only reviews. Only a verified approval
adds `ai-approved`. The label records history and can outlive an approval. Always
inspect the review receipt on the current commit.

## Rehearse without credentials

From the repository root run Python 3.11 or newer and Node.js 24 (or 20+):

```sh
python3 -B -m unittest discover -s .github/reviewer
python3 -B .github/reviewer/test_trial.py
node .github/tests/review.cjs
python3 -I .github/tests/distribution.py
```

`test_trial.py` prints two [example reviews](examples.md). It uses synthetic
GitHub records and model results. A maintainer answers the versioned question,
supplies the missing observation and requests another review. The second review
links to that reply and updates the matrix. Both reviews remain comments.

## Maintainer setup

1. On the organization installation page verify the **Struct Review** App can
   access only the intended repositories. Select `agent-skills` and verify
   `metadata: read` and `pull_requests: write`. The workflow requests a token for
   `agent-skills` only and only after analysis and validation. Delivery uses the
   REST reviews API. The App needs no `checks: write` (check runs are owned by
   `github.token` in the secret-free `progress` and `finish` jobs), webhook
   receiver, Actions write, `contents: write`, merge, administration, or
   organization access.
2. Create the `struct-review` environment restricted to the `main` branch. Set
   environment variables `STRUCT_REVIEW_CLIENT_ID`, `STRUCT_REVIEW_APP_SLUG`
   (without `[bot]`), and `STRUCT_REVIEW_AZURE_RESOURCE`. Store
   `STRUCT_REVIEW_PRIVATE_KEY` and `STRUCT_REVIEW_AZURE_KEY` as environment
   secrets in `struct-review`. Confirm the installation owner, identity and
   repository selection before testing.
3. Use an approved Azure OpenAI resource with a deployment named `gpt-6.1-sol`.
   Actions logs are public and can include Codex's commands, excerpts and final
   output. Use public repository evidence only. Keep private evidence and
   credentials out of prompts. The Action receives the model key only for the
   read-only review; the posting token is minted afterward.
4. Set the repository variable `STRUCT_REVIEW_MODE` to `approve` for eligible
   approvals, or `feedback` to suppress new approvals (while still superseding
   any prior approval by this App on the same commit if a later pass finds
   blockers). Unset it and cancel outstanding runs to stop the reviewer. Keep
   the approval controls on `main` in force.

## Verify event delivery

The workflow uses only new PR comments (`issue_comment: created`). Keep GitHub's
default restrictions on `pull_request_target`. Opening a PR, marking it ready and
pushing commits never request a review. Unrelated comments may appear as skipped
workflow runs. The collector checks the requester's current repository role before
analysis. A maintainer or admin (`maintain` or `admin`) with a GitHub User account
can request one pass with a new top-level `/review` comment. The initial
authorization job selects the current head. A push before analysis starts
invalidates a queued request. Each pass collects prior review receipts after the
preceding pass finishes. To target only a specific revision, use
`/review <full-head-sha>` with its 40 lowercase hex digits. Both forms bind the
review to the collected base and head. A push during analysis limits delivery to a
comment on the reviewed commit. Approving fork CI does not request a review.

| Case | Expected outcome |
| --- | --- |
| Open a ready PR to `main` or push another commit | No review requested |
| Maintainer or admin requests the current head directly or via an App acting as that user | One review for the base and head pair |
| Draft, bot requester, contributor without Maintain/Admin role, unrelated comment, stale event or replay | No paid review |
| External contributor, fork or PR opened by any GitHub App | Wait for a maintainer or admin to comment `/review`. Require human review |
| Abbreviated SHA or push before a pinned request starts | Skip before analysis |
| Edit a default, skill contract, or manifest behavior | Ask about each changed rule without maintainer confirmation. An otherwise eligible review can approve after confirmation, while CODEOWNERS still requires human approval before merge |
| Maintainer or admin, including the author, explicitly confirms and requests another review | Link only a matching reply. A changed decision needs a new confirmation |
| Missing runtime/manual verification | Request the exact scenario. Recheck the observation for this revision after a fresh request |
| Push during analysis | Post feedback on the reviewed commit with locations in the body. Request a new pass for approval |
| Provider outage, incomplete review or missing permissions | Human review required. Inspect the failed step, correct the problem, then request a fresh review |

The analysis runner pins `main` when it starts and checks workflow continuity
(`git merge-base --is-ancestor "$GITHUB_SHA" HEAD` and no diff in
`.github/workflows/struct-review.yml`). Once analysis starts, unrelated merges into
`main` leave the original comparison intact. A new PR head can only receive an
approval from a review of that head.

The runner reads the PR through GitHub APIs and inspects Git objects read-only.
Contributor code must never run in this job. The workflow checks out the trusted
base and fetches the proposed commit into `refs/remotes/pr/head` using the job's
read-only token scoped to that single `git fetch` command (`persist-credentials:
false`). Codex reads Git directly and uses separate files in `RUNNER_TEMP` for the
PR description, discussion, checks, previous decisions and documentation paths.

For the 1,000-line approval limit, count additions and deletions once per file.
Only verified prose under the top-level `docs/` directory (`.md`, `.mdx`, `.rst`,
`.txt`) without executable or active content can be excluded, and both sides of a
rename or copy must qualify. Findings and decision questions share a limit of 40
inline comments per review; overflow is preserved in the review body or the linked
Actions run summary.

## Approval safeguards

Keep independent review, code-owner review, conversation resolution, stale review
dismissal, **Plugin validation**, and **CI Status** enabled on `main`. Audit these
settings separately with an account that can read effective rules:

```sh
gh api repos/struct-dot-ai/agent-skills/rules/branches/main | python3 .github/reviewer/rollout.py
```

The audit is independent of review delivery. GitHub enforces the configured merge
rules. The reviewer comments on ineligible changes. If this App already approved
the same commit, a later adverse verdict requests changes (`CHANGES_REQUESTED`) so
the older approval cannot stand. A failed API request stops delivery. A green
workflow alone never counts as an approval. Confirm the App's `APPROVED` receipt
names the current head, and obtain required human code-owner approval.

To request a pass from a maintainer account, replace `10` with the PR number:

```sh
repo=struct-dot-ai/agent-skills
number=10
gh pr comment "$number" -R "$repo" --body "/review"
```
