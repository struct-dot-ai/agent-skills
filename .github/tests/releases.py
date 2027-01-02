"""Verify reproducible release archive building on a reviewed checkout only."""

import importlib.util
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
sys.dont_write_bytecode = True
import tempfile
import unittest
from zipfile import ZipFile

ROOT = Path(__file__).resolve().parents[2]
BUILDER = ROOT / '.github/releases/build.py'
CONTRACT_PATH = ROOT / '.github/distribution_contract.py'


def load_contract():
    spec = importlib.util.spec_from_file_location('distribution_contract', CONTRACT_PATH)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


CONTRACT = load_contract()


def run_builder(*args):
    return subprocess.run(
        [sys.executable, '-I', str(BUILDER), *args],
        capture_output=True,
        text=True,
        check=False,
    )


class ReleaseBuildTests(unittest.TestCase):
    def test_head_release_reproducible_and_matches_generated_checksums(self):
        codex_manifest = json.loads((ROOT / 'plugins/struct/.codex-plugin/plugin.json').read_text('utf-8'))
        version = codex_manifest['version']
        head_commit = subprocess.check_output(['git', '-C', str(ROOT), 'rev-parse', 'HEAD'], text=True).strip()
        single_name = f'struct-{version}.zip'
        marketplace_name = f'struct-marketplace-{version}.zip'
        expected_skill_entries = sorted(
            rel for rel in CONTRACT.EXPECTED_PLUGIN_FILES if rel.startswith('skills/')
        )
        expected_single_entries = sorted([
            'LICENSE',
            'assets/icon-dark.png',
            'assets/icon.png',
            'mcp.json',
            'plugin.json',
            *expected_skill_entries,
        ])
        expected_marketplace_entries = sorted([
            'LICENSE',
            'README.md',
            *CONTRACT.CATALOG_PATHS,
            *(f'{CONTRACT.PLUGIN_ROOT}/{rel}' for rel in CONTRACT.EXPECTED_PLUGIN_FILES),
        ])

        with tempfile.TemporaryDirectory() as t1, tempfile.TemporaryDirectory() as t2:
            d1, d2 = Path(t1), Path(t2)
            r1 = run_builder('--repo', str(ROOT), '--ref', head_commit, '--out', str(d1))
            self.assertEqual(r1.returncode, 0, r1.stderr)
            checksums = d1 / f'struct-v{version}.sha256'
            checksums.write_text(r1.stdout, encoding='utf-8')
            r2 = run_builder('--repo', str(ROOT), '--ref', head_commit, '--out', str(d2), '--check', str(checksums))
            self.assertEqual(r2.returncode, 0, r2.stderr)
            self.assertEqual(r1.stdout, r2.stdout)

            for name in (single_name, marketplace_name):
                self.assertEqual((d1 / name).read_bytes(), (d2 / name).read_bytes())

            with ZipFile(d1 / single_name) as zf:
                self.assertEqual(zf.namelist(), expected_single_entries)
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
                self.assertEqual(plugin['version'], version)
                self.assertEqual(plugin['license'], 'MIT')
                self.assertIn('interface', plugin['extensions']['com.openai'])
                self.assertIn('publication', plugin['extensions']['com.openai'])
                release_notes = plugin['extensions']['com.openai']['publication']['release_notes']
                for skill_name in ('struct-setup', 'struct-debug'):
                    self.assertIn(skill_name, release_notes)
                setup_skill = zf.read('skills/struct-setup/SKILL.md').decode('utf-8')
                self.assertIn('STRUCT_MODE=cloud', setup_skill)
                self.assertIn('STRUCT_TOKEN_ORIGIN', setup_skill)
                self.assertIn('@struct-ai/sdk/start', setup_skill)
                debug_skill = zf.read('skills/struct-debug/SKILL.md').decode('utf-8')
                self.assertIn('references/query-language.md', debug_skill)
                self.assertNotIn('skills/struct-query/SKILL.md', zf.namelist())
                self.assertNotIn('skills/struct-observability/SKILL.md', zf.namelist())

            with ZipFile(d1 / marketplace_name) as zf:
                self.assertEqual(zf.namelist(), expected_marketplace_entries)
                readme = zf.read('README.md').decode('utf-8')
                self.assertNotIn('](python/v3/struct-python-check.py)', readme)
                self.assertIn(
                    f'](https://github.com/struct-dot-ai/agent-skills/blob/{head_commit}/python/v3/struct-python-check.py)',
                    readme,
                )
                setup_skill = zf.read('plugins/struct/skills/struct-setup/SKILL.md').decode('utf-8')
                self.assertIn('STRUCT_MODE=cloud', setup_skill)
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

            codex_manifest = json.loads((root / 'plugins/struct/.codex-plugin/plugin.json').read_text('utf-8'))
            fixture_version = codex_manifest['version']
            major, minor, patch = fixture_version.split('.')
            other_version = f'{major}.{minor}.{int(patch) + 1}'
            single_name = f'struct-{fixture_version}.zip'
            marketplace_name = f'struct-marketplace-{fixture_version}.zip'

            # General reproducibility on the same selected fixture revision (without --check).
            out1, out2 = base / 'out1', base / 'out2'
            r1 = run_builder('--repo', str(root), '--out', str(out1))
            self.assertEqual(r1.returncode, 0, r1.stderr)
            r2 = run_builder('--repo', str(root), '--out', str(out2))
            self.assertEqual(r2.returncode, 0, r2.stderr)
            self.assertEqual(r1.stdout, r2.stdout)
            for name in (single_name, marketplace_name):
                self.assertEqual((out1 / name).read_bytes(), (out2 / name).read_bytes())

            # Flag-like --ref rejected before creating output directory.
            ref_out = base / 'bad_ref_out'
            bad_ref = run_builder('--repo', str(root), '--ref=--all', '--out', str(ref_out))
            self.assertNotEqual(bad_ref.returncode, 0)
            self.assertIn('Invalid Git ref', bad_ref.stderr)
            self.assertFalse(ref_out.exists())

            # Symlink at either archive destination leaves zero ZIPs written and sentinel untouched.
            for idx, archive_name in enumerate((single_name, marketplace_name)):
                with self.subTest(symlink_dest=archive_name):
                    sentinel = base / f'sentinel_{idx}'
                    sentinel_bytes = f'sentinel-{idx}'.encode('utf-8')
                    sentinel.write_bytes(sentinel_bytes)
                    sym_out = base / f'sym_out_{idx}'
                    sym_out.mkdir()
                    (sym_out / archive_name).symlink_to(sentinel)
                    bad_sym = run_builder('--repo', str(root), '--out', str(sym_out))
                    self.assertNotEqual(bad_sym.returncode, 0)
                    self.assertIn('symlink', bad_sym.stderr)
                    self.assertEqual([p.name for p in sym_out.iterdir()], [archive_name])
                    self.assertEqual(sentinel.read_bytes(), sentinel_bytes)

            sym_dir = base / 'sym_dir'
            sym_dir.symlink_to(out1)
            bad_sym_dir = run_builder('--repo', str(root), '--out', str(sym_dir))
            self.assertNotEqual(bad_sym_dir.returncode, 0)
            self.assertIn('symlink', bad_sym_dir.stderr)

            # Existing non-regular destinations (directory, FIFO, non-dir out_dir) fail before writing.
            dir_out = base / 'dir_dest_out'
            (dir_out / marketplace_name).mkdir(parents=True)
            bad_dir_dest = run_builder('--repo', str(root), '--out', str(dir_out))
            self.assertNotEqual(bad_dir_dest.returncode, 0)
            self.assertIn('Expected regular output file', bad_dir_dest.stderr)
            self.assertEqual([p.name for p in dir_out.iterdir()], [marketplace_name])

            if hasattr(os, 'mkfifo'):
                fifo_out = base / 'fifo_dest_out'
                fifo_out.mkdir()
                os.mkfifo(fifo_out / single_name)
                bad_fifo = run_builder('--repo', str(root), '--out', str(fifo_out))
                self.assertNotEqual(bad_fifo.returncode, 0)
                self.assertIn('Expected regular output file', bad_fifo.stderr)
                self.assertEqual([p.name for p in fifo_out.iterdir()], [single_name])

            file_as_out = base / 'file_as_out'
            file_as_out.write_bytes(b'not-a-dir')
            bad_out_file = run_builder('--repo', str(root), '--out', str(file_as_out))
            self.assertNotEqual(bad_out_file.returncode, 0)
            self.assertIn('Expected output directory', bad_out_file.stderr)
            self.assertEqual(file_as_out.read_bytes(), b'not-a-dir')

            # Re-running into an existing directory with regular ZIP files overwrites cleanly.
            r_overwrite = run_builder('--repo', str(root), '--out', str(out1))
            self.assertEqual(r_overwrite.returncode, 0, r_overwrite.stderr)
            self.assertEqual(r_overwrite.stdout, r1.stdout)

            # Checksum file tampering rejected into fresh directories with zero ZIPs written.
            for label, content, expected_err in [
                ('mismatch', f'{"0" * 64}  {single_name}\n{"0" * 64}  {marketplace_name}\n', 'Checksum mismatch'),
                ('malformed', 'not-a-checksum-line\n', 'Malformed checksum'),
                ('missing', f'{"0" * 64}  {single_name}\n', 'Checksum mismatch'),
            ]:
                with self.subTest(checksum_case=label):
                    bad_file = base / f'{label}.sha256'
                    bad_file.write_text(content, encoding='utf-8')
                    check_out = base / f'check_out_{label}'
                    res = run_builder('--repo', str(root), '--out', str(check_out), '--check', str(bad_file))
                    self.assertNotEqual(res.returncode, 0)
                    self.assertIn(expected_err, res.stderr)
                    self.assertFalse(check_out.exists(), f'Expected no ZIP output on failed --check {label}')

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
                ('version-mismatch', plugin / '.claude-plugin/plugin.json', f'"{fixture_version}"', f'"{other_version}"', 'release version'),
                ('bad-frontmatter', plugin / 'skills/struct-debug/SKILL.md', 'name: struct-', 'name: other-', 'frontmatter'),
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
