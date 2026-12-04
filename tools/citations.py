"""Re-point source citations in semantic evidence registries after a source change.

    python tools/citations.py REGISTRY.json [...]          # report stale citations
    python tools/citations.py REGISTRY.json [...] --write  # repair the unambiguous ones

A citation is a JSON object with `path`/`file`, `line` and `text`/`anchor`/`declaration`,
or `path` with a list of `anchors` that must occur in the file. It is stale
when its file is gone or its line no longer contains the anchor text. Repair keeps the
anchor text and looks for it, in order: in the same file (nearest occurrence to the old
line); with identifiers renamed since (the `history` of `layout/symbols.json`); in exactly
one other tracked source file (a moved definition); with `--since REV`, to the line
that equals the anchor's REV line after macro expansion, renames and integer
normalization (a literal replaced by a named constant). Anything else is reported and left
for review: the tool never guesses between several files and never edits anchor text
except for a recorded rename. Review pins (`path` + `sha256`) are only reported.
"""
from __future__ import annotations

import argparse
import difflib
import hashlib
import json
import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SOURCES = ('src', 'include')
NL = chr(10)


def tracked_sources():
    out = subprocess.run(['git', 'ls-files', '--cached', '--others', '--exclude-standard', *SOURCES],
                         cwd=ROOT, capture_output=True, text=True, check=True).stdout.split()
    return [p for p in out if p.endswith(('.c', '.h', '.asm', '.inc')) and (ROOT / p).is_file()]


def renames():
    """Old identifier -> current name, from the symbol registry's recorded history."""
    symbols = json.loads((ROOT / 'layout/symbols.json').read_text(encoding='utf-8'))
    result = {}
    for section in ('code', 'data'):
        for name, record in symbols.get(section, {}).items():
            if record.get('alias_of'):
                continue
            for step in record.get('history', []):
                if step.get('was') and step['was'] != name:
                    result[step['was']] = name
    # A spelling that is still a registered name (a view, alias or reused name) is current,
    # whatever an older history step says; never rewrite it.
    current = set(symbols.get('code', {})) | set(symbols.get('data', {}))
    return {old: new for old, new in result.items() if old not in current}


class Sources:
    def __init__(self, since=None):
        self.cache = {}
        self.files = None
        self.history = {}
        self.since = since
        self.old = {}
        self.macros = None

    def at_revision(self, path):
        if path not in self.old:
            data = subprocess.run(['git', 'show', f'{self.since}:{path}'], cwd=ROOT,
                                  capture_output=True).stdout
            self.old[path] = data.decode('utf-8', errors='replace').splitlines() if data else None
        return self.old[path]

    def line_map(self, path):
        """1-based REV line -> current line, for lines a line diff keeps unchanged."""
        if not hasattr(self, 'maps'):
            self.maps = {}
        if path not in self.maps:
            old, new = self.at_revision(path), self.lines(path)
            mapping = {}
            if old is not None and new is not None:
                matcher = difflib.SequenceMatcher(None, old, new, autojunk=False)
                for tag, i1, i2, j1, _ in matcher.get_opcodes():
                    if tag == 'equal':
                        for k in range(i2 - i1):
                            mapping[i1 + k + 1] = j1 + k + 1
            self.maps[path] = mapping
        return self.maps[path]

    def normalized(self, text, renamed):
        """Compare spellings: expand include/*_ids.h macros, apply renames, normalize ints."""
        if self.macros is None:
            self.macros = {}
            for header in sorted((ROOT / 'include').glob('*_ids.h')):
                for name, value in re.findall(r'^#define\s+(\w+)\s+([^/\n]+)',
                                              header.read_text(encoding='utf-8'), re.M):
                    self.macros[name] = value.strip()

        def word(m):
            w = renamed.get(m[0], m[0])
            for _ in range(4):
                w = self.macros.get(w, w)
            return w
        text = re.sub(r'\b[A-Za-z_]\w*\b', word, text)
        text = re.sub(r'\b(0[xX][0-9A-Fa-f]+|\d+)[uUlL]*\b',
                      lambda m: str(int(m[1], 16 if m[1][:2] in ('0x', '0X') else 10)), text)
        text = re.sub(r'\(\s*(-?\d+)\s*\)', r'\1', text)
        return ''.join(text.split())

    def ours(self, path):
        """Was this path ever part of this repository? Registries also cite other
        checkouts (e.g. the Win16 reconstruction); those are never re-pointed here."""
        if path not in self.history:
            out = subprocess.run(['git', 'log', '-1', '--format=%h', '--', path], cwd=ROOT,
                                 capture_output=True, text=True).stdout.strip()
            self.history[path] = bool(out)
        return self.history[path]

    def lines(self, path):
        if path not in self.cache:
            file = ROOT / path
            self.cache[path] = (file.read_text(encoding='utf-8', errors='replace').splitlines()
                                if file.is_file() else None)
        return self.cache[path]

    def everywhere(self, text):
        if self.files is None:
            self.files = tracked_sources()
        return [p for p in self.files if text in NL.join(self.lines(p))]


