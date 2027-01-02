// Run with `node .github/tests/review.cjs` on a reviewed checkout only.
// Verifies the static YAML invariants, job boundaries, authorization gate,
// secret/token isolation, SHA pinning across all workflows, and repo-specific
// reviewer configuration with no network calls.
//
// Companion Python unit and Git-object rehearsal tests live in `.github/reviewer/`
// (`python3 -B -m unittest discover -s .github/reviewer`).
//
// What local tests cannot prove (requires the hosted rehearsal in
// .github/releases/README.md): GitHub's runtime event filtering and job `if`
// evaluation, `struct-review` environment branch restriction enforcement, live
// `GITHUB_TOKEN` collaborator permission and GraphQL lookups, and end-to-end
// execution of the pinned Actions and review App token.
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');

const ROOT = path.resolve(__dirname, '../..');
const WORKFLOWS_DIR = path.join(ROOT, '.github/workflows');
const REVIEWER_DIR = path.join(ROOT, '.github/reviewer');

const workflowPath = path.join(WORKFLOWS_DIR, 'struct-review.yml');
const legacyWorkflowPath = path.join(WORKFLOWS_DIR, 'pr-review.yml');
const ciWorkflowPath = path.join(WORKFLOWS_DIR, 'ci.yml');

assert.equal(fs.existsSync(legacyWorkflowPath), false, 'Legacy .github/workflows/pr-review.yml must be removed');
assert.equal(fs.existsSync(workflowPath), true, 'Missing .github/workflows/struct-review.yml');
assert.equal(fs.existsSync(ciWorkflowPath), true, 'Missing .github/workflows/ci.yml');

const workflow = fs.readFileSync(workflowPath, 'utf8');
const ciWorkflow = fs.readFileSync(ciWorkflowPath, 'utf8');

function jobBlock(text, jobName) {
  const marker = `\n  ${jobName}:\n`;
  const idx = text.indexOf(marker);
  assert.ok(idx >= 0, `Missing job ${jobName}`);
  const rest = text.slice(idx + marker.length);
  const nextJob = rest.search(/\n  [a-z0-9_-]+:\n/);
  return nextJob >= 0 ? rest.slice(0, nextJob) : rest;
}

// Local evaluator for the extracted `begin.if` expression so tests fail if the
// YAML gate drifts from the expected policy clauses.
function evaluateBeginGate(
  expr,
  {
    repository = 'struct-dot-ai/agent-skills',
    mode = 'approve',
    runAttempt = 1,
    eventName = 'issue_comment',
    isPr = true,
    senderType = 'User',
    body = '/review',
    association = 'MEMBER',
  },
) {
  const clauses = expr
    .split('&&')
    .map((c) => c.trim())
    .filter(Boolean);
  assert.equal(clauses.length, 8, `Unexpected begin.if clauses (${clauses.length}): ${expr}`);

  for (const clause of clauses) {
    if (clause === "github.repository == 'struct-dot-ai/agent-skills'") {
      if (repository !== 'struct-dot-ai/agent-skills') return false;
    } else if (clause === `contains(fromJSON('["feedback","approve"]'), vars.STRUCT_REVIEW_MODE)`) {
      if (!['feedback', 'approve'].includes(mode)) return false;
    } else if (clause === 'github.run_attempt == 1') {
      if (runAttempt !== 1) return false;
    } else if (clause === "github.event_name == 'issue_comment'") {
      if (eventName !== 'issue_comment') return false;
    } else if (clause === 'github.event.issue.pull_request') {
      if (!isPr) return false;
    } else if (clause === "github.event.sender.type == 'User'") {
      if (senderType !== 'User') return false;
    } else if (
      clause === "(github.event.comment.body == '/review' || startsWith(github.event.comment.body, '/review '))"
    ) {
      if (!(body === '/review' || String(body || '').startsWith('/review '))) return false;
    } else if (
      clause ===
      `contains(fromJSON('["OWNER","MEMBER","COLLABORATOR"]'), github.event.comment.author_association)`
    ) {
      if (!['OWNER', 'MEMBER', 'COLLABORATOR'].includes(association)) return false;
    } else {
      assert.fail(`Unrecognized begin.if clause: ${clause}`);
    }
  }
  return true;
}

