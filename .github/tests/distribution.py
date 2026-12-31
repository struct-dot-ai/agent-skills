"""Run the distribution workflow's actual check on a reviewed checkout only."""

from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[2]
WORKFLOW = (ROOT / '.github/workflows/distribution.yml').read_text()
CONTRACT = ROOT / '.github/distribution_contract.py'


class DistributionTests(unittest.TestCase):
    def test_job(self):
        self.assertIn("if: github.event_name != 'pull_request' || "
                      "github.event.pull_request.head.repo.id == github.event.repository.id\n", WORKFLOW)
        self.assertIn('merge_group:\n    types: [checks_requested]', WORKFLOW)
        self.assertIn('permissions:\n  contents: read\n', WORKFLOW)
        self.assertIn('persist-credentials: false', WORKFLOW)
        self.assertIn('run: python3 -I .github/distribution_contract.py\n', WORKFLOW)
        self.assertNotIn('pull_request_target', WORKFLOW)
        self.assertNotIn('secrets.', WORKFLOW)
        self.assertNotIn(': write', WORKFLOW)
        self.assertEqual(WORKFLOW.count('uses:'), 1)
        self.assertRegex(WORKFLOW, r'uses: actions/checkout@[0-9a-f]{40} ')

    def test_package(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            for name in ['.agents', '.claude-plugin', '.cursor-plugin', 'plugins']:
                shutil.copytree(ROOT / name, root / name, symlinks=True)
            shutil.copyfile(ROOT / 'LICENSE', root / 'LICENSE')
            plugin = root / 'plugins/struct'
            subprocess.run(['git', 'init', '-q'], cwd=root, check=True)

            def run(expected=None):
                subprocess.run(['git', 'add', '-A'], cwd=root, check=True)
                result = subprocess.run([sys.executable, '-I', str(CONTRACT)], cwd=root,
                                        capture_output=True, text=True)
                if expected is None:
                    self.assertEqual(result.returncode, 0, result.stderr)
                else:
                    self.assertNotEqual(result.returncode, 0)
                    self.assertIn(expected, result.stderr)

            run()
            for path, old, new, message in [
                (root / '.agents/plugins/marketplace.json', './plugins/struct', './other', 'plugin source'),
                (root / '.claude-plugin/marketplace.json', '"source":', '"commands": [], "source":', 'entry fields'),
                (plugin / '.cursor-plugin/plugin.json', '"logo":', '"skills": [], "logo":', 'manifest fields'),
                (plugin / '.mcp.json', 'https://api.struct.ai', 'https://example.invalid', 'MCP configuration'),
                (plugin / 'mcp.json', '"url":', '"url": "other", "url":', 'Duplicate JSON key'),
                (plugin / '.claude-plugin/plugin.json', '"name":', '"hooks": {}, "name":', 'manifest fields'),
                (plugin / 'skills/struct-setup/SKILL.md', 'name: struct-', 'name: other-', 'frontmatter'),
                (plugin / 'skills/struct-debug/SKILL.md', 'name: struct-', 'name: other-', 'frontmatter'),
                (plugin / 'skills/struct-query/SKILL.md', 'name: struct-', 'name: other-', 'frontmatter'),
                (plugin / 'skills/struct-observability/SKILL.md', 'name: struct-', 'name: other-', 'frontmatter'),
                (plugin / 'skills/struct-setup/SKILL.md', 'references/sdks.md', 'references/missing.md', 'skill reference'),
                (plugin / 'skills/struct-setup/SKILL.md', 'references/sdks.md', 'references/../SKILL.md', 'skill reference'),
                (plugin / 'skills/struct-setup/SKILL.md', 'references/sdks.md', '../references/sdks.md', 'skill reference'),
                (plugin / 'skills/struct-setup/SKILL.md', '(references/sdks.md)', '(../SKILL.md)', 'skill reference'),
                (plugin / 'LICENSE', 'MIT License', 'Other', 'MIT notice'),
            ]:
                with self.subTest(path=path):
                    original = path.read_text()
                    self.assertIn(old, original)
                    path.write_text(original.replace(old, new, 1))
                    run(message)
                    path.write_text(original)
            for skill_name in ['struct-setup', 'struct-debug', 'struct-query', 'struct-observability']:
                skill_file = plugin / f'skills/{skill_name}/SKILL.md'
                skill_original = skill_file.read_text()
                desc_line = next(line for line in skill_original.splitlines() if line.startswith('description: '))
                for bad_desc in [
                    '[',
                    '{',
                    'foo: bar',
                    'text # comment',
                    'null',
                    '~',
                    'true',
                    '123',
                    '3.14',
                    '{}',
                    '[]',
                    '"unterminated',
                ]:
                    with self.subTest(skill=skill_name, description=bad_desc):
                        skill_file.write_text(skill_original.replace(desc_line, f'description: {bad_desc}', 1))
                        run('frontmatter')
                        skill_file.write_text(skill_original)
            ref_file = plugin / 'skills/struct-setup/references/sdks.md'
            ref_original = ref_file.read_text()
            ref_file.write_text('')
            run('Empty plugin file')
            ref_file.write_text(ref_original)
            extra = plugin / 'extra.json'
            extra.write_text('{}')
            run('plugin file list')
            extra.unlink()
            extra.symlink_to('LICENSE')
            run('regular files')


if __name__ == '__main__':
    unittest.main()
