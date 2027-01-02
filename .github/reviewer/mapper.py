"""Check engineering pages or map supplied paths using a trusted base snapshot."""

import argparse
import json
import os
import re
import sys
from fnmatch import fnmatchcase
from pathlib import Path
from urllib.parse import unquote

RULE_ID = r"[A-Z][A-Z0-9]*(?:-[A-Z0-9]+)*-[0-9]+"
RULE = re.compile(rf"## ({RULE_ID}) — (\S.*)")
LINK = re.compile(r"\[([^\[\]]+)\]\(([^)]*)\)")
EVIDENCE = "Verified by: "
DOC_ROOTS = {"docs", "external-docs"}
SKIP = {".git", ".venv", "__pycache__", "node_modules", "target"}


def _pages(root):
    """Only read the two page directories. No Git, current checkout or source files."""
    if not root.is_dir():
        raise ValueError(f"Missing repository root: {root}")
    directory = root / "engineering"
    if directory.is_symlink():
        raise ValueError("engineering must not be a symlink")
    for section in ("architecture", "product"):
        folder = directory / section
        if folder.is_symlink():
            raise ValueError(f"engineering/{section} must not be a symlink")
        if not folder.exists():
            continue
        for file in sorted(folder.iterdir()):
            if file.suffix != ".md":
                continue
            page = file.relative_to(root).as_posix()
            if file.is_symlink() or not file.is_file():
                raise ValueError(f"{page}: expected a regular file")
            lines = file.read_text(encoding="utf-8").splitlines()
            if lines[:2] != ["---", "covers:"] or "---" not in lines[2:]:
                raise ValueError(f"{page}:1: expected a --- delimited covers: list")
            end = lines.index("---", 2)
            if end == 2:
                raise ValueError(f"{page}:2: empty covers: list")
            patterns = []
            for number, line in enumerate(lines[2:end], 3):
                entry = re.fullmatch(r"  - ([^\s\\:'\"#\[\]{}]+)", line)
                if not entry or not _relative(entry[1]):
                    raise ValueError(f"{page}:{number}: invalid covers entry {line!r}")
                patterns.append(entry[1])
            yield page, patterns, lines, end


def _relative(path):
    return all(part not in {"", ".", "..", ".git"} for part in path.split("/"))


def _matches(pattern, path):
    """Match whole segments, keeping possible offsets after each ** without backtracking."""
    if pattern.endswith("/**"):
        pattern += "/*"  # A trailing directory glob needs a file below it.
    parts = path.split("/")
    offsets = {0}
    for segment in pattern.split("/"):
        if segment == "**":
            offsets = set(range(min(offsets), len(parts) + 1))
        else:
            offsets = {i + 1 for i in offsets if i < len(parts) and fnmatchcase(parts[i], segment)}
        if not offsets:
            return False
    return len(parts) in offsets


def _aliases(path):
    yield path
    first, sep, rest = path.partition("/")
    if sep and first in DOC_ROOTS:
        other = "docs" if first == "external-docs" else "external-docs"
        yield f"{other}/{rest}"


def map_changes(root: Path, paths: list[str]) -> dict[str, list[str]]:
    """Use the caller's trusted base only. Changed names are data, never files to open."""
    pages = {}
    for page, patterns, lines, end in _pages(root):
        linked = set()
        for number, line in _prose(lines, end + 1):
            try:
                for _, target, evidence in _inline_links(line):
                    name, _ = _resolve(page, target, evidence)
                    if name and not name.startswith("engineering/"):
                        linked.add(name)
            except ValueError as exc:
                raise ValueError(f"{page}:{number}: {exc}") from exc
        pages[page] = patterns, linked
    result = {}
    for path in paths:
        names = tuple(_aliases(path)) if _relative(path) else ()
        result[path] = [
            page
            for page, (patterns, linked) in pages.items()
            if any(name in linked or any(_matches(p, name) for p in patterns) for name in names)
        ]
    return result


def _files(root):
    # Also works with an unpacked source tree. Do not follow links out of the tree.
    for parent, dirs, files in os.walk(root):
        directory = Path(parent)
        dirs[:] = [d for d in dirs if d not in SKIP and not (directory / d).is_symlink()]
        for name in files:
            file = directory / name
            if name != ".git" and not file.is_symlink() and file.is_file():
                yield file.relative_to(root).as_posix()


