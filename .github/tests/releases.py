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
    def test_reproducible_build_and_checksums(self):
        with tempfile.TemporaryDirectory() as t1, tempfile.TemporaryDirectory() as t2:
            d1, d2 = Path(t1), Path(t2)
            r1 = run_builder('--repo', str(ROOT), '--ref', PINNED_SOURCE, '--out', str(d1), '--check', str(CHECKSUMS))
            self.assertEqual(r1.returncode, 0, r1.stderr)
            r2 = run_builder('--repo', str(ROOT), '--ref', 'HEAD', '--out', str(d2), '--check', str(CHECKSUMS))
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
                    mcp['mcpServers']['struct'],
                    {'type': 'streamable-http', 'url': 'https://api.struct.ai/mcp'},
                )
                plugin = json.loads(zf.read('plugin.json').decode('utf-8'))
                self.assertEqual(plugin['name'], 'struct')
                self.assertEqual(plugin['version'], '0.5.0')
                self.assertEqual(plugin['license'], 'MIT')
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
                skill = zf.read('plugins/struct/skills/struct-observability/SKILL.md').decode('utf-8')
                self.assertIn('STRUCT_MODE=cloud', skill)
                for info in zf.infolist():
                    self.assertEqual(info.date_time, (1980, 1, 1, 0, 0, 0))
                    self.assertEqual(info.create_system, 3)
                    self.assertEqual(info.external_attr >> 16, 0o100644)

    def test_rejects_invalid_inputs_and_tampering(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp) / 'repo'
            out = Path(temp) / 'out'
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

            # Baseline succeeds
            ok = run_builder('--repo', str(root), '--out', str(out), '--check', str(CHECKSUMS))
            self.assertEqual(ok.returncode, 0, ok.stderr)

            # Flag-like --ref rejected
            bad_ref = run_builder('--repo', str(root), '--ref=--all', '--out', str(out))
            self.assertNotEqual(bad_ref.returncode, 0)
            self.assertIn('Invalid Git ref', bad_ref.stderr)

            # Symlink target in output dir rejected
            sym_out = Path(temp) / 'sym_out'
            sym_out.mkdir()
            (sym_out / 'struct-0.5.0.zip').symlink_to(Path(temp) / 'outside')
            bad_sym = run_builder('--repo', str(root), '--out', str(sym_out))
            self.assertNotEqual(bad_sym.returncode, 0)
            self.assertIn('symlink', bad_sym.stderr)

            # Checksum file tampering rejected
            for label, content, expected_err in [
                ('mismatch', '0' * 64 + '  struct-0.5.0.zip\n' + '0' * 64 + '  struct-marketplace-0.5.0.zip\n', 'Checksum mismatch'),
                ('malformed', 'not-a-checksum-line\n', 'Malformed checksum'),
                ('missing', '0' * 64 + '  struct-0.5.0.zip\n', 'Checksum mismatch'),
            ]:
                with self.subTest(checksum_case=label):
                    bad_file = Path(temp) / f'{label}.sha256'
                    bad_file.write_text(content, encoding='utf-8')
                    res = run_builder('--repo', str(root), '--out', str(out), '--check', str(bad_file))
                    self.assertNotEqual(res.returncode, 0)
                    self.assertIn(expected_err, res.stderr)

            # Packaged file tampering rejected
            plugin = root / 'plugins/struct'
            for label, target, old, new, expected_err in [
                ('mcp-url', plugin / '.mcp.json', 'https://api.struct.ai/mcp', 'https://example.invalid/mcp', '.mcp.json'),
                ('dup-key', plugin / 'mcp.json', '"url":', '"url": "x", "url":', 'Duplicate JSON key'),
                ('version-mismatch', plugin / '.claude-plugin/plugin.json', '"0.5.0"', '"0.5.1"', 'Mismatched plugin manifest versions'),
                ('license', plugin / 'LICENSE', 'MIT License', 'Other License', 'MIT LICENSE mismatch'),
            ]:
                with self.subTest(tamper=label):
                    orig = target.read_text('utf-8')
                    self.assertIn(old, orig)
                    target.write_text(orig.replace(old, new, 1), encoding='utf-8')
                    commit_all(label)
                    res = run_builder('--repo', str(root), '--out', str(out))
                    self.assertNotEqual(res.returncode, 0)
                    self.assertIn(expected_err, res.stderr)
                    target.write_text(orig, encoding='utf-8')
                    commit_all(f'restore-{label}')

            # Extra file under plugins/struct/ rejected
            extra = plugin / 'extra.txt'
            extra.write_text('x', encoding='utf-8')
            commit_all('extra-file')
            res = run_builder('--repo', str(root), '--out', str(out))
            self.assertNotEqual(res.returncode, 0)
            self.assertIn('Unexpected file set', res.stderr)
            extra.unlink()
            commit_all('remove-extra')

            # Symlink replacing a packaged file rejected
            lic = plugin / 'LICENSE'
            lic_bytes = lic.read_bytes()
            lic.unlink()
            lic.symlink_to('../../LICENSE')
            commit_all('symlink-license')
            res = run_builder('--repo', str(root), '--out', str(out))
            self.assertNotEqual(res.returncode, 0)
            self.assertIn('Expected regular file', res.stderr)
            lic.unlink()
            lic.write_bytes(lic_bytes)
            commit_all('restore-license')


if __name__ == '__main__':
    unittest.main()