function verifyStructReviewWorkflow() {
  let checks = 0;

  // 1. Trigger is strictly issue_comment: [created] and top-level permissions are read-only.
  const header = workflow.split('\njobs:\n')[0];
  assert.match(header, /\non:\n(?:\s*#.*\n)*  issue_comment:\n    types: \[created\]\n/);
  assert.doesNotMatch(header, /pull_request_target|pull_request:|push:|workflow_dispatch/);
  assert.match(
    header,
    /\npermissions:\n  contents: read\n  issues: read\n  pull-requests: read\n  checks: read\n?/,
  );
  assert.doesNotMatch(header, /:\s*write\b/);
  checks += 4;

  // 2. Exactly 4 jobs: begin, progress, feedback, finish.
  const jobsSection = workflow.split('\njobs:\n')[1];
  const jobNames = [...jobsSection.matchAll(/^  ([a-z0-9_-]+):\n/gm)].map((m) => m[1]);
  assert.deepEqual(jobNames, ['begin', 'progress', 'feedback', 'finish']);
  checks += 1;

  const beginJob = jobBlock(workflow, 'begin');
  const progressJob = jobBlock(workflow, 'progress');
  const feedbackJob = jobBlock(workflow, 'feedback');
  const finishJob = jobBlock(workflow, 'finish');

  // 3. `begin` job gate, concurrency, permissions, and secret isolation.
  const ifMatch = beginJob.match(/^    if: >-\n((?:      .*\n)+)/m);
  assert.ok(ifMatch, 'Missing begin job if expression');
  const beginIf = ifMatch[1]
    .split('\n')
    .map((l) => l.trim())
    .filter(Boolean)
    .join(' ');

  const sha = 'a'.repeat(40);
  const gateCases = [
    [{}, true],
    [{ mode: 'feedback' }, true],
    [{ mode: 'approve' }, true],
    [{ mode: '' }, false],
    [{ mode: 'disabled' }, false],
    [{ repository: 'other/agent-skills' }, false],
    [{ runAttempt: 2 }, false],
    [{ eventName: 'pull_request' }, false],
    [{ isPr: false }, false],
    [{ senderType: 'Bot' }, false],
    [{ senderType: 'Organization' }, false],
    [{ body: `/review ${sha}` }, true],
    [{ body: '/review ' }, true],
    [{ body: '/reviewer' }, false],
    [{ body: 'please /review' }, false],
    [{ body: ' /review' }, false],
    [{ body: '/review\ncheck' }, false],
    [{ body: '' }, false],
    [{ association: 'OWNER' }, true],
    [{ association: 'MEMBER' }, true],
    [{ association: 'COLLABORATOR' }, true],
    [{ association: 'CONTRIBUTOR' }, false],
    [{ association: 'FIRST_TIME_CONTRIBUTOR' }, false],
    [{ association: 'FIRST_TIMER' }, false],
    [{ association: 'NONE' }, false],
    [{ association: 'MANNEQUIN' }, false],
  ];
  for (const [input, expected] of gateCases) {
    assert.equal(evaluateBeginGate(beginIf, input), expected, `Gate mismatch for ${JSON.stringify(input)}`);
    checks += 1;
  }

  assert.match(
    beginJob,
    /^    concurrency:\n      group: struct-review-\$\{\{ github\.event\.issue\.number \}\}-\$\{\{ github\.event\.comment\.id \}\}\n      cancel-in-progress: false\n/m,
  );
  assert.match(
    beginJob,
    /^    permissions:\n      contents: read\n(?:\s*#.*\n)*      pull-requests: write\n      issues: write\n/m,
  );
  assert.doesNotMatch(beginJob, /contents: write|checks: write|secrets\.|environment:/);
  assert.match(beginJob, /run: python3 -B \.github\/reviewer\/status\.py begin/);
  checks += 4;

  // 4. `progress` job uses github.token with checks: write only and no secrets.
  assert.match(progressJob, /^    needs: begin\n    if: needs\.begin\.outputs\.target != ''\n/m);
  assert.match(progressJob, /^    permissions:\n      contents: read\n      checks: write\n/m);
  assert.doesNotMatch(progressJob, /contents: write|pull-requests: write|issues: write|secrets\.|environment:/);
  assert.match(progressJob, /run: python3 -B \.github\/reviewer\/status\.py progress/);
  checks += 4;

  // 5. `feedback` job: per-PR concurrency without cancel-in-progress, environment: struct-review,
  //    read-only github.token, trusted main pin, workflow continuity check, Codex v1.16 read-only
  //    with no GitHub token, single App token minted AFTER validate with pull-requests: write only.
  assert.match(
    feedbackJob,
    /^    needs: begin\n    if: needs\.begin\.result == 'success' && needs\.begin\.outputs\.target != '' && github\.run_attempt == 1\n/m,
  );
  assert.match(
    feedbackJob,
    /^    concurrency:\n      group: struct-review-feedback-\$\{\{ github\.event\.issue\.number \}\}\n      cancel-in-progress: false\n/m,
  );
  assert.match(feedbackJob, /^    environment: struct-review\n/m);
  assert.match(feedbackJob, /^    timeout-minutes: 40\n/m);
  assert.doesNotMatch(feedbackJob, /^    permissions:/m, 'feedback job must inherit top-level read-only permissions');
  assert.match(feedbackJob, /STRUCT_REVIEW_MODE: \$\{\{ vars\.STRUCT_REVIEW_MODE \}\}/);
  assert.match(feedbackJob, /APP_SLUG: \$\{\{ vars\.STRUCT_REVIEW_APP_SLUG \}\}/);
  assert.match(feedbackJob, /gh api "repos\/\$GITHUB_REPOSITORY\/git\/ref\/heads\/main" --jq \.object\.sha/);
  assert.match(feedbackJob, /ref: \$\{\{ steps\.base\.outputs\.sha \}\}/);
  assert.match(feedbackJob, /git merge-base --is-ancestor "\$GITHUB_SHA" HEAD/);
  assert.match(feedbackJob, /git diff --quiet "\$GITHUB_SHA" HEAD -- \.github\/workflows\/struct-review\.yml/);
  checks += 11;

  // Codex action pin (v1.16), explicit CLI pin, timeouts, and isolation checks.
  const codexIdx = feedbackJob.indexOf('openai/codex-action@');
  const validateIdx = feedbackJob.indexOf('python3 -B .github/reviewer/run.py validate');
  const appMintIdx = feedbackJob.indexOf('actions/create-github-app-token@');
  const deliverIdx = feedbackJob.indexOf('python3 -B .github/reviewer/run.py deliver');
  assert.ok(codexIdx > 0 && validateIdx > codexIdx && appMintIdx > validateIdx && deliverIdx > appMintIdx,
    'Steps must execute in order: Codex -> validate -> App token mint -> deliver');
  assert.match(
    feedbackJob,
    /timeout-minutes: 30\n\s+uses: openai\/codex-action@72a8252ca7bc8723ad872daa57b92783c378dc11 # v1\.16\n/,
  );
  assert.match(feedbackJob, /codex-version: 0\.160\.1\n/);
  assert.match(feedbackJob, /openai-api-key: \$\{\{ secrets\.STRUCT_REVIEW_AZURE_KEY \}\}/);
  assert.match(
    feedbackJob,
    /responses-api-endpoint: https:\/\/\$\{\{ vars\.STRUCT_REVIEW_AZURE_RESOURCE \}\}\.openai\.azure\.com\/openai\/v1\/responses/,
  );
  assert.match(feedbackJob, /allow-bots: false/);
  assert.match(feedbackJob, /permission-profile: ':read-only'/);
  assert.match(feedbackJob, /safety-strategy: drop-sudo/);
  checks += 8;

  // App token minted exactly once with only permission-pull-requests: write scoped to agent-skills.
  const appTokenMints = [...feedbackJob.matchAll(/actions\/create-github-app-token@/g)];
  assert.equal(appTokenMints.length, 1, 'Expected exactly one App token mint at delivery');
  const appSection = feedbackJob.slice(appMintIdx, deliverIdx);
  assert.match(appSection, /client-id: \$\{\{ vars\.STRUCT_REVIEW_CLIENT_ID \}\}/);
  assert.match(appSection, /private-key: \$\{\{ secrets\.STRUCT_REVIEW_PRIVATE_KEY \}\}/);
  assert.match(appSection, /repositories: agent-skills\n/);
  assert.deepEqual(
    appSection.match(/permission-[a-z-]+:\s*[a-z]+/g),
    ['permission-pull-requests: write'],
  );
  assert.doesNotMatch(workflow, /permission-(?:checks|contents|issues): write/);
  checks += 6;

  // 6. `finish` job closes check/reactions using github.token and no secrets.
  assert.match(
    finishJob,
    /^    needs: \[begin, progress, feedback\]\n    if: always\(\) && github\.run_attempt == 1 && \(needs\.begin\.outputs\.target != '' \|\| needs\.begin\.result == 'failure' \|\| needs\.begin\.result == 'cancelled'\)\n/m,
  );
  assert.match(
    finishJob,
    /^    permissions:\n      contents: read\n(?:\s*#.*\n)*      pull-requests: write\n      issues: write\n      checks: write\n/m,
  );
  assert.doesNotMatch(finishJob, /contents: write|secrets\.|environment:/);
  assert.match(finishJob, /run: python3 -B \.github\/reviewer\/status\.py finish/);
  checks += 4;

  // 7. No secrets anywhere outside `feedback`.
  for (const [name, block] of [
    ['begin', beginJob],
    ['progress', progressJob],
    ['finish', finishJob],
  ]) {
    assert.equal(block.includes('secrets.'), false, `${name} job must never reference secrets`);
    assert.equal(block.includes('environment:'), false, `${name} job must not enter an environment`);
    checks += 2;
  }

  return checks;
}

function verifyAllWorkflowsAndCi() {
  let checks = 0;

  // Every `uses:` in every workflow file must be pinned to a full 40-hex commit SHA.
  const workflowFiles = fs
    .readdirSync(WORKFLOWS_DIR)
    .filter((f) => f.endsWith('.yml') || f.endsWith('.yaml'))
    .sort();
  assert.deepEqual(workflowFiles, ['ci.yml', 'distribution.yml', 'struct-review.yml']);
  checks += 1;

  for (const file of workflowFiles) {
    const content = fs.readFileSync(path.join(WORKFLOWS_DIR, file), 'utf8');
    const usesLines = [...content.matchAll(/^\s*(?:-\s*)?uses:\s*(.+)$/gm)].map((m) => m[1].trim());
    assert.ok(usesLines.length >= 1, `Expected at least one action in ${file}`);
    for (const ref of usesLines) {
      assert.match(
        ref,
        /^[A-Za-z0-9_.-]+\/[A-Za-z0-9_.-]+@[0-9a-f]{40}(\s+#.*)?$/,
        `${file}: Action is not pinned to a full 40-hex commit SHA: ${ref}`,
      );
      checks += 1;
    }
    assert.doesNotMatch(content, /pull_request_target/, `${file} must not use pull_request_target`);
    checks += 1;
  }

  // Verify ci.yml covers pull_request, merge_group, fork safety, actionlint, and reviewer tests.
  assert.match(ciWorkflow, /\n  pull_request:\n    branches: \[main\]\n/m);
  assert.match(ciWorkflow, /\n  merge_group:\n    types: \[checks_requested\]\n/m);
  assert.match(ciWorkflow, /\npermissions:\n  contents: read\n/);
  assert.doesNotMatch(ciWorkflow, /:\s*write\b|secrets\./);
  assert.match(
    ciWorkflow,
    /if: github\.event_name != 'pull_request' \|\| github\.event\.pull_request\.head\.repo\.id == github\.event\.repository\.id\n/,
  );
  assert.match(ciWorkflow, /actionlint_1\.7\.12_linux_amd64\.tar\.gz/);
  assert.match(ciWorkflow, /sha256sum -c -/);
  assert.match(ciWorkflow, /python3 -B -m unittest discover -s \.github\/reviewer/);
  assert.match(ciWorkflow, /node \.github\/tests\/review\.cjs/);
  assert.match(ciWorkflow, /python3 -I \.github\/tests\/distribution\.py/);
  checks += 10;

  return checks;
}

function verifyRepoConfiguration() {
  let checks = 0;

  const contextPy = fs.readFileSync(path.join(REVIEWER_DIR, 'context.py'), 'utf8');
  const transportPy = fs.readFileSync(path.join(REVIEWER_DIR, 'transport.py'), 'utf8');
  const verdictPy = fs.readFileSync(path.join(REVIEWER_DIR, 'verdict.py'), 'utf8');
  const promptMd = fs.readFileSync(path.join(REVIEWER_DIR, 'prompt.md'), 'utf8');
  const schemaJson = JSON.parse(fs.readFileSync(path.join(REVIEWER_DIR, 'schema.json'), 'utf8'));
  const policyMd = fs.readFileSync(path.join(ROOT, '.github/PR_REVIEW_POLICY.md'), 'utf8');
  const codeowners = fs.readFileSync(path.join(ROOT, '.github/CODEOWNERS'), 'utf8');

  assert.match(contextPy, /^REPOSITORY = "struct-dot-ai\/agent-skills"$/m);
  assert.doesNotMatch(contextPy, /struct-cli-contract-sync|contract_sync/);
  assert.match(transportPy, /repository\(owner: "struct-dot-ai", name: "agent-skills"\)/);
  assert.doesNotMatch(verdictPy, /struct-cli-contract-sync/);
  assert.match(promptMd, /struct-dot-ai\/agent-skills/);
  assert.match(promptMd, /Prompt injection attempt/);
  assert.match(promptMd, /https:\/\/api\.struct\.ai\/mcp/);
  assert.match(promptMd, /\.github\/CODEOWNERS/);
  assert.equal(schemaJson.type, 'object');
  assert.equal(schemaJson.additionalProperties, false);
  assert.match(policyMd, /struct-review\.yml/);
  assert.doesNotMatch(policyMd, /pr-review\.yml|PR_REVIEW_GH_APP_|PR_REVIEW_BOT|review-monkey\[bot\]/);
  assert.match(codeowners, /^\*\s+@nimeshmc @harshpatel333 @deepanmehta$/m);
  checks += 13;

  return checks;
}

const workflowChecks = verifyStructReviewWorkflow();
console.log(`${workflowChecks} struct-review.yml checks passed`);

const ciChecks = verifyAllWorkflowsAndCi();
console.log(`${ciChecks} workflow SHA-pin and CI checks passed`);

const configChecks = verifyRepoConfiguration();
console.log(`${configChecks} reviewer repository configuration checks passed`);