def keys(obj):
    path = 'path' if 'path' in obj else 'file' if 'file' in obj else None
    text = next((k for k in ('text', 'anchor', 'declaration') if k in obj), None)
    if path and text and isinstance(obj.get('line'), int) and isinstance(obj.get(text), str):
        return path, text
    return None


def at(lines, line, text):
    """Does the (possibly multi-line) anchor text start on 1-based `line`?"""
    span = text.count(NL) + 1
    return (0 < line <= len(lines) and text in NL.join(lines[line - 1:line - 1 + span])
            and (span == 1 or text.split(NL, 1)[0] in lines[line - 1]))


def nearest(lines, text, line):
    hits = [i + 1 for i in range(len(lines)) if at(lines, i + 1, text)]
    return min(hits, key=lambda n: (abs(n - line), n)) if hits else None


def repair(obj, path_key, text_key, sources, renamed):
    path, line, text = obj[path_key], obj['line'], obj[text_key]
    lines = sources.lines(path)
    if lines and sources.since:
        # Exact transport first: a repeated anchor text may also occur at the old line number.
        old = sources.at_revision(path)
        mapped = sources.line_map(path).get(line)
        if old and 0 < line <= len(old) and at(old, line, text) and mapped and at(lines, mapped, text):
            return ('ok', None) if mapped == line else ('moved', {path_key: path, 'line': mapped, text_key: text})
    if lines and at(lines, line, text):
        return 'ok', None
    if lines is None and not sources.ours(path):
        return 'foreign', None
    candidates = [text]
    renamed_text = re.sub(r'\b\w+\b', lambda m: renamed.get(m[0], m[0]), text)
    if renamed_text != text:
        candidates.append(renamed_text)
    for candidate in candidates:
        if lines:
            hit = nearest(lines, candidate, line)
            if hit:
                return 'moved', {path_key: path, 'line': hit, text_key: candidate}
    if lines and sources.since and NL not in text:
        # Respelled since REV (literal -> named constant, rename): the old line must hold the
        # anchor, and exactly one current line, nearest wins among equals, must be equal to it
        # after macro expansion, renames and integer normalization.
        old = sources.at_revision(path)
        if old and 0 < line <= len(old) and text in old[line - 1]:
            target = sources.normalized(old[line - 1], renamed)
            hits = [i + 1 for i, value in enumerate(lines) if sources.normalized(value, renamed) == target]
            if hits:
                hit = min(hits, key=lambda n: (abs(n - line), n))
                return 'respelled', {path_key: path, 'line': hit, text_key: lines[hit - 1].strip()}
    for candidate in candidates:
        files = [p for p in sources.everywhere(candidate) if p != path]
        if len(files) > 1:
            # A definition anchor equals its whole line; declarations elsewhere only contain it.
            exact = [p for p in files if any(line.strip() == candidate.strip() for line in sources.lines(p))]
            if len(exact) == 1:
                lines = sources.lines(exact[0])
                hit = min((i + 1 for i, value in enumerate(lines) if value.strip() == candidate.strip()),
                          key=lambda n: abs(n - line))
                return 'relocated', {path_key: exact[0], 'line': hit, text_key: candidate}
        if len(files) == 1:
            hit = nearest(sources.lines(files[0]), candidate, line)
            return 'relocated', {path_key: files[0], 'line': hit, text_key: candidate}
        if len(files) > 1:
            return 'ambiguous', files
    return 'missing', None


