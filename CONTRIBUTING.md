# Contributing to Struct Agent Skills

Start with a small, reproducible example of the problem. Use synthetic data and a local
or disposable environment. You can contribute without a hosted account.

## Make a change

1. Read [README.md](README.md), the relevant plugin manifests or skill files under
   `plugins/struct/`, and the [distribution workflow](.github/workflows/distribution.yml).
   Compare the current behavior with what users and coding agents should be able to do.
   For a new default, removed behavior, or change to the plugin or marketplace layout,
   consider discussing the trade-off with a maintainer before building it.
2. Keep the change focused. Published Python environment checker versions
   (`python/v1/`, `python/v2/`, `python/v3/`) never change once published; add a new
   versioned directory when publishing a new checker revision so existing checksum
   commands stay valid. Update affected instructions, manifests, examples and tests in
   the same pull request. Keep current behavior in versioned Markdown and the discussion
   of alternatives in the PR.
3. Run the checks that exercise the change. From the repository root, run the plugin
   distribution tests:

```sh
python3 -I .github/tests/distribution.py
```

For skill changes, install the updated skill in a coding agent, run the described task
against synthetic data, and inspect what the agent did. For workflow changes, check the
guidance in the [PR review policy](.github/PR_REVIEW_POLICY.md) and
[release review notes](.github/releases/README.md).

## Before you push

Check that your commit email and co-author credits are suitable for publication.
You can use the noreply address in [GitHub email settings](https://github.com/settings/emails).
Keep private ticket references, secrets, internal hostnames, credentials and real
customer or tenant data out of branches, commits, PRs, screenshots and file metadata.
Link to the PR from your tracker.

For suspected security issues, follow [SECURITY.md](SECURITY.md) instead of opening a
public issue, discussion or pull request.

## Ask for review

Open a draft while work is in progress. When ready, mark the PR ready for review and
request a maintainer. Describe what changed, why, how to verify or reproduce it, what
you expected, what you saw and any limits. For behavior changes, add a `## Live verification`
section with the method, environment, steps and results beyond unit tests and CI, as
described in [the PR review policy](.github/PR_REVIEW_POLICY.md#live-verification)
(CI runs can remain supplemental evidence). For changes to documentation, tests,
comments or formatting only, write `Live verification: not needed — <reason>` and list
the checks you ran.

Reply in the relevant thread with the fix, evidence or reason you disagree. For a change
in product intent or significant architecture, a person with Maintain or Admin access
must explicitly confirm the specific choice, even on their own PR. They can authorize
an App to relay that decision as their GitHub user in the PR description or discussion.
Independent code review is still required. A fix that restores a documented guarantee
needs no new decision.

Every path in this repository is owned by human maintainers in
[`.github/CODEOWNERS`](.github/CODEOWNERS), and a human maintainer decides when to
merge. The [PR review policy](.github/PR_REVIEW_POLICY.md) explains how automated
reviews work, how to resolve findings, and how maintainers can request a review pass
with `/review`.
