"""Shared data-only validator for Struct plugin distribution files."""

import json
from pathlib import Path
import re
import subprocess

EXPECTED_MCP_URL = 'https://api.struct.ai/mcp'
PLUGIN_ROOT = 'plugins/struct'
MANIFESTS = (
    '.claude-plugin/plugin.json',
    '.codex-plugin/plugin.json',
    '.cursor-plugin/plugin.json',
)
SKILLS = (
    'struct-setup',
    'struct-debug',
    'struct-query',
    'struct-observability',
)
SKILL_FILES = frozenset(f'skills/{name}/SKILL.md' for name in SKILLS)
REFERENCE_FILES = frozenset({
    'skills/struct-setup/references/workspace-and-auth.md',
    'skills/struct-setup/references/sdks.md',
    'skills/struct-debug/references/observations.md',
    'skills/struct-debug/references/monitors-and-friction.md',
    'skills/struct-query/references/query-language.md',
})
BASE_PLUGIN_FILES = frozenset({
    *MANIFESTS,
    'LICENSE',
    'mcp.json',
    '.mcp.json',
    'assets/icon.png',
    'assets/icon-dark.png',
    'assets/struct.svg',
})
EXPECTED_PLUGIN_FILES = BASE_PLUGIN_FILES | SKILL_FILES | REFERENCE_FILES
LEGACY_0_5_0_SKILLS = ('struct-observability',)
LEGACY_0_5_0_PLUGIN_FILES = BASE_PLUGIN_FILES | frozenset({'skills/struct-observability/SKILL.md'})
CATALOG_PATHS = (
    '.agents/plugins/marketplace.json',
    '.claude-plugin/marketplace.json',
    '.cursor-plugin/marketplace.json',
)
COMMON_MANIFEST_FIELDS = frozenset({
    'name',
    'version',
    'description',
    'author',
    'homepage',
    'repository',
    'license',
    'keywords',
})
EXTRA_MANIFEST_FIELDS = (
    frozenset({'icon', 'privacyPolicyUrl'}),
    frozenset({'skills', 'mcpServers', 'interface'}),
    frozenset({'displayName', 'logo'}),
)
YAML_NON_STRING_RE = re.compile(
    r'~|null|true|false|yes|no|on|off|y|n|[+-]?\.(?:inf|nan)'
    r'|[+-]?(?:0x[0-9a-f_]+|0o[0-7_]+|0b[01_]+|[0-9][0-9_]*)'
    r'|[+-]?(?:[0-9][0-9_]*\.[0-9_]*|\.[0-9_]+)(?:e[+-]?[0-9]+)?'
    r'|[+-]?[0-9][0-9_]*e[+-]?[0-9]+'
    r'|[+-]?[0-9]+(?::[0-5]?[0-9])+(?:\.[0-9]*)?'
    r'|[0-9]{4}-[0-9]{2}-[0-9]{2}(?:[t ][0-9]{2}:[0-9]{2}:[0-9]{2}.*)?',
    re.IGNORECASE,
)


def require(ok, message):
    if not ok:
        raise SystemExit(message)


def unique(pairs):
    require(len(dict(pairs)) == len(pairs), 'Duplicate JSON key')
    return dict(pairs)


def parse_json(raw):
    return json.loads(raw.decode('utf-8'), object_pairs_hook=unique)


