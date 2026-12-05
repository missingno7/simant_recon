"""Refresh the port's pins on canonical sources after a reconstruction change.

    python portable/refresh_pins.py            # check and rewrite
    python portable/refresh_pins.py --check    # report only, exit 1 if stale

The port adapts to the reconstruction, never the reverse.  Two port contracts pin
canonical source text so that a change under them is noticed:

* ``portable/semantic-spans.json``: the source hash of every file that owns a
  cross-object data span, and the file/line census of the span's consumers;
* ``evidence/canonical/native-word-intermediates/contracts.json``: the source hash
  of each routine with an instruction-backed 16-bit intermediate.

A refresh is accepted only when the pinned facts themselves are unchanged: every
span keeps the same consumer occurrences per file and owner (only line numbers
and registered spellings may move), and every pinned routine is token-identical
to its actual pinned revision after recorded renames and literal-id expansion.
Owners are found in the current inventory, including split storage modules.
Anything else is a real change to a port contract and is reported, not rewritten.
"""
import collections
import hashlib
import json
import re
import subprocess
import sys
from functools import lru_cache
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'portable'))
sys.path.insert(0, str(ROOT / 'tools'))
from canonical_native_abi import semantic_spans  # noqa: E402
import canonical  # noqa: E402
import csrc  # noqa: E402
from canonical_native_abi.lexical import rename  # noqa: E402
from canonical_native_abi.source_views import top_level_statements  # noqa: E402

SPANS = ROOT / 'portable/semantic-spans.json'
WORDS = ROOT / 'evidence/canonical/native-word-intermediates/contracts.json'


@lru_cache(None)
def pinned_source(path, digest, text_hash=False):
    """Find the actual pinned input, never substitute HEAD for an old review."""
    revisions = subprocess.check_output(['git', 'log', '--format=%H', '--', path],
                                        cwd=ROOT, text=True).split()
    for revision in revisions:
        result = subprocess.run(['git', 'show', revision + ':' + path], cwd=ROOT,
                                capture_output=True)
        data = result.stdout
        normalized = data.replace(b'\r\n', b'\n')
        # Git may store LF while a Windows review hashed its CRLF checkout.
        candidates = [normalized] if text_hash else [data, normalized, normalized.replace(b'\n', b'\r\n')]
        if result.returncode == 0:
            for candidate in candidates:
                if hashlib.sha256(candidate).hexdigest() == digest:
                    return revision, candidate.decode('latin1')
    raise ValueError('pinned source unavailable in git history: ' + path + ' ' + digest)


@lru_cache(None)
def recorded_renames(revision):
    """Follow registered DOS identities, including retired aliases at that address."""
    old = json.loads(subprocess.check_output(['git', 'show', revision + ':layout/symbols.json'], cwd=ROOT))
    current = json.loads((ROOT / 'layout/symbols.json').read_text())
    result = {}
    for section in ('code', 'data'):
        def identity(record):
            return tuple(record.get(k) for k in ('unit', 'seg', 'off') if k != 'unit' or section == 'code')
        targets = collections.defaultdict(list)
        for name, record in current[section].items():
            if not record.get('alias_of'):
                targets[identity(record)].append(name)
        for name, record in old[section].items():
            if name in current[section]:
                continue
            names = targets[identity(record)]
            if len(names) == 1:
                result[name] = names[0]
    return result


def owner_sources(texts, names):
    """Locate definitions in the current inventory; externs are not owners."""
    found = collections.defaultdict(list)
    for path, text in texts.items():
        for lo, hi in top_level_statements(text):
            tokens = [t for t in csrc.tokenize(text[lo:hi]) if t.kind not in {'ws', 'nl', 'cmt', 'pp'}]
            if any(t.text in {'extern', 'typedef'} for t in tokens):
                continue
            end = next((i for i, t in enumerate(tokens) if t.text == '='), len(tokens))
            for name in {t.text for t in tokens[:end]} & names:
                found[name].append(path)
    return found


def sha_file(rel):
    return hashlib.sha256((ROOT / rel).read_bytes()).hexdigest()


def sha_text(rel):
    return hashlib.sha256((ROOT / rel).read_text(encoding='latin1').encode('latin1')).hexdigest()


def expand_literal_ids(text):
    """Preserve the word-site review across descriptive literal substitutions.

    This does not fold expressions or mask operators. Unknown identifiers and
    all nonliteral macros remain significant in canonical.definition_sha.
    """
    constants={n:v for header in (ROOT/'include').glob('*_ids.h')
               for n,v in re.findall(r'^#define\s+(\w+)\s+(-?(?:0[xX][\da-fA-F]+|\d+))\s*$',header.read_text(),re.M)}
    return ''.join(constants.get(t.text,t.text) if t.kind=='id' else t.text for t in csrc.tokenize(text))


def write_like(path, document, raw):
    newline = '\r\n' if '\r\n' in raw else '\n'
    first = raw.split('\n')[1]
    indent = len(first) - len(first.lstrip())
    path.write_text(json.dumps(document, indent=indent) + '\n', encoding='utf-8', newline=newline)