def repair_set(obj, sources, renamed=None):
    """A line-less citation: every anchor must occur somewhere in the file."""
    anchors = [a for a in obj['anchors'] if isinstance(a, str)]
    lines = sources.lines(obj['path'])
    if lines is not None and all(any(a in line for line in lines) for a in anchors):
        return 'ok', None
    if lines is None and not sources.ours(obj['path']):
        return 'foreign', None
    if renamed and lines is not None:
        spelled = [re.sub(r'\b\w+\b', lambda m: renamed.get(m[0], m[0]), a) for a in anchors]
        if spelled != anchors and all(any(a in line for line in lines) for a in spelled):
            return 'relocated', {'path': obj['path'], 'anchors': spelled}
    files = [p for p in sources.everywhere(anchors[0]) if p != obj['path']] if anchors else []
    files = [p for p in files if all(any(a in line for line in sources.lines(p)) for a in anchors)]
    if len(files) > 1:
        exact = [p for p in files if all(any(line.strip() == a.strip() for line in sources.lines(p)) for a in anchors)]
        files = exact if len(exact) == 1 else files
    if len(files) == 1:
        return 'relocated', {'path': files[0]}
    return ('ambiguous', files) if files else ('missing', None)


def block_hash(lines):
    return hashlib.sha256(NL.join(lines).encode('latin1')).hexdigest()


def repair_range(obj, sources, renamed):
    """A line range pinned by the SHA-256 of its lines (latin-1, joined by newlines)."""
    key = 'file' if 'file' in obj else 'path'
    path, first, last = obj[key], obj['first'], obj['last']
    lines = sources.lines(path)
    if lines is None:
        return ('foreign', None) if not sources.ours(path) else ('missing', None)
    span = last - first + 1
    if 1 <= first <= last <= len(lines) and block_hash(lines[first - 1:last]) == obj['sha256']:
        return 'ok', None
    hits = [i + 1 for i in range(len(lines) - span + 1) if block_hash(lines[i:i + span]) == obj['sha256']]
    if hits:
        start = min(hits, key=lambda n: (abs(n - first), n))
        return 'moved', {'first': start, 'last': start + span - 1}
    old = sources.at_revision(path) if sources.since else None
    if old and 1 <= first <= last <= len(old) and block_hash(old[first - 1:last]) == obj['sha256']:
        target = [sources.normalized(line, renamed) for line in old[first - 1:last]]
        hits = [i + 1 for i in range(len(lines) - span + 1)
                if [sources.normalized(line, renamed) for line in lines[i:i + span]] == target]
        if hits:
            start = min(hits, key=lambda n: (abs(n - first), n))
            return 'respelled', {'first': start, 'last': start + span - 1,
                                 'sha256': block_hash(lines[start - 1:start - 1 + span])}
        # Comments inserted inside the range: its code lines must reappear unchanged
        # (after normalization) and consecutively among the current code lines.
        old_code = [sources.normalized(line, renamed) for _, line in code_lines(old[first - 1:last])]
        current = code_lines(lines)
        keys_now = [sources.normalized(line, renamed) for _, line in current]
        size = len(old_code)
        hits = [k for k in range(len(keys_now) - size + 1) if size and keys_now[k:k + size] == old_code]
        if hits:
            k = min(hits, key=lambda h: (abs(current[h][0] + 1 - first), h))
            start, end = current[k][0] + 1, current[k + size - 1][0] + 1
            return 'respelled', {'first': start, 'last': end, 'sha256': block_hash(lines[start - 1:end])}
    return 'missing', None


def code_lines(lines):
    """(index, line) of lines that are not blank, comment-only or inside a block comment."""
    result, inside = [], False
    for index, line in enumerate(lines):
        text = line.strip()
        if inside:
            if '*/' in text:
                inside = False
                rest = text.split('*/', 1)[1].strip()
                if rest:
                    result.append((index, line))
            continue
        if not text or text.startswith('//'):
            continue
        if text.startswith('/*'):
            if '*/' not in text:
                inside = True
            elif text.split('*/', 1)[1].strip():
                result.append((index, line))
            continue
        result.append((index, line))
    return result


