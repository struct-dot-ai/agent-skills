"""Build reproducible Struct plugin release ZIPs from a Git commit."""

import argparse
import hashlib
import importlib.util
import io
import json
from pathlib import Path
import re
import subprocess
import sys
from zipfile import ZIP_DEFLATED, ZipFile, ZipInfo

CONTRACT_PATH = Path(__file__).resolve().parents[1] / 'distribution_contract.py'
MARKETPLACE_ROOT_FILES = (
    'README.md',
    'LICENSE',
)
OMITTED_README_LINKS = (
    'python/v3/struct-python-check.py',
)
PORTABLE_RELEASE_NOTES = (
    'Install struct@struct-marketplace for dynamic observability with three task-specific skills '
    '(struct-setup, struct-debug, and struct-query) plus the deprecated struct-observability '
    'compatibility pointer. Includes Struct Cloud MCP config, plan guidance, and an MIT license.'
)
MARKDOWN_LINK_RE = re.compile(r'\[[^\]]+\]\(([^)\s]+)\)')


def load_contract():
    spec = importlib.util.spec_from_file_location('distribution_contract', CONTRACT_PATH)
    if spec is None or spec.loader is None:
        raise SystemExit(f'Could not load {CONTRACT_PATH}')
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


CONTRACT = load_contract()
require = CONTRACT.require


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


def rewrite_archive_readme(raw_readme, commit, repo_url, archived_paths):
    text = raw_readme.decode('utf-8')
    base_url = repo_url.rstrip('/')
    for rel in OMITTED_README_LINKS:
        text = text.replace(f']({rel})', f']({base_url}/blob/{commit}/{rel})')

    archived = set(archived_paths)
    archived_dirs = set()
    for path in archived:
        parts = path.split('/')
        for i in range(1, len(parts)):
            archived_dirs.add('/'.join(parts[:i]))

    for target in MARKDOWN_LINK_RE.findall(text):
        if target.startswith(('http://', 'https://', 'mailto:', '#')):
            continue
        clean = target.split('#', 1)[0].rstrip('/')
        require(
            clean in archived or clean in archived_dirs,
            f'Broken relative link in archive README.md: {target}',
        )
    return text.encode('utf-8')


def build_deterministic_zip(files):
    buf = io.BytesIO()
    with ZipFile(buf, 'w') as zf:
        for name, data in sorted(files.items()):
            info = ZipInfo(name, date_time=(1980, 1, 1, 0, 0, 0))
            info.create_system = 3
            info.external_attr = 0o100644 << 16
            zf.writestr(info, data, compress_type=ZIP_DEFLATED, compresslevel=6)
    payload = buf.getvalue()
    return payload, hashlib.sha256(payload).hexdigest()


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

    plugin_prefix = f'{CONTRACT.PLUGIN_ROOT}/'
    plugin_files = {
        path[len(plugin_prefix):]
        for path in modes
        if path.startswith(plugin_prefix)
    }

    for path in (*MARKETPLACE_ROOT_FILES, *CONTRACT.CATALOG_PATHS):
        if path in modes:
            require(modes[path] in ('100644', '100755'), f'Expected regular file: {path}')
    for rel in plugin_files:
        full = f'{plugin_prefix}{rel}'
        require(modes[full] in ('100644', '100755'), f'Expected regular file: {full}')

    blob_cache = {}

    def get_blob(path):
        if path not in blob_cache:
            require(modes.get(path) in ('100644', '100755'), f'Expected regular file: {path}')
            blob_cache[path] = read_blob(repo, commit, path)
        return blob_cache[path]

    version, codex = CONTRACT.validate_distribution(get_blob, plugin_files)
    required_paths = [
        *MARKETPLACE_ROOT_FILES,
        *CONTRACT.CATALOG_PATHS,
        *(f'{plugin_prefix}{rel}' for rel in sorted(plugin_files)),
    ]

    # Read remaining marketplace root files (e.g. README.md) and validate links
    # before touching out_dir so invalid inputs exit nonzero with zero ZIP output.
    for path in required_paths:
        get_blob(path)

    archive_readme = rewrite_archive_readme(
        blob_cache['README.md'],
        commit,
        codex['repository'],
        required_paths,
    )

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
                'url': CONTRACT.EXPECTED_MCP_URL,
            },
        },
    }

    single_files = {
        'LICENSE': blob_cache[f'{plugin_prefix}LICENSE'],
        'assets/icon.png': blob_cache[f'{plugin_prefix}assets/icon.png'],
        'assets/icon-dark.png': blob_cache[f'{plugin_prefix}assets/icon-dark.png'],
        'plugin.json': encode_json(portable_plugin),
        'mcp.json': encode_json(portable_mcp),
        **{
            rel: blob_cache[f'{plugin_prefix}{rel}']
            for rel in sorted(plugin_files)
            if rel.startswith('skills/')
        },
    }
    marketplace_files = {path: blob_cache[path] for path in required_paths}
    marketplace_files['README.md'] = archive_readme

    single_name = f'struct-{version}.zip'
    marketplace_name = f'struct-marketplace-{version}.zip'
    single_bytes, single_digest = build_deterministic_zip(single_files)
    marketplace_bytes, marketplace_digest = build_deterministic_zip(marketplace_files)
    archives = (
        (single_name, single_bytes),
        (marketplace_name, marketplace_bytes),
    )
    digests = {
        single_name: single_digest,
        marketplace_name: marketplace_digest,
    }

    if check_path is not None:
        verify_checksum_file(check_path, digests)

    # Preflight the output directory and every destination before writing any bytes.
    require(not out_dir.is_symlink(), f'Refusing to write into symlink directory: {out_dir}')
    require(not out_dir.exists() or out_dir.is_dir(), f'Expected output directory: {out_dir}')
    for name, _ in archives:
        dest = out_dir / name
        require(not dest.is_symlink(), f'Refusing to write through symlink: {dest}')
        require(not dest.exists() or dest.is_file(), f'Expected regular output file: {dest}')

    out_dir.mkdir(parents=True, exist_ok=True)
    for name, payload in archives:
        (out_dir / name).write_bytes(payload)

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