def _prose(lines, start=0):
    """Keep line numbers while skipping fenced examples and comments."""
    fence = ""
    comment = False
    for number, line in enumerate(lines[start:], start + 1):
        if fence:
            if line.strip().startswith(fence) and not line.strip().strip(fence[0]):
                fence = ""
            continue
        if not comment and (match := re.match(r"^\s*(`{3,}|~{3,})", line)):
            fence = match[1]
            continue
        if comment:
            if "-->" not in line:
                continue
            line = line.partition("-->")[2]
            comment = False
        line = re.sub(r"<!--.*?-->", "", line)
        if "<!--" in line:
            line = line.partition("<!--")[0]
            comment = True
        if line.strip():
            yield number, line.rstrip()
    if fence or comment:
        raise ValueError("unclosed code fence or comment")


SETEXT = re.compile(r"^[ ]{0,3}(?:=+|-+)[ \t]*$")
NON_SETEXT_TEXT = re.compile(r"^[ ]{0,3}(?:#+[ \t]|>|[-*+][ \t]|\d+[.)][ \t]|\|)")


def _anchors(lines):
    anchors = {}
    counts = {}

    def record(heading, rule_id=None):
        title = LINK.sub(r"\1", heading).lower()
        base = re.sub(r"[^\w -]", "", title).replace(" ", "-")
        seen = counts.get(base, 0)
        slug = base if seen == 0 else f"{base}-{seen}"
        while slug in anchors:
            seen += 1
            slug = f"{base}-{seen}"
        counts[base] = seen + 1
        anchors[slug] = rule_id

    start = 0
    if lines and lines[0].strip() == "---" and "---" in lines[1:]:
        start = lines.index("---", 1) + 1

    prev = None
    for number, line in _prose(lines, start):
        if match := re.match(r"^#{1,6}[ \t]+(.+)", line):
            heading = re.sub(r"(?:^|[ \t]+)#+[ \t]*$", "", match[1].strip())
            rule = RULE.fullmatch(re.sub(r"[ \t]+#+[ \t]*$", "", line.rstrip()))
            record(heading, rule[1] if rule else None)
            prev = None
            continue
        if (
            prev is not None
            and number == prev[0] + 1
            and SETEXT.fullmatch(line)
            and not NON_SETEXT_TEXT.match(prev[1])
            and not SETEXT.fullmatch(prev[1])
        ):
            record(prev[1].strip())
            prev = None
            continue
        prev = (number, line)
    return anchors


RUST_RAW_STRING = re.compile(r"[bc]?r(#*)\"")
RUST_CHAR = re.compile(r"'(?:\\(?:x[0-9a-fA-F]{2}|u\{[0-9a-fA-F_]+\}|.)|[^'\\\n])'")


def _strip_non_code(source, path=""):
    """Remove comments and multiline string literals while preserving Rust attributes and JS test titles."""
    rust = path.endswith(".rs")
    out = []
    i, n = 0, len(source)
    while i < n:
        ch = source[i]
        if ch == "/" and i + 1 < n and source[i + 1] == "*":
            i += 2
            out.append(" ")
            depth = 1
            while i < n and depth > 0:
                if rust and source[i : i + 2] == "/*":
                    depth += 1
                    i += 2
                elif source[i : i + 2] == "*/":
                    depth -= 1
                    i += 2
                else:
                    if source[i] == "\n":
                        out.append("\n")
                    i += 1
            continue
        if ch == "/" and i + 1 < n and source[i + 1] == "/":
            i += 2
            while i < n and source[i] != "\n":
                i += 1
            continue
        if rust:
            if ch in "rbc" and (i == 0 or not (source[i - 1].isalnum() or source[i - 1] == "_")):
                raw = RUST_RAW_STRING.match(source, i)
                if raw:
                    close = '"' + "#" * len(raw.group(1))
                    i = raw.end()
                    out.append(" ")
                    while i < n and not source.startswith(close, i):
                        if source[i] == "\n":
                            out.append("\n")
                        i += 1
                    if i < n:
                        i += len(close)
                    continue
            if ch == '"':
                i += 1
                out.append(" ")
                while i < n and source[i] != '"':
                    if source[i] == "\\" and i + 1 < n:
                        if source[i + 1] == "\n":
                            out.append("\n")
                        i += 2
                    else:
                        if source[i] == "\n":
                            out.append("\n")
                        i += 1
                if i < n:
                    i += 1
                continue
            if ch == "'":
                char_lit = RUST_CHAR.match(source, i)
                if char_lit:
                    out.append(char_lit.group(0))
                    i = char_lit.end()
                    continue
            out.append(ch)
            i += 1
            continue
        if ch == "#":
            if not path and source.startswith(("#[", "#!["), i):
                out.append(ch)
                i += 1
                continue
            i += 1
            while i < n and source[i] != "\n":
                i += 1
            continue
        if ch in "\"'" and source[i : i + 3] == ch * 3:
            quote = ch * 3
            i += 3
            out.append(" ")
            while i < n and not source.startswith(quote, i):
                if source[i] == "\\" and i + 1 < n:
                    if source[i + 1] == "\n":
                        out.append("\n")
                    i += 2
                else:
                    if source[i] == "\n":
                        out.append("\n")
                    i += 1
            if i < n:
                i += 3
            continue
        if ch in "\"'":
            j = i + 1
            closed = False
            multiline = False
            while j < n:
                if source[j] == "\\" and j + 1 < n:
                    if source[j + 1] == "\n":
                        multiline = True
                        j += 2
                        continue
                    if source[j + 1] == "\r" and j + 2 < n and source[j + 2] == "\n":
                        multiline = True
                        j += 3
                        continue
                    j += 2
                    continue
                if source[j] in "\r\n":
                    break
                if source[j] == ch:
                    closed = True
                    j += 1
                    break
                j += 1
            if closed:
                if multiline:
                    out.append(" " + "\n" * source[i:j].count("\n"))
                else:
                    out.append(source[i:j])
                i = j
            else:
                out.append(ch)
                i += 1
            continue
        if ch == "`":
            j = i + 1
            multiline = False
            while j < n:
                if source[j] == "\\" and j + 1 < n:
                    if source[j + 1] == "\n":
                        multiline = True
                    j += 2
                    continue
                if source[j] == "\n":
                    multiline = True
                if source[j] == "`":
                    j += 1
                    break
                j += 1
            if multiline:
                out.append(" " + "\n" * source[i:j].count("\n"))
            else:
                out.append(source[i:j])
            i = j
            continue
        out.append(ch)
        i += 1
    return "".join(out)