def walk(obj, visit):
    if isinstance(obj, dict):
        visit(obj)
        for value in obj.values():
            walk(value, visit)
    elif isinstance(obj, list):
        for value in obj:
            walk(value, visit)


def process(file, write, sources, renamed):
    data = json.loads(file.read_text(encoding='utf-8'))
    counts = {'ok': 0, 'moved': 0, 'respelled': 0, 'relocated': 0, 'ambiguous': 0, 'missing': 0, 'foreign': 0,
              'stale_pins': 0}
    problems = []

    def visit(obj):
        found = keys(obj)
        if found:
            status, change = repair(obj, *found, sources, renamed)
            counts[status] += 1
            if status in ('moved', 'respelled', 'relocated') and write:
                obj.update(change)
            elif status in ('ambiguous', 'missing'):
                problems.append(f'{status}: {obj[found[0]]}:{obj["line"]}: {obj[found[1]]!r}'
                                + (f' in {change}' if change else ''))
        elif (isinstance(obj.get('file', obj.get('path')), str) and isinstance(obj.get('first'), int)
              and isinstance(obj.get('last'), int) and isinstance(obj.get('sha256'), str)):
            status, change = repair_range(obj, sources, renamed)
            counts[status] += 1
            if status in ('moved', 'respelled') and write:
                obj.update(change)
            elif status in ('ambiguous', 'missing'):
                problems.append(f'{status}: {obj.get("file", obj.get("path"))}:{obj["first"]}-{obj["last"]}')
        elif isinstance(obj.get('path'), str) and isinstance(obj.get('anchors'), list):
            status, change = repair_set(obj, sources, renamed)
            counts[status] += 1
            if status == 'relocated' and write:
                obj.update(change)
            elif status in ('ambiguous', 'missing'):
                problems.append(f'{status}: {obj["path"]}: {obj["anchors"]!r}' + (f' in {change}' if change else ''))
        elif set(obj) >= {'path', 'sha256'} and isinstance(obj.get('sha256'), str):
            target = ROOT / obj['path']
            if not target.is_file() or hashlib.sha256(target.read_bytes()).hexdigest() != obj['sha256']:
                counts['stale_pins'] += 1

    walk(data, visit)
    if write and (counts['moved'] or counts['respelled'] or counts['relocated']):
        original = file.read_bytes()
        newline = '\r\n' if b'\r\n' in original[:4096] else '\n'
        indent = 1 if original.lstrip()[:3] == b'{\n ' and original[3:4] != b' ' else 2
        text = json.dumps(data, indent=indent, ensure_ascii=False) + '\n'
        file.write_bytes(text.replace('\n', newline).encode('utf-8'))
    return counts, problems


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument('registries', nargs='+', type=Path)
    parser.add_argument('--write', action='store_true', help='repair unambiguous citations in place')
    parser.add_argument('--since', metavar='REV',
                        help='also carry citations valid at REV across respellings (named constants, renames)')
    parser.add_argument('--map', type=Path, action='append', default=[],
                        help='a rename.py batch whose old->new rows also apply (alias retirements '
                             'remove the alias instead of recording history)')
    args = parser.parse_args(argv)
    sources, renamed = Sources(args.since), renames()
    current = renamed.copy()
    for batch in args.map:
        rows = json.loads(batch.read_text(encoding='utf-8-sig'))
        for row in rows if isinstance(rows, list) else []:
            if isinstance(row, dict) and isinstance(row.get('old'), str) and isinstance(row.get('new'), str):
                current[row['old']] = row['new']
    # Follow chains (a name renamed again by a later batch) to the final spelling.
    for old in list(current):
        seen, new = {old}, current[old]
        while new in current and new not in seen:
            seen.add(new)
            new = current[new]
        current[old] = new
    renamed = current
    failed = False
    for file in args.registries:
        counts, problems = process(file.resolve(), args.write, sources, renamed)
        print(f'{file}: ' + ', '.join(f'{k} {v}' for k, v in counts.items()))
        for problem in problems:
            print('  ' + problem)
        failed |= bool(problems) or (not args.write and (counts['moved'] or counts['respelled'] or counts['relocated']))
    return 1 if failed else 0


if __name__ == '__main__':
    sys.exit(main())
