"""Build reproducible Struct plugin release ZIPs from a Git commit."""

import argparse
import hashlib
import json
from pathlib import Path
import re
import subprocess
import sys
from zipfile import ZIP_DEFLATED, ZipFile, ZipInfo

EXPECTED_MCP_URL = 'https://api.struct.ai/mcp'
EXPECTED_PLUGIN_FILES = {
    '.claude-plugin/plugin.json',
    '.codex-plugin/plugin.json',
    '.cursor-plugin/plugin.json',
    '.mcp.json',
    'LICENSE',
    'assets/icon-dark.png',
    'assets/icon.png',
    'assets/struct.svg',
    'mcp.json',
    'skills/struct-observability/SKILL.md',
}
MARKETPLACE_ROOT_FILES = (
    'README.md',
    'LICENSE',
    '.agents/plugins/marketplace.json',
    '.claude-plugin/marketplace.json',
    '.cursor-plugin/marketplace.json',
)
PORTABLE_RELEASE_NOTES = (
    'Install struct@struct-marketplace to set up, preview and verify live Observations, '
    'including during supported workspace trials. Includes Cloud plan guidance and an MIT license.'
)


def require(ok, message):
    if not ok:
        raise SystemExit(message)


def unique_pairs(pairs):
    require(len(dict(pairs)) == len(pairs), 'Duplicate JSON key')
    return dict(pairs)


def parse_json(raw):
    return json.loads(raw.decode('utf-8'), object_pairs_hook=unique_pairs)


def encode_json(value):
    return (json.dumps(value, ensure_ascii=False, indent=2) + '\n').encode('utf-8')


def git(repo, *args):
    result = subprocess.run(
        ['git', '-C', str(repo), *args],
        capture_output=True,
        check=False,
    )
    if result.returncode != 0:
        detail = result.stderr.decode('utf-8', errors='replace').strip()
        raise SystemExit(f'git {" ".join(args)} failed: {detail}')
    return result.stdout


def resolve_commit(repo, ref):
    require(bool(ref) and not ref.startswith('-'), f'Invalid Git ref: {ref!r}')
    return git(repo, 'rev-parse', '--verify', '--quiet', f'{ref}^{{commit}}').decode('ascii').strip()


def read_tree_modes(repo, commit):
    raw = git(repo, 'ls-tree', '-r', '-z', commit)
    modes = {}
    for entry in raw.split(b'\0')[:-1]:
        header, _, rel = entry.partition(b'\t')
        mode = header.split(b' ', 1)[0].decode('ascii')
        modes[rel.decode('utf-8')] = mode
    return modes


def read_blob(repo, commit, path):
    data = git(repo, 'show', f'{commit}:{path}')
    require(len(data) > 0, f'Empty packaged file: {path}')
    return data


def write_deterministic_zip(dest, files):
    require(not dest.is_symlink(), f'Refusing to write through symlink: {dest}')
    with ZipFile(dest, 'w') as zf:
        for name, data in sorted(files.items()):
            info = ZipInfo(name, date_time=(1980, 1, 1, 0, 0, 0))
            info.create_system = 3
            info.external_attr = 0o100644 << 16
            zf.writestr(info, data, compress_type=ZIP_DEFLATED, compresslevel=6)
    return hashlib.sha256(dest.read_bytes()).hexdigest()


def verify_checksum_file(path, digests):
    expected = {}
    for line in path.read_text('utf-8').splitlines():
        if not line.strip():
            continue
        match = re.fullmatch(r'([0-9a-f]{64})  (\S+)', line)
        require(match is not None, f'Malformed checksum line: {line!r}')
        digest, name = match.groups()
        require(name not in expected, f'Duplicate checksum entry: {name}')
        expected[name] = digest
    require(expected == digests, f'Checksum mismatch against {path}')


