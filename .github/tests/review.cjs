// Run with `node .github/tests/review.cjs` on a reviewed checkout only.
// Exercises the embedded workflow scripts and static YAML invariants with
// mocked GitHub API responses and no network calls.
//
// What this cannot prove (requires the hosted rehearsal in
// .github/releases/README.md): GitHub's runtime event filtering and job `if`
// evaluation, live `GITHUB_TOKEN` permission lookups with `pull-requests: read`,
// and end-to-end execution of the pinned Actions and review App tokens.
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');

const workflow = fs.readFileSync(path.join(__dirname, '../workflows/pr-review.yml'), 'utf8');
const AsyncFunction = (async () => {}).constructor;
const scripts = new Map();

function jobBlock(jobName) {
  const marker = `\n  ${jobName}:\n`;
  const idx = workflow.indexOf(marker);
  assert.ok(idx >= 0, `Missing job ${jobName}`);
  const rest = workflow.slice(idx + marker.length);
  const nextJob = rest.search(/\n  [a-z0-9_-]+:\n/);
  return nextJob >= 0 ? rest.slice(0, nextJob) : rest;
}

function step(name) {
  if (!scripts.has(name)) {
    const block = workflow.split('      - name: ' + name + '\n')[1]?.split('\n      - name: ')[0];
    const body = block?.split('          script: |\n')[1];
    assert.ok(body, 'Missing script for ' + name);
    const lines = body.split('\n');
    let end = lines.findIndex((line) => line.trim() && !line.startsWith('            '));
    if (end < 0) end = lines.length;
    const source = lines
      .slice(0, end)
      .map((line) => line.slice(12))
      .join('\n');
    scripts.set(name, new AsyncFunction('context', 'core', 'github', 'process', 'require', source));
  }
  return scripts.get(name);
}

// Local evaluator for the extracted `authorize.if` expression so tests fail if
// the YAML gate drifts. GitHub's own evaluator is still verified in rehearsal.
function evaluateAuthorizeGate(expr, { actor, reviewBotVar = '', isPr, body }) {
  const clauses = expr
    .split('&&')
    .map((c) => c.trim())
    .filter(Boolean);
  assert.equal(clauses.length, 4, `Unexpected authorize.if clauses: ${expr}`);
  for (const clause of clauses) {
    if (clause === "github.actor != (vars.PR_REVIEW_BOT || 'struct-review[bot]')") {
      if (!(actor !== (reviewBotVar || 'struct-review[bot]'))) return false;
    } else if (clause === "github.actor != 'dependabot[bot]'") {
      if (!(actor !== 'dependabot[bot]')) return false;
    } else if (clause === 'github.event.issue.pull_request') {
      if (!isPr) return false;
    } else if (clause === "startsWith(github.event.comment.body, '/review')") {
      if (!String(body || '').startsWith('/review')) return false;
    } else {
      assert.fail(`Unrecognized authorize.if clause: ${clause}`);
    }
  }
  return true;
}

const sha = 'a'.repeat(40);
const user = { login: 'maintainer', type: 'User' };
const repo = { owner: 'company', repo: 'plugin' };

