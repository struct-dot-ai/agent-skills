"""Verify reproducible release archive building on a reviewed checkout only."""

import json
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest
from zipfile import ZipFile

ROOT = Path(__file__).resolve().parents[2]
BUILDER = ROOT / '.github/releases/build.py'
CHECKSUMS = ROOT / '.github/releases/struct-v0.5.0.sha256'
PINNED_SOURCE = 'dbfa198b277def624f8e0589a87ec7cda83312bf'


def run_builder(*args):
    return subprocess.run(
        [sys.executable, '-I', str(BUILDER), *args],
        capture_output=True,
        text=True,
        check=False,
    )


class ReleaseBuildTests(unittest.TestCase):
    def test_pinned_release_reproducible_and_matches_checksums(self):
        with tempfile.TemporaryDirectory() as t1, tempfile.TemporaryDirectory() as t2:
            d1, d2 = Path(t1), Path(t2)
            r1 = run_builder('--repo', str(ROOT), '--ref', PINNED_SOURCE, '--out', str(d1), '--check', str(CHECKSUMS))
            self.assertEqual(r1.returncode, 0, r1.stderr)
            r2 = run_builder('--repo', str(ROOT), '--ref', PINNED_SOURCE, '--out', str(d2), '--check', str(CHECKSUMS))
            self.assertEqual(r2.returncode, 0, r2.stderr)
            self.assertEqual(r1.stdout, r2.stdout)

            for name in ('struct-0.5.0.zip', 'struct-marketplace-0.5.0.zip'):
                self.assertEqual((d1 / name).read_bytes(), (d2 / name).read_bytes())

            with ZipFile(d1 / 'struct-0.5.0.zip') as zf:
                names = zf.namelist()
                self.assertEqual(
                    names,
                    [
                        'LICENSE',
                        'assets/icon-dark.png',
                        'assets/icon.png',
                        'mcp.json',
                        'plugin.json',
                        'skills/struct-observability/SKILL.md',
                    ],
                )
                for info in zf.infolist():
                    self.assertEqual(info.date_time, (1980, 1, 1, 0, 0, 0))
                    self.assertEqual(info.create_system, 3)
                    self.assertEqual(info.external_attr >> 16, 0o100644)
                mcp = json.loads(zf.read('mcp.json').decode('utf-8'))
                self.assertEqual(
                    mcp,
                    {
                        '$schema': 'https://agent-plugins.org/schemas/1.0.0/mcp.schema.json',
                        'mcpServers': {
                            'struct': {
                                'type': 'streamable-http',
                                'url': 'https://api.struct.ai/mcp',
                            },
                        },
                    },
                )
                plugin = json.loads(zf.read('plugin.json').decode('utf-8'))
                self.assertEqual(plugin['$schema'], 'https://agent-plugins.org/schemas/1.0.0/plugin.schema.json')
                self.assertEqual(plugin['name'], 'struct')
                self.assertEqual(plugin['version'], '0.5.0')
                self.assertEqual(plugin['license'], 'MIT')
                self.assertIn('interface', plugin['extensions']['com.openai'])
                self.assertIn('publication', plugin['extensions']['com.openai'])
                skill = zf.read('skills/struct-observability/SKILL.md').decode('utf-8')
                self.assertIn('STRUCT_MODE=cloud', skill)
                self.assertIn('STRUCT_TOKEN_ORIGIN', skill)

            with ZipFile(d1 / 'struct-marketplace-0.5.0.zip') as zf:
                names = zf.namelist()
                self.assertEqual(names, sorted(names))
                self.assertEqual(len(names), 15)
                self.assertIn('.agents/plugins/marketplace.json', names)
                self.assertIn('.claude-plugin/marketplace.json', names)
                self.assertIn('.cursor-plugin/marketplace.json', names)
                self.assertIn('README.md', names)
                self.assertIn('LICENSE', names)
                readme = zf.read('README.md').decode('utf-8')
                self.assertNotIn('](python/v3/struct-python-check.py)', readme)
                self.assertIn(
                    f'](https://github.com/struct-dot-ai/agent-skills/blob/{PINNED_SOURCE}/python/v3/struct-python-check.py)',
                    readme,
                )
                skill = zf.read('plugins/struct/skills/struct-observability/SKILL.md').decode('utf-8')
                self.assertIn('STRUCT_MODE=cloud', skill)
                for info in zf.infolist():
                    self.assertEqual(info.date_time, (1980, 1, 1, 0, 0, 0))
                    self.assertEqual(info.create_system, 3)
                    self.assertEqual(info.external_attr >> 16, 0o100644)

    def test_fixture_reproducibility_and_rejection_without_check(self):
        with tempfile.TemporaryDirectory() as temp:
            base = Path(temp)
            root = base / 'repo'
            root.mkdir()
            for folder in ('.agents', '.claude-plugin', '.cursor-plugin', 'plugins'):
                shutil.copytree(ROOT / folder, root / folder, symlinks=True)
            for name in ('LICENSE', 'README.md'):
                shutil.copyfile(ROOT / name, root / name)

            subprocess.run(['git', 'init', '-q'], cwd=root, check=True)
            subprocess.run(['git', 'config', 'user.name', 'Test'], cwd=root, check=True)
            subprocess.run(['git', 'config', 'user.email', 'test@example.invalid'], cwd=root, check=True)

            def commit_all(msg):
                subprocess.run(['git', 'add', '-A'], cwd=root, check=True)
                subprocess.run(['git', 'commit', '-q', '-m', msg], cwd=root, check=True)

            commit_all('baseline')

            # General reproducibility on the same selected fixture revision (without --check).
            out1, out2 = base / 'out1', base / 'out2'
            r1 = run_builder('--repo', str(root), '--out', str(out1))
            self.assertEqual(r1.returncode, 0, r1.stderr)
            r2 = run_builder('--repo', str(root), '--out', str(out2))
            self.assertEqual(r2.returncode, 0, r2.stderr)
            self.assertEqual(r1.stdout, r2.stdout)
            for name in ('struct-0.5.0.zip', 'struct-marketplace-0.5.0.zip'):
                self.assertEqual((out1 / name).read_bytes(), (out2 / name).read_bytes())

            # Flag-like --ref rejected before creating output directory.
            ref_out = base / 'bad_ref_out'
            bad_ref = run_builder('--repo', str(root), '--ref=--all', '--out', str(ref_out))
            self.assertNotEqual(bad_ref.returncode, 0)
            self.assertIn('Invalid Git ref', bad_ref.stderr)
            self.assertFalse(ref_out.exists())

            # Symlink target in output dir and symlink output dir rejected.
            sym_out = base / 'sym_out'
            sym_out.mkdir()
            (sym_out / 'struct-0.5.0.zip').symlink_to(base / 'outside')
            bad_sym = run_builder('--repo', str(root), '--out', str(sym_out))
            self.assertNotEqual(bad_sym.returncode, 0)
            self.assertIn('symlink', bad_sym.stderr)

            sym_dir = base / 'sym_dir'
            sym_dir.symlink_to(out1)
            bad_sym_dir = run_builder('--repo', str(root), '--out', str(sym_dir))
            self.assertNotEqual(bad_sym_dir.returncode, 0)
            self.assertIn('symlink', bad_sym_dir.stderr)

            # Checksum file tampering rejected.
            for label, content, expected_err in [
                ('mismatch', '0' * 64 + '  struct-0.5.0.zip\n' + '0' * 64 + '  struct-marketplace-0.5.0.zip\n', 'Checksum mismatch'),
                ('malformed', 'not-a-checksum-line\n', 'Malformed checksum'),
                ('missing', '0' * 64 + '  struct-0.5.0.zip\n', 'Checksum mismatch'),
            ]:
                with self.subTest(checksum_case=label):
                    bad_file = base / f'{label}.sha256'
                    bad_file.write_text(content, encoding='utf-8')
                    res = run_builder('--repo', str(root), '--out', str(out1), '--check', str(bad_file))
                    self.assertNotEqual(res.returncode, 0)
                    self.assertIn(expected_err, res.stderr)

            # Contract violations rejected WITHOUT --check and before writing any ZIPs.
            plugin = root / 'plugins/struct'
            for label, target, old, new, expected_err in [
                ('claude-hooks', plugin / '.claude-plugin/plugin.json', '"name":', '"hooks": {}, "name":', 'manifest fields'),
                ('cursor-skills', plugin / '.cursor-plugin/plugin.json', '"logo":', '"skills": [], "logo":', 'manifest fields'),
                ('codex-skills-path', plugin / '.codex-plugin/plugin.json', '"./skills/"', '"./other/"', 'Codex paths'),
                ('codex-mcp-path', plugin / '.codex-plugin/plugin.json', '"./.mcp.json"', '"./mcp.json"', 'Codex paths'),
                ('catalog-extra-field', root / '.claude-plugin/marketplace.json', '"source":', '"commands": [], "source":', 'entry fields'),
                ('mcp-url', plugin / '.mcp.json', 'https://api.struct.ai/mcp', 'https://example.invalid/mcp', 'MCP configuration'),
                ('dup-key', plugin / 'mcp.json', '"url":', '"url": "x", "url":', 'Duplicate JSON key'),
                ('version-mismatch', plugin / '.claude-plugin/plugin.json', '"0.5.0"', '"0.5.1"', 'release version'),
                ('bad-frontmatter', plugin / 'skills/struct-observability/SKILL.md', 'name: struct-', 'name: other-', 'frontmatter'),
                ('license', plugin / 'LICENSE', 'MIT License', 'Other License', 'MIT notice'),
                ('broken-readme-link', root / 'README.md', '[MIT License](LICENSE)', '[Missing](docs/missing.md)', 'Broken relative link'),
            ]:
                with self.subTest(tamper=label):
                    orig = target.read_text('utf-8')
                    self.assertIn(old, orig)
                    target.write_text(orig.replace(old, new, 1), encoding='utf-8')
                    commit_all(label)
                    case_out = base / f'out_{label}'
                    res = run_builder('--repo', str(root), '--out', str(case_out))
                    self.assertNotEqual(res.returncode, 0)
                    self.assertIn(expected_err, res.stderr)
                    self.assertFalse(case_out.exists(), f'Expected no ZIP output on failed {label}')
                    target.write_text(orig, encoding='utf-8')
                    commit_all(f'restore-{label}')

            # Missing component path rejected before writing ZIPs.
            svg = plugin / 'assets/struct.svg'
            svg_bytes = svg.read_bytes()
            svg.unlink()
            commit_all('missing-svg')
            missing_out = base / 'out_missing_svg'
            res = run_builder('--repo', str(root), '--out', str(missing_out))
            self.assertNotEqual(res.returncode, 0)
            self.assertIn('plugin file list', res.stderr)
            self.assertFalse(missing_out.exists())
            svg.write_bytes(svg_bytes)
            commit_all('restore-svg')

            # Extra file under plugins/struct/ rejected before writing ZIPs.
            extra = plugin / 'extra.txt'
            extra.write_text('x', encoding='utf-8')
            commit_all('extra-file')
            extra_out = base / 'out_extra'
            res = run_builder('--repo', str(root), '--out', str(extra_out))
            self.assertNotEqual(res.returncode, 0)
            self.assertIn('plugin file list', res.stderr)
            self.assertFalse(extra_out.exists())
            extra.unlink()
            commit_all('remove-extra')

            # Symlink replacing a packaged file rejected before writing ZIPs.
            lic = plugin / 'LICENSE'
            lic_bytes = lic.read_bytes()
            lic.unlink()
            lic.symlink_to('../../LICENSE')
            commit_all('symlink-license')
            sym_lic_out = base / 'out_sym_lic'
            res = run_builder('--repo', str(root), '--out', str(sym_lic_out))
            self.assertNotEqual(res.returncode, 0)
            self.assertIn('Expected regular file', res.stderr)
            self.assertFalse(sym_lic_out.exists())
            lic.unlink()
            lic.write_bytes(lic_bytes)
            commit_all('restore-license')


if __name__ == '__main__':
    unittest.main()