def validate_distribution(read_bytes, plugin_files, *, allow_legacy_0_5_0=False):
    actual_files = set(plugin_files)
    if allow_legacy_0_5_0 and actual_files == LEGACY_0_5_0_PLUGIN_FILES:
        expected_files = LEGACY_0_5_0_PLUGIN_FILES
        expected_skills = LEGACY_0_5_0_SKILLS
    else:
        expected_files = EXPECTED_PLUGIN_FILES
        expected_skills = SKILLS
    require(
        actual_files == expected_files,
        'Review the plugin file list before changing the package',
    )
    for rel in sorted(expected_files):
        require(len(read_bytes(f'{PLUGIN_ROOT}/{rel}')) > 0, 'Empty plugin file')

    # New component paths require an explicit review of the supported layout.
    for catalog_path in CATALOG_PATHS:
        catalog = parse_json(read_bytes(catalog_path))
        require(catalog.get('name') == 'struct-marketplace', 'Unexpected marketplace')
        plugins = catalog.get('plugins')
        require(isinstance(plugins, list) and len(plugins) == 1, 'Unexpected plugin source')
        plugin = plugins[0]
        require(isinstance(plugin, dict), 'Check catalog entry fields')
        source = f'./{PLUGIN_ROOT}'
        if catalog_path.startswith('.agents/'):
            require(catalog.keys() == {'name', 'interface', 'plugins'}, 'Check Codex catalog fields')
            require(plugin.keys() == {'name', 'source', 'policy', 'category'}, 'Check catalog entry fields')
            require(
                plugin['policy'] == {'installation': 'AVAILABLE', 'authentication': 'ON_INSTALL'},
                'Check installation policy',
            )
            source = {'source': 'local', 'path': source}
        else:
            require(catalog.keys() == {'name', 'owner', 'metadata', 'plugins'}, 'Check catalog fields')
            require(plugin.keys() == {'name', 'source', 'description'}, 'Check catalog entry fields')
        require(plugin['name'] == 'struct' and plugin['source'] == source, 'Unexpected plugin source')

    manifests = {}
    versions = set()
    for manifest_rel, extra in zip(MANIFESTS, EXTRA_MANIFEST_FIELDS, strict=True):
        data = parse_json(read_bytes(f'{PLUGIN_ROOT}/{manifest_rel}'))
        require(data.get('name') == 'struct' and data.get('license') == 'MIT', 'Check plugin identity')
        require(data.keys() == COMMON_MANIFEST_FIELDS | extra, 'Check manifest fields')
        versions.add(data['version'])
        manifests[manifest_rel] = data
    require(len(versions) == 1, 'Unexpected release version')
    (version,) = versions
    require(
        isinstance(version, str) and re.fullmatch(r'[0-9]+\.[0-9]+\.[0-9]+', version) is not None,
        'Unexpected release version',
    )
    if expected_files == LEGACY_0_5_0_PLUGIN_FILES:
        require(version == '0.5.0', 'Review the plugin file list before changing the package')

    codex = manifests['.codex-plugin/plugin.json']
    require(codex['skills'] == './skills/' and codex['mcpServers'] == './.mcp.json', 'Check Codex paths')
    require(manifests['.claude-plugin/plugin.json']['icon'] == './assets/icon.png', 'Check Claude icon')
    require(manifests['.cursor-plugin/plugin.json']['logo'] == 'assets/struct.svg', 'Check Cursor logo')
    for field in ('logo', 'composerIcon'):
        require(
            isinstance(codex['interface'], dict)
            and codex['interface'].get(field) == './assets/icon.png'
            and codex['interface'].get(field + 'Dark') == './assets/icon-dark.png',
            'Check Codex icons',
        )

    for mcp_rel in ('.mcp.json', 'mcp.json'):
        server = {'url': EXPECTED_MCP_URL}
        if mcp_rel == '.mcp.json':
            server['type'] = 'http'
        require(
            parse_json(read_bytes(f'{PLUGIN_ROOT}/{mcp_rel}')) == {'mcpServers': {'struct': server}},
            'Unexpected MCP configuration',
        )

    for name in expected_skills:
        header, separator, body = read_bytes(f'{PLUGIN_ROOT}/skills/{name}/SKILL.md').decode('utf-8').partition('\n---\n')
        match = re.fullmatch(rf'---\nname: {re.escape(name)}\ndescription: (\S[^\n]*)', header)
        require(separator and body.strip() and match, f'Check skill frontmatter: {name}')
        desc = match.group(1)
        scalar = desc.rstrip(' \t')
        # Validate an unquoted YAML plain string scalar without external dependencies.
        require(
            desc[0] not in '[]{},#&*!|>\'"%@`:'
            and not re.match(r'^[-?](?:\s|$)', desc)
            and not re.search(r':(?:\s|$)|[ \t]#|[\x00-\x1f\x7f]', desc)
            and not YAML_NON_STRING_RE.fullmatch(scalar),
            f'Check skill frontmatter: {name}',
        )
        for ref in re.findall(r'(?:https?://)?[A-Za-z0-9._/-]*references/[A-Za-z0-9._/-]+\.md', body):
            if ref.startswith(('http://', 'https://')):
                continue
            require(
                ref.startswith('references/')
                and '..' not in ref.split('/')
                and f'skills/{name}/{ref}' in expected_files,
                f'Missing skill reference: {name}/{ref}',
            )
        for target in re.findall(r'\[[^\]]+\]\(([^)\s]+)\)', body):
            if target.startswith(('http://', 'https://', 'mailto:', '#')):
                continue
            clean = target.split('#', 1)[0]
            require(
                clean.startswith('references/')
                and '..' not in clean.split('/')
                and f'skills/{name}/{clean}' in expected_files,
                f'Missing skill reference: {name}/{target}',
            )

    notice = read_bytes('LICENSE')
    require(
        notice.startswith(b'MIT License') and read_bytes(f'{PLUGIN_ROOT}/LICENSE') == notice,
        'Include the project MIT notice',
    )
    return version, codex


def validate_git_working_tree(repo_root=Path('.')):
    # Inspect the complete index before reading files. Reject symlinks
    # and submodules, including directory substitutions.
    index = subprocess.check_output(['git', '-C', str(repo_root), 'ls-files', '--stage', '-z'])
    for entry in index.split(b'\0')[:-1]:
        require(entry.startswith((b'100644 ', b'100755 ')), 'Expected regular files')

    plugin_dir = repo_root / PLUGIN_ROOT
    plugin_files = {
        file.relative_to(plugin_dir).as_posix()
        for file in plugin_dir.rglob('*')
        if file.is_file()
    }
    version, _ = validate_distribution(lambda rel: (repo_root / rel).read_bytes(), plugin_files)
    return version


if __name__ == '__main__':
    print('Validated Struct', validate_git_working_tree(), 'for three marketplaces')