function verifyWorkflowStructure() {
  let checks = 0;

  // 1. Trigger is strictly issue_comment: [created] and top-level permissions are empty.
  assert.deepEqual(
    workflow.split('on:\n')[1].split('permissions:')[0].trim(),
    'issue_comment:\n    types: [created]',
  );
  assert.match(workflow, /\npermissions: \{\}\n/);
  checks += 2;

  // 2. Authorize job has minimal read-only permissions and zero secret references.
  const authorizeJob = jobBlock('authorize');
  assert.match(authorizeJob, /\n    permissions:\n      pull-requests: read\n    outputs:\n/);
  assert.equal(authorizeJob.includes('secrets.'), false, 'authorize job must not reference secrets');
  assert.match(
    authorizeJob,
    /REVIEW_BOT: \$\{\{ vars\.PR_REVIEW_BOT \|\| 'struct-review\[bot\]' \}\}/,
  );
  checks += 3;

  // 3. Authorize job `if:` gate matches expected clauses and filters requests properly.
  const ifMatch = authorizeJob.match(/^    if: \|\n((?:      .*\n)+)/m);
  assert.ok(ifMatch, 'Missing authorize job if expression');
  const authorizeIf = ifMatch[1].replace(/^      /gm, '').trim();
  const gateCases = [
    [{ actor: 'alex', isPr: true, body: '/review' }, true],
    [{ actor: 'alex', isPr: true, body: '/review check retries' }, true],
    [{ actor: 'alex', isPr: true, body: '/reviewer' }, true], // rejected by Authorize step
    [{ actor: 'alex', isPr: true, body: 'please /review' }, false],
    [{ actor: 'alex', isPr: true, body: ' /review' }, false],
    [{ actor: 'alex', isPr: false, body: '/review' }, false],
    [{ actor: 'dependabot[bot]', isPr: true, body: '/review' }, false],
    [{ actor: 'struct-review[bot]', isPr: true, body: '/review' }, false],
    [{ actor: 'custom-review[bot]', reviewBotVar: 'custom-review[bot]', isPr: true, body: '/review' }, false],
    [{ actor: 'struct-review[bot]', reviewBotVar: 'custom-review[bot]', isPr: true, body: '/review' }, true],
  ];
  for (const [input, expected] of gateCases) {
    assert.equal(evaluateAuthorizeGate(authorizeIf, input), expected);
    checks += 1;
  }

  // 4. pr-review job depends on authorize, checks allowed == 'true', and keeps read-only GITHUB_TOKEN.
  const reviewJob = jobBlock('pr-review');
  assert.match(reviewJob, /^    needs: authorize\n    if: needs\.authorize\.outputs\.allowed == 'true'\n/m);
  assert.match(
    reviewJob,
    /^    permissions:\n      contents: read\n      pull-requests: read\n    env:\n/m,
  );
  checks += 2;

  // 5. Every Action `uses:` is pinned to a 40-hex commit SHA.
  const usesLines = [...workflow.matchAll(/^\s*uses:\s*(.+)$/gm)].map((m) => m[1].trim());
  assert.ok(usesLines.length >= 11, `Expected pinned Action uses, found ${usesLines.length}`);
  for (const ref of usesLines) {
    assert.match(
      ref,
      /^[A-Za-z0-9_.-]+\/[A-Za-z0-9_.-]+@[0-9a-f]{40}(\s+#.*)?$/,
      `Action is not pinned to a full commit SHA: ${ref}`,
    );
    checks += 1;
  }

  // 6. Token scoping and pre-inference revocation invariants:
  //    - Before Codex: only `checks: write` (for Start check run) is minted as a
  //      write token, and both pre-review tokens are strictly revoked (HTTP 204)
  //      before inference starts.
  //    - During Codex: no GitHub token is passed.
  //    - After Codex: `pull-requests: write` is isolated to posting/failure steps
  //      and `checks: write` is isolated to finishing the check run.
  const [beforeCodex, codexAndAfter] = reviewJob.split('      - name: Run Codex');
  assert.ok(codexAndAfter, 'Missing Run Codex step');
  const [codexBlock, afterCodex] = codexAndAfter.split('      - name: Mint write GitHub App token (posting)');
  assert.ok(afterCodex, 'Missing Mint write GitHub App token (posting) step');

  assert.deepEqual(beforeCodex.match(/permission-.*: write/g), ['permission-checks: write']);
  assert.match(
    beforeCodex,
    /id: review-gh-checks-start[\s\S]*?skip-token-revoke: true[\s\S]*?permission-checks: write[\s\S]*?- name: Start check run[\s\S]*?github-token: \$\{\{ steps\.review-gh-checks-start\.outputs\.token \}\}/,
  );
  assert.match(
    beforeCodex,
    /Revoke pre-review App tokens before inference[\s\S]*?steps\.review-gh-read\.outputs\.token \|\| steps\.review-gh-checks-start\.outputs\.token[\s\S]*?READ_TOKEN: \$\{\{ steps\.review-gh-read\.outputs\.token \}\}[\s\S]*?CHECKS_START_TOKEN: \$\{\{ steps\.review-gh-checks-start\.outputs\.token \}\}[\s\S]*?"\$status" != 204[\s\S]*?test "\$failed" = 0/,
  );
  assert.doesNotMatch(codexBlock, /permission-.*: write/);
  assert.match(codexBlock, /GH_TOKEN: ''\n\s+GITHUB_TOKEN: ''/);
  assert.match(codexBlock, /`struct-review\[bot\]`/);
  assert.match(codexBlock, /App-owned check named `PR Review`/);
  assert.doesNotMatch(workflow, /review-monkey\[bot\]/);
  assert.match(afterCodex, /steps\.run_codex\.outcome == 'success' \|\| steps\.run_codex\.outcome == 'failure'/);
  assert.deepEqual(
    afterCodex.match(/permission-.*: write/g),
    ['permission-pull-requests: write', 'permission-checks: write'],
  );
  assert.match(
    afterCodex,
    /id: review-gh-checks-finish\n\s+if: always\(\) && steps\.check\.outputs\.check_run_id[\s\S]*?permission-checks: write[\s\S]*?- name: Finish check run\n\s+if: always\(\) && steps\.check\.outputs\.check_run_id && steps\.review-gh-checks-finish\.outputs\.token[\s\S]*?github-token: \$\{\{ steps\.review-gh-checks-finish\.outputs\.token \}\}/,
  );
  assert.doesNotMatch(workflow, /permission-(?:contents|issues): write/);
  checks += 14;

  // 7. All embedded github-script steps parse cleanly.
  for (const name of [
    'Authorize the /review request',
    'Start check run',
    'Post Codex feedback',
    'Handle failure',
    'Finish check run',
  ]) {
    assert.equal(typeof step(name), 'function');
    checks += 1;
  }

  return checks;
}

async function request(
  {
    login = 'alex',
    type = 'User',
    body = '/review now',
    permission = 'write',
    pr = true,
    status,
  },
  expected,
  { expectPermissionLookup } = {},
) {
  const context = {
    repo,
    payload: {
      issue: { pull_request: pr, number: 3 },
      comment: { body, user: { login, type } },
      repository: { id: 1 },
    },
  };
  const out = {};
  const logs = { info: [], notice: [] };
  const apiCalls = { permission: 0 };
  const core = {
    notice: (m) => logs.notice.push(m),
    info: (m) => logs.info.push(m),
    setOutput: (k, v) => (out[k] = v),
  };
  const github = {
    rest: {
      pulls: {
        get: async () => { throw new Error('Authorization must not read the PR'); },
      },
      repos: {
        getCollaboratorPermissionLevel: async (args) => {
          apiCalls.permission += 1;
          assert.deepEqual(args, { ...repo, username: login });
          if (status) throw Object.assign(new Error('permission lookup failed'), { status });
          return { data: { permission } };
        },
      },
    },
  };
  await step('Authorize the /review request')(context, core, github, {
    env: { REVIEW_BOT: 'example[bot]' },
  });
  assert.equal(out.allowed, String(expected));
  assert.equal(out.pr_number, expected ? '3' : '');
  if (expected) {
    assert.equal(logs.info.length, 1);
    assert.equal(logs.notice.length, 0);
  } else {
    assert.equal(logs.notice.length, 1);
    assert.equal(logs.info.length, 0);
  }
  if (expectPermissionLookup !== undefined) {
    assert.equal(apiCalls.permission, expectPermissionLookup ? 1 : 0);
  }
}

async function testCheckRunSteps() {
  let count = 0;

  // Start check run — creates in_progress PR Review check on HEAD_SHA.
  {
    const out = {};
    let created;
    const core = { info() {}, setOutput: (k, v) => (out[k] = v) };
    const github = {
      rest: {
        checks: {
          create: async (r) => {
            created = r;
            return { data: { id: 99 } };
          },
        },
      },
    };
    await step('Start check run')({ repo, runId: 11 }, core, github, { env: { HEAD_SHA: sha } });
    assert.equal(out.check_run_id, 99);
    assert.deepEqual(created, {
      ...repo,
      name: 'PR Review',
      head_sha: sha,
      status: 'in_progress',
      details_url: 'https://github.com/company/plugin/actions/runs/11',
    });
    count += 1;
  }

  // Finish check run — maps success, failure, and cancelled job statuses.
  for (const [jobStatus, expectedConclusion, summaryPattern] of [
    ['success', 'success', /completed and feedback posted/],
    ['failure', 'failure', /failed/],
    ['cancelled', 'cancelled', /cancelled/],
  ]) {
    let updated;
    const core = { info() {} };
    const github = {
      rest: {
        checks: {
          update: async (r) => {
            updated = r;
          },
        },
      },
    };
    await step('Finish check run')({ repo, runId: 11 }, core, github, {
      env: { CHECK_RUN_ID: '99', JOB_STATUS: jobStatus },
    });
    assert.equal(updated.check_run_id, 99);
    assert.equal(updated.status, 'completed');
    assert.equal(updated.conclusion, expectedConclusion);
    assert.equal(updated.output.title, `PR review ${expectedConclusion}`);
    assert.match(updated.output.summary, summaryPattern);
    count += 1;
  }

  return count;
}

async function post(
  {
    access,
    association = 'MEMBER',
    fork = false,
    bot = false,
    pullUser,
    headSha = sha,
    files,
    output = { summary: 'Reviewed', findings: [] },
    rawOutput,
    labelStatus,
    approveError,
    expectFailureStatus,
    assertResult,
  },
  expected,
) {
  const calls = [];
  const recorded = { reviews: [], comments: [], checks: [] };
  const context = { repo, runId: 11 };
  const core = { info() {}, warning() {}, error() {} };
  const proc = {
    cwd: () => '/fixture',
    env: {
      PR_NUMBER: '3',
      HEAD_SHA: sha,
      MAX_AI_APPROVE_LINES: '1000',
      AI_APPROVED_LABEL: 'ai-approved',
      CHECK_RUN_ID: '4',
      JOB_STATUS: 'success',
    },
  };
  const fixtureRequire = (name) => {
    if (name === 'path') return path;
    assert.equal(name, 'fs');
    return {
      readFileSync: (file) => {
        assert.equal(file, '/fixture/codex-output.json');
        if (rawOutput instanceof Error) throw rawOutput;
        if (typeof rawOutput === 'string') return rawOutput;
        return JSON.stringify(output);
      },
    };
  };
  const prFiles = files || [
    { filename: 'README.md', additions: 1, deletions: 0, patch: '@@ -1 +1,2 @@\n a\n+b' },
  ];
  const prAuthor = pullUser !== undefined ? pullUser : bot ? { login: 'ci[bot]', type: 'Bot' } : user;
  const github = {
    paginate: async () => prFiles,
    rest: {
      repos: {
        getCollaboratorPermissionLevel: async ({ username }) => {
          assert.equal(username, prAuthor.login);
          calls.push('permission');
          if (typeof access === 'number') throw Object.assign(new Error('API'), { status: access });
          return { data: { permission: access } };
        },
      },
      pulls: {
        get: async () => ({
          data: {
            author_association: association,
            user: prAuthor,
            head: { sha: headSha, repo: { full_name: fork ? 'other/plugin' : 'company/plugin' } },
          },
        }),
        createReview: async (r) => {
          assert.equal(r.commit_id, sha);
          if (r.event === 'APPROVE' && approveError) {
            throw Object.assign(new Error(approveError.message), { status: approveError.status });
          }
          recorded.reviews.push(r);
          calls.push(r.event);
        },
      },
      issues: {
        createComment: async (r) => {
          recorded.comments.push(r);
          calls.push(r.body.includes('review failed') ? 'failure notice' : 'comment');
        },
        addLabels: async (r) => {
          if (labelStatus) throw Object.assign(new Error('label error'), { status: labelStatus });
          calls.push(...r.labels);
        },
      },
      checks: {
        update: async (r) => {
          assert.equal(r.check_run_id, 4);
          assert.equal(r.status, 'completed');
          recorded.checks.push(r);
          calls.push(r.conclusion);
        },
      },
    },
  };
  const run = (name) => step(name)(context, core, github, proc, fixtureRequire);
  try {
    await run('Post Codex feedback');
    assert.equal(expectFailureStatus, undefined, 'Expected Post Codex feedback to fail');
  } catch (e) {
    if (rawOutput !== undefined) assert.match(e.message, /No structured review/);
    else {
      assert.notEqual(expectFailureStatus, undefined);
      assert.equal(e.status, expectFailureStatus);
    }
    proc.env.JOB_STATUS = 'failure';
    await run('Handle failure');
  }
  await run('Finish check run');
  assert.deepEqual(calls, expected);
  if (assertResult) assertResult(recorded);
}

(async () => {
  const structureChecks = verifyWorkflowStructure();
  console.log(`${structureChecks} workflow structure checks passed`);

  // Authorization cases
  let requestCount = 0;
  const runRequest = async (opts, expected, expectations) => {
    await request(opts, expected, expectations);
    requestCount += 1;
  };
  for (const permission of ['write', 'maintain', 'admin']) {
    await runRequest({ permission }, true, { expectPermissionLookup: true });
  }
  for (const permission of ['read', 'none', 'triage']) {
    await runRequest({ permission }, false, { expectPermissionLookup: true });
  }
  for (const body of ['/review', '/review now', '/review\ncheck this', '/review\tcheck']) {
    await runRequest({ body }, true, { expectPermissionLookup: true });
  }
  for (const body of ['please /review', ' /review', '/reviewer', '']) {
    await runRequest({ body }, false, { expectPermissionLookup: false });
  }
  await runRequest({ pr: false }, false, { expectPermissionLookup: false });
  await runRequest({ type: 'Organization' }, false, { expectPermissionLookup: false });
  await runRequest({ status: 404 }, false, { expectPermissionLookup: true });
  for (const status of [403, 500]) {
    await assert.rejects(request({ status }, false), (e) => e.status === status);
    requestCount += 1;
  }
  await runRequest({ type: 'Bot' }, false, { expectPermissionLookup: false });
  await runRequest({ type: 'Bot', login: 'dependabot[bot]' }, false, {
    expectPermissionLookup: false,
  });
  await runRequest({ type: 'Bot', login: 'example[bot]' }, false, {
    expectPermissionLookup: false,
  });
  console.log(`${requestCount} request cases passed`);

  // Check-run lifecycle steps
  const checkRunCount = await testCheckRunSteps();
  console.log(`${checkRunCount} check-run cases passed`);

  let postCount = 0;
  const runPost = async (opts, expected) => {
    await post(opts, expected);
    postCount += 1;
  };
  const approval = ['APPROVE', 'ai-approved', 'success'];

  // Formerly trusted associations without current write permission never approve.
  for (const association of ['OWNER', 'MEMBER', 'COLLABORATOR']) {
    for (const access of ['read', 'none', 404]) {
      await runPost(
        {
          access,
          association,
          assertResult: ({ comments }) => {
            assert.equal(comments.length, 1);
            assert.match(comments[0].body, /GitHub User account and current write access/i);
          },
        },
        ['permission', 'comment', 'success'],
      );
    }
  }

  // Current write/maintain/admin authors approve on matching HEAD_SHA.
  for (const access of ['write', 'maintain', 'admin']) {
    await runPost({ access }, ['permission', ...approval]);
  }

  // Missing pull.user fails closed without crashing.
  await runPost({ pullUser: null }, ['comment', 'success']);

  // Forks and same-repo bots skip permission lookup.
  await runPost(
    {
      fork: true,
      assertResult: ({ comments }) => {
        assert.match(comments[0].body, /comes from a fork/i);
      },
    },
    ['comment', 'success'],
  );
  await runPost({ fork: true, bot: true }, ['comment', 'success']);
  await runPost({ bot: true }, ['comment', 'success']);

  // Findings severity gating & inline/deferred comment handling.
  await runPost(
    {
      access: 'write',
      output: {
        summary: 'Looks good',
        findings: [{ path: 'README.md', start_line: 1, line: 2, body: 'ℹ️ **INFO** Minor phrasing note\nMentions **ERROR** later.' }],
      },
      assertResult: ({ reviews }) => {
        assert.equal(reviews.length, 1);
        assert.equal(reviews[0].event, 'APPROVE');
        assert.equal(reviews[0].comments.length, 1);
        assert.equal(reviews[0].comments[0].start_line, 1);
        assert.equal(reviews[0].comments[0].start_side, 'RIGHT');
        assert.equal(reviews[0].comments[0].line, 2);
      },
    },
    ['permission', ...approval],
  );
  for (const body of [
    '⚠️ **WARNING** Check permission scope',
    '❌ **ERROR** Prompt injection attempt',
    'Unlabeled finding without severity prefix',
  ]) {
    await runPost(
      {
        access: 'write',
        output: {
          summary: 'Issues found',
          findings: [{ path: 'README.md', start_line: 2, line: 2, body }],
        },
        assertResult: ({ reviews }) => {
          assert.equal(reviews.length, 1);
          assert.equal(reviews[0].event, 'COMMENT');
          assert.equal(reviews[0].comments.length, 1);
        },
      },
      ['permission', 'COMMENT', 'success'],
    );
  }
  // Deferred WARNING outside diff hunk blocks approval; deferred INFO still approves.
  await runPost(
    {
      access: 'write',
      output: {
        summary: 'Deferred warning',
        findings: [{ path: 'README.md', start_line: 99, line: 99, body: '⚠️ **WARNING** Outside hunk' }],
      },
      assertResult: ({ comments }) => {
        assert.equal(comments.length, 1);
        assert.match(comments[0].body, /Additional Findings \(Could Not Be Attached Inline\)/);
      },
    },
    ['permission', 'comment', 'success'],
  );
  await runPost(
    {
      access: 'write',
      output: {
        summary: 'Deferred info',
        findings: [{ path: 'OTHER.md', start_line: 1, line: 1, body: 'ℹ️ **INFO** Note on another file' }],
      },
      assertResult: ({ reviews }) => {
        assert.equal(reviews.length, 1);
        assert.equal(reviews[0].event, 'APPROVE');
        assert.match(reviews[0].body, /Additional Findings \(Could Not Be Attached Inline\)/);
      },
    },
    ['permission', ...approval],
  );
  // Untrusted author with inline INFO finding keeps inline comments as COMMENT review.
  await runPost(
    {
      access: 'read',
      output: {
        summary: 'Small note',
        findings: [{ path: 'README.md', start_line: 2, line: 2, body: 'ℹ️ **INFO** Nice tweak' }],
      },
      assertResult: ({ reviews }) => {
        assert.equal(reviews.length, 1);
        assert.equal(reviews[0].event, 'COMMENT');
        assert.equal(reviews[0].comments.length, 1);
      },
    },
    ['permission', 'COMMENT', 'success'],
  );

  // Diff size limits (1000 allowed, 1001 blocked, docs/ excluded).
  await runPost(
    {
      access: 'write',
      files: [{ filename: 'src/app.js', additions: 600, deletions: 400, patch: '@@ -1 +1 @@\n-a\n+b' }],
    },
    ['permission', ...approval],
  );
  await runPost(
    {
      access: 'write',
      files: [{ filename: 'src/app.js', additions: 601, deletions: 400, patch: '@@ -1 +1 @@\n-a\n+b' }],
      assertResult: ({ comments }) => {
        assert.match(comments[0].body, /above the 1000-line limit/);
      },
    },
    ['permission', 'comment', 'success'],
  );
  await runPost(
    {
      access: 'write',
      files: [
        { filename: 'docs/guide.md', additions: 2000, deletions: 0, patch: '@@ -1 +1 @@\n+a' },
        { filename: 'README.md', additions: 10, deletions: 0, patch: '@@ -1 +1 @@\n+b' },
      ],
    },
    ['permission', ...approval],
  );

  // Stale HEAD_SHA skips approval and posts explanation.
  await runPost(
    {
      access: 'write',
      headSha: 'b'.repeat(40),
      assertResult: ({ comments }) => {
        assert.match(comments[0].body, /Not approving: reviewed/);
      },
    },
    ['permission', 'comment', 'success'],
  );

  // A label failure must not duplicate or retract a submitted review.
  for (const labelStatus of [403, 422, 500]) {
    await runPost({ access: 'write', labelStatus }, ['permission', 'APPROVE', 'success']);
  }

  // Approval policy errors (422 self-approval, 403 Actions not permitted) fall back to comment.
  await runPost(
    {
      access: 'write',
      approveError: { status: 422, message: 'Can not approve your own pull request' },
    },
    ['permission', 'comment', 'success'],
  );
  await runPost(
    {
      access: 'write',
      approveError: { status: 403, message: 'GitHub Actions is not permitted to create or approve pull requests' },
    },
    ['permission', 'comment', 'success'],
  );

  // Missing or invalid output never posts a model transcript.
  const malformed = [null, {}, { path: 'README.md', body: '  ' }, { body: 'warning' }];
  for (const rawOutput of [
    new Error('ENOENT'), 'unstructured response', '{"summary":"Missing findings"}',
    ...malformed.map(item => JSON.stringify({ summary: 'Review', findings: [item] })),
  ]) {
    await runPost({
      rawOutput,
      assertResult: ({ comments }) => {
        assert.match(comments[0].body, /review failed/);
        assert.doesNotMatch(comments[0].body, /unstructured response/);
      },
    }, ['failure notice', 'failure']);
  }

  for (const status of [403, 500]) {
    await runPost(
      {
        access: status,
        expectFailureStatus: status,
        assertResult: ({ comments }) => {
          assert.match(comments[0].body, /actions\/runs\/11/);
        },
      },
      ['permission', 'failure notice', 'failure'],
    );
  }

  console.log(`${postCount} posting cases passed`);
})();
