// Run with node .github/tests/review.cjs on a reviewed checkout only.
// Exercise the actual workflow scripts with fake API responses, without network calls.
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const workflow = fs.readFileSync(path.join(__dirname, '../workflows/pr-review.yml'), 'utf8');
const AsyncFunction = (async () => {}).constructor;
const scripts = new Map();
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
const sha = 'a'.repeat(40);
const user = { login: 'maintainer', type: 'User' };
const repo = { owner: 'company', repo: 'plugin' };
const reaction = { deleteForIssue: async () => {}, createForIssue: async () => ({ data: { id: 1 } }) };

async function request(
  { login = 'alex', type = 'User', body = '/review now', permission = 'write', pr = true, head = 2, status },
  expected,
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
  const core = { notice() {}, info() {}, setOutput: (k, v) => (out[k] = v) };
  const github = {
    rest: {
      pulls: { get: async () => ({ data: { head: { repo: head ? { id: head } : null } } }) },
      repos: {
        getCollaboratorPermissionLevel: async () => {
          if (status) throw { status };
          return { data: { permission } };
        },
      },
    },
  };
  await step('Authorize the /review request')(context, core, github, { env: { REVIEW_BOT: 'example[bot]' } });
  assert.equal(out.allowed, String(expected));
  assert.equal(out.pr_number, expected ? '3' : '');
}

async function post({ access, association = 'MEMBER', fork = false, bot = false }, expected) {
  const calls = [];
  const context = { repo, runId: 11 };
  const core = { info() {}, warning() {} };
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
        return JSON.stringify({ summary: 'Reviewed', findings: [] });
      },
    };
  };
  const github = {
    paginate: async () => [
      { filename: 'README.md', additions: 1, deletions: 0, patch: '@@ -1 +1,2 @@\n a\n+b' },
    ],
    rest: {
      reactions: reaction,
      repos: {
        getCollaboratorPermissionLevel: async ({ username }) => {
          assert.equal(username, user.login);
          calls.push('permission');
          if (typeof access === 'number') throw Object.assign(new Error('API'), { status: access });
          return { data: { permission: access } };
        },
      },
      pulls: {
        get: async () => ({
          data: {
            author_association: association,
            user: bot ? { type: 'Bot' } : user,
            head: { sha, repo: { full_name: fork ? 'other/plugin' : 'company/plugin' } },
          },
        }),
        createReview: async (r) => {
          assert.equal(r.commit_id, sha);
          calls.push(r.event);
        },
      },
      issues: {
        createComment: async (r) =>
          calls.push(r.body.includes('review failed') ? 'failure notice' : 'comment'),
        createLabel: async () => calls.push('label'),
        addLabels: async (r) => calls.push(...r.labels),
      },
      checks: {
        update: async (r) => {
          assert.equal(r.status, 'completed');
          calls.push(r.conclusion);
        },
      },
    },
  };
  const run = (name) => step(name)(context, core, github, proc, fixtureRequire);
  try {
    await run('Post Codex feedback');
  } catch (e) {
    assert.equal(e.status, 500);
    proc.env.JOB_STATUS = 'failure';
    await run('Handle failure');
  }
  await run('Finish check run');
  assert.deepEqual(calls, expected);
}

(async () => {
  assert.deepEqual(
    workflow.split('on:\n')[1].split('permissions:')[0].trim(),
    'issue_comment:\n    types: [created]',
  );
  assert.ok(workflow.includes("if: needs.authorize.outputs.allowed == 'true'"));
  for (const permission of ['write', 'maintain', 'admin']) await request({ permission }, true);
  for (const permission of ['read', 'none', 'triage']) await request({ permission }, false);
  for (const body of ['please /review', '/reviewer', '']) await request({ body }, false);
  await request({ pr: false }, false);
  await request({ body: '/review', head: 1 }, true);
  await request({ status: 404 }, false);
  await assert.rejects(request({ status: 500 }, false), (e) => e.status === 500);
  await request({ type: 'Bot' }, false);
  await request({ type: 'Bot', head: null }, false);
  await request({ type: 'Bot', head: 1 }, true);
  await request({ type: 'Bot', head: 1, login: 'dependabot[bot]' }, false);
  await request({ type: 'Bot', head: 1, login: 'example[bot]' }, false);
  console.log('18 request cases passed');
  for (const association of ['OWNER', 'MEMBER', 'COLLABORATOR'])
    for (const access of ['read', 'none', 404])
      await post({ access, association }, ['permission', 'comment', 'success']);
  const approval = ['APPROVE', 'label', 'ai-approved', 'success'];
  for (const access of ['write', 'maintain', 'admin']) await post({ access }, ['permission', ...approval]);
  await post({ fork: true }, ['comment', 'success']);
  await post({ fork: true, bot: true }, ['comment', 'success']);
  await post({ bot: true }, approval);
  await post({ access: 500 }, ['permission', 'failure notice', 'failure']);
  console.log('16 posting cases passed');
})();