def refresh_spans(check):
    raw = SPANS.read_text(encoding='utf-8')
    document = json.loads(raw)
    program = json.loads((ROOT / 'src/program.json').read_text())
    texts = {m['source']: (ROOT / m['source']).read_text(encoding='latin1')
             for m in program['modules'] if m['lang'] == 'c'}
    changed, problems = [], []
    # Resolve each old spelling from its pinned registry, not a nearest-address guess.
    mappings = {}
    for fact in document['owner_layout'].values():
        if (ROOT / fact['source']).is_file() and sha_text(fact['source']) == fact['source_sha256']:
            continue
        try:
            revision, _ = pinned_source(fact['source'], fact['source_sha256'], True)
            mappings.update(recorded_renames(revision))
        except ValueError as exc:
            problems.append(str(exc))
    # These old canonical definition spellings predate the symbol registry.
    # The span contract already records their zero-offset public-name views.
    symbols = json.loads((ROOT / 'layout/symbols.json').read_text())['data']
    existing = owner_sources(texts, set(document['owner_layout']))
    for alias, fact in document['aliases'].items():
        current_alias = mappings.get(alias, alias)
        if fact['offset'] == 0 and current_alias in symbols and not existing[fact['owner']]:
            mappings[fact['owner']] = current_alias
    # layout/symbols.json: clip_window_handles_initialized history explicitly
    # binds the former TU-local s_584C to the DOS 55B3:584C object (g_584C).
    if 's_584C' in document['owner_layout']:
        mappings['s_584C'] = 'clip_window_handles_initialized'
    definitions = owner_sources(texts, {mappings.get(n, n) for n in document['owner_layout']})
    layout = {}
    for old_name, fact in document['owner_layout'].items():
        name = mappings.get(old_name, old_name)
        paths = definitions[name]
        if len(paths) != 1:
            problems.append(f'owner {name}: expected one definition, found {paths}')
            continue
        path = paths[0]
        if name != old_name or path != fact['source']:
            changed.append(f'owner identity {old_name} -> {name} in {path}')
        fact['source'] = path
        current = sha_text(path)
        if current != fact['source_sha256']:
            fact['source_sha256'] = current
            changed.append('owner source ' + fact['source'])
        layout[name] = fact
    document['owner_layout'] = layout
    aliases = {}
    for name, fact in document['aliases'].items():
        fact['owner'] = mappings.get(fact['owner'], fact['owner'])
        # A retired zero-offset alias is now spelled by its actual owner.
        if mappings.get(name, name) == fact['owner'] and fact['offset'] == 0:
            changed.append('retired span alias ' + name)
        else:
            aliases[name] = fact
    document['aliases'] = aliases
    for span in document['spans']:
        for member in span['members']:
            member['owner'] = mappings.get(member['owner'], member['owner'])
        for consumer in span['consumers']:
            consumer['owner'] = mappings.get(consumer['owner'], consumer['owner'])
        actual = semantic_spans.source_consumers(texts, {m['owner'] for m in span['members']})
        if actual == span['consumers']:
            continue
        key = lambda rows: collections.Counter((c['file'], c['owner']) for c in rows)
        if key(actual) != key(span['consumers']):
            problems.append(f"span {span['id']}: consumer occurrences changed "
                            f"(+{dict(key(actual) - key(span['consumers']))} "
                            f"-{dict(key(span['consumers']) - key(actual))})")
            continue
        span['consumers'] = actual
        changed.append('consumer lines of span ' + span['id'])
    if changed and not problems and not check:
        write_like(SPANS, document, raw)
    return sorted(set(changed)), problems


def refresh_words(check):
    raw = WORDS.read_text(encoding='utf-8')
    document = json.loads(raw)
    changed, problems = [], []
    for routine in document['routines']:
        current = sha_file(routine['source'])
        if current == routine['source_sha256']:
            continue
        now = (ROOT / routine['source']).read_bytes().decode('latin1')
        try:
            revision, committed = pinned_source(routine['source'], routine['source_sha256'])
            mapping = recorded_renames(revision)
            committed = rename(committed, mapping)
            name = mapping.get(routine['function'], routine['function'])
            same = canonical.definition_sha(expand_literal_ids(committed), name) == \
                canonical.definition_sha(expand_literal_ids(now), name)
        except Exception as exc:  # renamed or removed routine: a real contract change
            same = False
            problems.append(f"{routine['id']}: cannot compare {routine['function']}: {exc}")
        if not same:
            problems.append(f"{routine['id']}: definition of {routine['function']} changed; review its sites")
            continue
        routine['source_sha256'] = current
        routine['function'] = name
        for site in routine['sites']:
            site['expression'] = rename(site['expression'], mapping)
        changed.append('word contract ' + routine['id'])
    if changed and not problems and not check:
        write_like(WORDS, document, raw)
    return changed, problems


def main():
    check = '--check' in sys.argv[1:]
    changed, problems = [], []
    for step in (refresh_spans, refresh_words):
        c, p = step(check)
        changed += c
        problems += p
    for line in changed:
        print(('stale: ' if check else 'refreshed: ') + line)
    for line in problems:
        print('CONTRACT CHANGE: ' + line)
    if not changed and not problems:
        print('port pins are current')
    return 1 if problems or (check and changed) else 0


if __name__ == '__main__':
    raise SystemExit(main())