def _symbol(source, symbol, path=""):
    """Recognize common declarations without importing or running any target code."""
    name = re.escape(symbol)
    return bool(
        re.search(
            rf"""(?mx)^[ \t]*
            (?:\#\[[^\]\n]+\][ \t]*)*
            (?:(?:pub(?:\([^)]*\))?|export|default|public|private|protected|async|unsafe|static|const)\s+)*
            (?:(?:def|fn|function|class|struct|enum|trait|type|interface|mod|const|static|let|var|mut)\s+{name}\b
               |{name}\s*(?:=(?!=)|\([^()]*\)\s*\{{)
               |(?:test|it|describe)(?:\.(?:skipIf|runIf)\([^()]*\))?
                 (?:\.each\([^()]*\))?\(\s*(?P<quote>['"`]){name}(?P=quote))
        """,
            _strip_non_code(source, path),
        )
    )


def _resolve(page, target, evidence):
    """Normalize a relative link without accessing its target."""
    if not target or any(c.isspace() for c in target):
        raise ValueError("expected [text](relative/path#optional-symbol)")
    if not evidence and target.startswith("<") and target.endswith(">"):
        target = target[1:-1]
    if not evidence and target.startswith(("http://", "https://", "mailto:")):
        return None, None
    path, sep, anchor = target.partition("#")
    path, anchor = unquote(path), unquote(anchor)
    if path.startswith("/") or "\\" in path or ":" in path or (sep and not anchor):
        raise ValueError(f"invalid relative link {target!r}")
    parts = page.split("/")[:-1]
    if path:
        for part in path.split("/"):
            if part == "..":
                if not parts:
                    raise ValueError(f"link leaves repository: {target}")
                parts.pop()
            elif part not in {"", "."}:
                parts.append(part)
    return ("/".join(parts) if path else page), anchor


def _link(page, label, target, evidence, files, read):
    if not label.strip():
        raise ValueError("expected a nonempty link label")
    name, anchor = _resolve(page, target, evidence)
    if name is None:
        return
    if name not in files:
        raise ValueError(f"missing file {name} (link {target})")
    markdown = name.endswith((".md", ".mdx"))
    if evidence and (markdown or name.startswith("engineering/")):
        raise ValueError("Verified by must cite a test or source file")
    if markdown and (anchor or re.fullmatch(RULE_ID, label)):
        headings = _anchors(read(name).splitlines())
        if anchor and anchor.lower() not in headings:
            raise ValueError(f"unknown heading or rule {target}")
        if re.fullmatch(RULE_ID, label):
            matched = headings.get(anchor.lower()) == label if anchor else label in headings.values()
            if not matched:
                raise ValueError(f"rule {label} does not match {target}")
    elif anchor and not _symbol(read(name), anchor, name):
        raise ValueError(f"unknown symbol {anchor!r} in {name}")
    if not markdown:
        return name