def build_archives(repo, ref, out_dir, check_path=None):
    commit = resolve_commit(repo, ref)
    modes = read_tree_modes(repo, commit)

    plugin_files = {
        path[len('plugins/struct/'):]
        for path in modes
        if path.startswith('plugins/struct/')
    }
    require(
        plugin_files == EXPECTED_PLUGIN_FILES,
        'Unexpected file set under plugins/struct/',
    )

    required_paths = [
        *MARKETPLACE_ROOT_FILES,
        *(f'plugins/struct/{rel}' for rel in sorted(EXPECTED_PLUGIN_FILES)),
    ]
    for path in required_paths:
        require(modes.get(path) in ('100644', '100755'), f'Expected regular file: {path}')

    blobs = {path: read_blob(repo, commit, path) for path in required_paths}

    versions = set()
    for manifest_rel in (
        '.claude-plugin/plugin.json',
        '.codex-plugin/plugin.json',
        '.cursor-plugin/plugin.json',
    ):
        data = parse_json(blobs[f'plugins/struct/{manifest_rel}'])
        require(data.get('name') == 'struct' and data.get('license') == 'MIT', f'Check {manifest_rel}')
        versions.add(data.get('version'))
    require(len(versions) == 1, 'Mismatched plugin manifest versions')
    (version,) = versions
    require(
        isinstance(version, str) and re.fullmatch(r'[0-9]+\.[0-9]+\.[0-9]+', version) is not None,
        f'Unexpected plugin version: {version!r}',
    )

    require(
        parse_json(blobs['plugins/struct/mcp.json']) == {'mcpServers': {'struct': {'url': EXPECTED_MCP_URL}}},
        'Unexpected plugins/struct/mcp.json',
    )
    require(
        parse_json(blobs['plugins/struct/.mcp.json'])
        == {'mcpServers': {'struct': {'type': 'http', 'url': EXPECTED_MCP_URL}}},
        'Unexpected plugins/struct/.mcp.json',
    )
    require(
        blobs['LICENSE'].startswith(b'MIT License') and blobs['plugins/struct/LICENSE'] == blobs['LICENSE'],
        'MIT LICENSE mismatch',
    )
    for catalog_path in (
        '.agents/plugins/marketplace.json',
        '.claude-plugin/marketplace.json',
        '.cursor-plugin/marketplace.json',
    ):
        catalog = parse_json(blobs[catalog_path])
        require(catalog.get('name') == 'struct-marketplace', f'Unexpected catalog name in {catalog_path}')
        plugins = catalog.get('plugins')
        require(isinstance(plugins, list) and len(plugins) == 1, f'Unexpected catalog plugins in {catalog_path}')
        expected_source = {'source': 'local', 'path': './plugins/struct'} if catalog_path.startswith('.agents/') else './plugins/struct'
        require(
            plugins[0].get('name') == 'struct' and plugins[0].get('source') == expected_source,
            f'Unexpected plugin entry in {catalog_path}',
        )

    codex = parse_json(blobs['plugins/struct/.codex-plugin/plugin.json'])
    portable_plugin = {
        '$schema': 'https://agent-plugins.org/schemas/1.0.0/plugin.schema.json',
        'name': codex['name'],
        'version': codex['version'],
        'description': codex['description'],
        'author': codex['author'],
        'homepage': codex['homepage'],
        'repository': codex['repository'],
        'license': codex['license'],
        'keywords': codex['keywords'],
        'extensions': {
            'com.openai': {
                'interface': codex['interface'],
                'publication': {
                    'countries': [],
                    'release_notes': PORTABLE_RELEASE_NOTES,
                },
            },
        },
    }
    portable_mcp = {
        '$schema': 'https://agent-plugins.org/schemas/1.0.0/mcp.schema.json',
        'mcpServers': {
            'struct': {
                'type': 'streamable-http',
                'url': EXPECTED_MCP_URL,
            },
        },
    }

    single_files = {
        'LICENSE': blobs['plugins/struct/LICENSE'],
        'assets/icon.png': blobs['plugins/struct/assets/icon.png'],
        'assets/icon-dark.png': blobs['plugins/struct/assets/icon-dark.png'],
        'skills/struct-observability/SKILL.md': blobs['plugins/struct/skills/struct-observability/SKILL.md'],
        'plugin.json': encode_json(portable_plugin),
        'mcp.json': encode_json(portable_mcp),
    }
    marketplace_files = {path: blobs[path] for path in required_paths}

    out_dir.mkdir(parents=True, exist_ok=True)
    single_name = f'struct-{version}.zip'
    marketplace_name = f'struct-marketplace-{version}.zip'
    digests = {
        single_name: write_deterministic_zip(out_dir / single_name, single_files),
        marketplace_name: write_deterministic_zip(out_dir / marketplace_name, marketplace_files),
    }

    if check_path is not None:
        verify_checksum_file(check_path, digests)

    return commit, digests


def main(argv=None):
    parser = argparse.ArgumentParser(description='Build reproducible Struct plugin release ZIPs from Git.')
    parser.add_argument('--repo', type=Path, default=Path(__file__).resolve().parents[2], help='Git repository root')
    parser.add_argument('--ref', default='HEAD', help='Git commit or ref to package (default: HEAD)')
    parser.add_argument('--out', type=Path, required=True, help='Output directory for release ZIPs')
    parser.add_argument('--check', type=Path, help='Verify built archives against a SHA-256 checksum file')
    args = parser.parse_args(argv)

    _, digests = build_archives(args.repo, args.ref, args.out, args.check)
    for name, digest in digests.items():
        print(f'{digest}  {name}')


if __name__ == '__main__':
    main(sys.argv[1:])
