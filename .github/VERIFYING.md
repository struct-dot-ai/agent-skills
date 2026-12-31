# Showing that a change works

Use synthetic data and a local or disposable environment. You can contribute without a
hosted account. In the PR or a linked comment, explain how someone else can repeat the
check. Identify the commit or package digest, relevant environment, commands and inputs.
Compare the expected result with what you observed. Include a failure case or boundary
when relevant and say what remains unverified.

An existing CI run can supply this evidence. Link the exact step and point to the assertion
or output demonstrating the behavior. For a change to docs, tests, comments or formatting
alone, explain why runtime proof is unnecessary and say what you checked.

For the optional review trial, put the full commit SHA or successful Actions step
link and the observed result on one line, with the result last. Put earlier measurements
and planned checks on separate lines. A review submitted on that commit can supply
the revision through GitHub's review metadata.

## Pick the shortest useful example

| Change | What to show |
| --- | --- |
| Skill instructions (`plugins/struct/skills/`) | Install the updated skill in a coding agent, run the described task against synthetic or disposable workspace data, and show what the agent did (including read-only or failure-path behavior where relevant). |
| Plugin manifests or marketplace catalogs | Run `python3 -I .github/tests/distribution.py` and install the plugin from a local directory in the affected client(s). |
| Python environment checker (`python/v*/struct-python-check.py`) | Run the script with a target Python interpreter against both a healthy environment and a mismatched/failing environment. Show exit codes, redacted default output, and that the SHA-256 matches `README.md`. Never edit published `python/v1/`, `python/v2/`, or `python/v3/` files. |
| Release checksums (`.github/releases/`) | Verify both archives with `sha256sum --check` and inspect archive contents and MCP endpoints per [`.github/releases/README.md`](releases/README.md). |
| Review bot or CI workflow (`.github/workflows/`, `.github/reviewer/`, `.github/tests/`) | Run the offline suites and relevant CI checks. For hosted reviewer changes, also rehearse the candidate on a disposable default branch and record authorized and rejected requests, the reviewed SHA, App review receipts, and check/reaction cleanup per [the operator guide](reviewer/README.md#verify-event-delivery). |

## Local checks

From the repository root, run Python 3.11 or newer:

```sh
python3 -I .github/tests/distribution.py
python3 -I .github/reviewer/mapper.py check --root .
python3 -B -m unittest discover -s .github/reviewer
python3 -B .github/reviewer/test_trial.py
```

The first command runs the plugin distribution validator against positive and negative
fixtures. The remaining commands check the reviewer helper and policy test suite offline
with synthetic inputs and print two [example reviews](reviewer/examples.md).

## How CI runs

The [Plugin distribution workflow](workflows/distribution.yml) provides the required
**Plugin validation** check on `main`. It runs on same-repository pull requests,
`merge_group` entries, and pushes to `main`. Fork pull requests skip the PR-stage job
and are validated in the merge queue after human code-owner review.

Each run validates the marketplace catalogs, plugin manifests, MCP settings, packaged
file list, skill frontmatter and MIT license, then runs `.github/tests/distribution.py`,
`.github/reviewer/mapper.py check`, and the `.github/reviewer` unit test suite.

## Share safe evidence

Use invented values. Remove headers, credentials, tokens, real traces, account or tenant
identifiers, customer data and private links. Inspect logs and screenshots before posting.
Keep sensitive reports out of public threads.

If a dependency is unavailable, run the closest local simulation and say exactly what was
simulated. For Cloud-only compatibility, ask a maintainer to run a separate private check.
Share only a sanitized result tied to the commit or package digest.

If a reviewer identifies a gap, reply in the thread with the missing scenario, result and
revision. Explain which earlier evidence still applies. The [review guide](REVIEW.md)
describes how to request another pass and resolve disagreements.