def _inline_links(line):
    if line.startswith(EVIDENCE):
        citation = line[len(EVIDENCE) :]
        if match := LINK.fullmatch(citation):
            yield match[1], match[2], True
            return
        if not re.fullmatch(r"Gap — (?=.*\w)\S.*", citation):
            raise ValueError("expected Verified by: [text](path) or Verified by: Gap — reason")

    prose = re.sub(r"(`+)[^`]*?\1", "code", line)
    for match in LINK.finditer(prose):
        yield match[1], match[2], False
    if "](" in LINK.sub("", prose):
        raise ValueError("malformed inline link")


def _check_names(names, sources, read):
    for where, name in names:
        if not any(_symbol(read(source), name, source) for source in sources):
            raise ValueError(f"{where}: unknown symbol {name!r} in this rule's linked files")


def named_evidence(lines, start=0):
    """Read the same multiline See paragraphs for validation and review excerpts."""
    continuation = None
    for number, line in _prose(lines, start):
        if line.startswith(("See the test `", "See `")) or number == continuation:
            yield number, re.findall(r"`([^`]+)`", line)
            continuation = number + 1


def _rules(page, lines, end, ids, files, read):
    current = None
    names = []
    sources = []
    references = dict(named_evidence(lines, end))
    body = verified = False
    for number, line in _prose(lines, end + 1):
        where = f"{page}:{number}"
        if re.match(r"^\s*##(?:\s|$)", line) or re.match(rf"^\s*#{{3,6}}\s+{RULE_ID} — ", line):
            match = RULE.fullmatch(line)
            if not match:
                raise ValueError(f"{where}: expected ## RULE-ID — Title")
            if current and not verified:
                raise ValueError(f"{page}: {current} missing Verified by")
            _check_names(names, sources, read)
            names.clear()
            sources.clear()
            current = match[1]
            if current in ids:
                raise ValueError(f"{where}: duplicate {current}, first defined at {ids[current]}")
            ids[current] = where
            body = verified = False
        evidence = line.startswith("Verified by:")
        if evidence:
            if not current or not body:
                raise ValueError(f"{where}: Verified by needs a preceding rule and body")
            if not line.startswith(EVIDENCE):
                raise ValueError(f"{where}: expected a space after Verified by:")
            verified = True
        elif not line.startswith("#"):
            body = True
        if current:
            names.extend((where, name) for name in references.get(number, ()))
        try:
            for label, target, evidence in _inline_links(line):
                source = _link(page, label, target, evidence, files, read)
                if current and source and source not in sources:
                    sources.append(source)
        except ValueError as exc:
            raise ValueError(f"{where}: {exc}") from exc
    _check_names(names, sources, read)
    if not current:
        raise ValueError(f"{page}: missing rule heading")
    if not verified:
        raise ValueError(f"{page}: {current} missing Verified by")


def check(root: Path) -> None:
    """Validate a candidate tree in isolation. Raise ValueError with actionable diagnostics."""
    pages = list(_pages(root))
    if not pages:
        raise ValueError("No engineering pages found")
    files = set(_files(root))
    ids = {}
    errors = []

    def read(name):
        return (root / name).read_text(encoding="utf-8")

    # Only covers patterns follow a guide when the documentation directory moves.
    # Markdown links still have to resolve as written.
    candidates = {alias for name in files for alias in _aliases(name)}
    index = "engineering/README.md"
    if index in files:
        for number, line in _prose(read(index).splitlines()):
            try:
                for label, target, evidence in _inline_links(line):
                    _link(index, label, target, evidence, files, read)
            except ValueError as exc:
                errors.append(f"{index}:{number}: {exc}")

    for page, patterns, lines, end in pages:
        for number, pattern in enumerate(patterns, 3):
            if not any(_matches(pattern, name) for name in candidates):
                errors.append(f"{page}:{number}: covers pattern {pattern!r} matches no file")
        try:
            _rules(page, lines, end, ids, files, read)
        except ValueError as exc:
            errors.append(str(exc))
    if errors:
        raise ValueError("\n".join(errors))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=Path.cwd())
    commands = parser.add_subparsers(dest="command")
    for name in ("check", "map"):
        cmd = commands.add_parser(name)
        cmd.add_argument("--root", type=Path, default=argparse.SUPPRESS)
        if name == "map":
            cmd.add_argument("paths", nargs="*")
    args = parser.parse_args()
    try:
        if args.command == "map":
            print(json.dumps(map_changes(args.root, args.paths), indent=2))
        else:
            check(args.root)
            print("Engineering pages checked.")
    except (ValueError, OSError) as exc:
        print(exc, file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
