# Reviewing release downloads

Marketplace installs from GitHub use the Git tree directly. Each downloadable release
has two separately packaged files. The single-plugin archive contains the skill,
MCP connection configuration, icons and license. The marketplace archive includes client catalogs.
Its README describes installation from an extracted directory.

Before publishing a release, have a second maintainer review the versioned
checksum file in a pull request. That reviewer should independently inspect the
archive contents, compare them to the proposed source revision, confirm the MCP
files point to the same hosted Struct endpoint and install both packages in clean profiles. A filename or a matching
version alone does not establish which bytes were reviewed.

For Struct 0.5.0 the reviewed source is commit
`cae74e772ac31fec91b93788e3769407042b81ce`. From a directory holding both ZIPs,
run this command with the checksum file from the approved default branch.

```sh
sha256sum --check /path/to/agent-skills/.github/releases/struct-v0.5.0.sha256
```

An authorized publisher should create a draft at the reviewed source commit,
attach the verified files, check the draft, then publish with immutable releases
enabled. Download both public files and run the same check before linking them
from documentation. Stop on a mismatch. Report concerns privately using the
[security policy](../../SECURITY.md). Use a new version for changed assets.
