"""Refresh the port's pins on canonical sources after a reconstruction change.

    python portable/refresh_pins.py            # check and rewrite
    python portable/refresh_pins.py --check    # report only, exit 1 if stale

The port adapts to the reconstruction, never the reverse. Port contracts pin
canonical source text so that a change under them is noticed:

* ``portable/semantic-spans.json``: the source hash of every file that owns a
  cross-object data span, and the file/line census of the span's consumers;
* ``evidence/canonical/native-word-intermediates/contracts.json``: the source hash
  of each routine with an instruction-backed 16-bit intermediate.
* evaluation-order schedules, omitted event caller words, startup stamp residue
  and register-return repairs under ``evidence/canonical/``.
* active IRQ suite source pins and the automatic-storage triage census. A census
  whose reviewed declarations/inventory changed is reported without rewriting it.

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
import importlib.util
from functools import lru_cache
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / 'portable'))
sys.path.insert(0, str(ROOT / 'tools'))
from canonical_native_abi import semantic_spans  # noqa: E402
import canonical  # noqa: E402
import csrc  # noqa: E402
from canonical_native_abi.lexical import rename  # noqa: E402
from canonical_native_abi.source_views import top_level_statements  # noqa: E402

SPANS = ROOT / 'portable/semantic-spans.json'
WORDS = ROOT / 'evidence/canonical/native-word-intermediates/contracts.json'
EVALUATION = ROOT / 'evidence/canonical/native-evaluation-order/contracts.json'
EVENT = ROOT / 'evidence/canonical/event-omitted-word/caller-frames.json'
STAMP = ROOT / 'evidence/canonical/uninitialised-locals/stamp-origin.json'
RETURNS = ROOT / 'evidence/canonical/native-register-returns/contracts.json'
IRQ_WORDS = ROOT / 'evidence/canonical/native-input-irq/normal-words-proof.json'
IRQ_MATRIX = ROOT / 'portable/tests/input_irq/oracle-matrix.json'
AUTOMATICS = ROOT / 'evidence/canonical/uninitialised-locals/census.json'
# Active source-pinned build contracts, also included in build input stability.
CONTRACT_PATHS = (SPANS, WORDS, EVALUATION, EVENT, STAMP, RETURNS)
SUITE_CONTRACT_PATHS = (IRQ_WORDS, IRQ_MATRIX, AUTOMATICS)
OUT = ROOT / 'build/current/tests/port-pins'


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
    raw = SPANS.read_bytes().decode('utf-8')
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
        if name != old_name and fact.get('extent_evidence', '').startswith('canonical declaration: '):
            fact['extent_evidence'] = rename(fact['extent_evidence'], {old_name: name})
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
    raw = WORDS.read_bytes().decode('utf-8')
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


def source_tokens(text):
    # Keep directives (including includes), literals and operators significant.
    # Unlike definition_sha this also protects callers and declaration order.
    return [t.text.strip() if t.kind == 'pp' else t.text for t in csrc.tokenize(text)
            if t.kind not in {'ws', 'nl', 'cmt'}]


def asm_tokens(text, mapping):
    """Keep MASM statement boundaries/literals; discard only whitespace/comments."""
    pattern = r"'[^']*'|\"[^\"]*\"|;[^\r\n]*|[A-Za-z_@$?][\w@$?]*|\d[\w]*|[^\s]"
    mapping = {**mapping, **{'_' + a: '_' + b for a, b in mapping.items()}}
    return [tuple(mapping.get(t, t) for t in re.findall(pattern, line) if not t.startswith(';'))
            for line in text.splitlines() if re.sub(r';.*', '', line).strip()]


def prove_sources(rows, field='source_sha256'):
    """Compare each actual pinned revision, never the current HEAD as a proxy."""
    mappings, changed = {}, []
    for row in rows:
        path, digest = row['source'], row[field]
        if sha_file(path) == digest:
            continue
        revision, old = pinned_source(path, digest)
        mapping = recorded_renames(revision)
        now = (ROOT / path).read_bytes().decode('latin1')
        same = (asm_tokens(old, mapping) == asm_tokens(now, {}) if path.endswith('.asm') else
                source_tokens(rename(old, mapping)) == source_tokens(now))
        if not same:
            raise ValueError('source tokens changed; review contract: ' + path)
        mappings.update(mapping)
        changed.append(path)
    return mappings, sorted(set(changed))


def rename_evidence(value, mapping, key=None):
    """Transport registered C and OMF spellings, leaving prose/literals alone."""
    if isinstance(value, dict):
        return {mapping.get(k, k): rename_evidence(v, mapping, k) for k, v in value.items()}
    if isinstance(value, list):
        return [rename_evidence(v, mapping, key) for v in value]
    if isinstance(value, str) and key == 'target':
        return {**mapping, **{'_' + a: '_' + b for a, b in mapping.items()}}.get(value, value)
    if isinstance(value, str) and key == 'asm':
        names = {**mapping, **{'_' + a: '_' + b for a, b in mapping.items()}}
        return re.sub(r"'[^']*'|\"[^\"]*\"|[A-Za-z_@$?][\w@$?]*",
                      lambda m: names.get(m[0], m[0]), value)
    if isinstance(value, str) and key in {'function', 'expression', 'events', 'effects'}:
        return rename(value, {**mapping, **{'_' + a: '_' + b for a, b in mapping.items()}})
    return value


def evidence_pin(path, consumer, constant):
    text = consumer.read_bytes().decode('utf-8')
    pattern = r"(" + re.escape(constant) + r"\s*=\s*['\"])([0-9a-f]{64})(['\"])"
    match = re.search(pattern, text)
    if not match or match[2] != hashlib.sha256(path.read_bytes()).hexdigest():
        raise ValueError('evidence digest changed; review contract: ' + str(path))
    return text, pattern


def publish_evidence(path, document, raw, consumer=None, constant=None):
    if consumer:
        text, pattern = evidence_pin(path, consumer, constant)
    write_like(path, document, raw)
    if consumer:
        digest = hashlib.sha256(path.read_bytes()).hexdigest()
        consumer.write_bytes(re.sub(pattern, lambda m: m[1] + digest + m[3], text).encode('utf-8'))


def refresh_evaluation(check):
    raw = EVALUATION.read_bytes().decode('utf-8'); document = json.loads(raw)
    try:
        mapping, changed = prove_sources(document['modules'] + document['regions'])
        if not changed: return [], []
        if not check:
            from portable.tests.evaluation_order.census import refresh_contract
            document = rename_evidence(document, mapping)
            out = OUT / 'evaluation-order'; out.mkdir(parents=True, exist_ok=True)
            receipt = refresh_contract(document, out)
            (out / 'refresh.json').write_text(json.dumps(receipt, indent=2) + '\n')
            write_like(EVALUATION, document, raw)
        return ['evaluation-order ' + p for p in changed], []
    except Exception as exc:
        return [], ['evaluation-order: ' + str(exc)]


def refresh_event(check):
    raw = EVENT.read_bytes().decode('utf-8'); document = json.loads(raw)
    consumer = ROOT / 'portable/canonical_native_abi/m1b73_event_source.py'
    try:
        evidence_pin(EVENT, consumer, 'CONTRACT_SHA256')
        mapping, changed = prove_sources(document['modules'])
        if not changed: return [], []
        if not check:
            spec = importlib.util.spec_from_file_location('event_caller_frames', EVENT.with_name('caller_frames.py'))
            collector = importlib.util.module_from_spec(spec); spec.loader.exec_module(collector)
            fresh = collector.collect(OUT / 'event-frames')
            before = rename_evidence(document, mapping)
            # /Zi line/symbol records may change; every function's strict proof,
            # instruction, ordered fixup and caller-site fact must remain equal.
            for old, new in zip(before['modules'], fresh['modules']):
                for field in ('source_sha256', 'object_sha256'):
                    old[field] = new[field]
            if before != fresh:
                raise ValueError('recompiled caller-frame evidence changed')
            publish_evidence(EVENT, fresh, raw, consumer, 'CONTRACT_SHA256')
        return ['event caller-frame ' + p for p in changed], []
    except Exception as exc:
        return [], ['event caller-frame: ' + str(exc)]


def refresh_stamp(check):
    raw = STAMP.read_bytes().decode('utf-8'); document = json.loads(raw)
    consumer = ROOT / 'portable/canonical_native_abi/uninitialised_locals.py'
    try:
        evidence_pin(STAMP, consumer, 'STAMP_CONTRACT_SHA256')
        _, changed = prove_sources([document])
        if changed and not check:
            document['source_sha256'] = sha_file(document['source'])
            publish_evidence(STAMP, document, raw, consumer, 'STAMP_CONTRACT_SHA256')
        return ['startup residue ' + p for p in changed], []
    except Exception as exc:
        return [], ['startup residue: ' + str(exc)]


def refresh_returns(check):
    raw = RETURNS.read_bytes().decode('utf-8'); document = json.loads(raw)
    try:
        mapping, changed = prove_sources(document['repairs'], 'canonical_source_sha256')
        if changed and not check:
            for row in document['repairs']:
                row['canonical_source_sha256'] = sha_file(row['source'])
                row['function'] = mapping.get(row['function'], row['function'])
                for field in ('native_before', 'native_after'):
                    row[field] = rename(row[field], mapping)
            write_like(RETURNS, document, raw)
        return ['register-return ' + p for p in changed], []
    except Exception as exc:
        return [], ['register-return: ' + str(exc)]


def refresh_irq(check):
    changed, problems = [], []
    for path in (IRQ_WORDS, IRQ_MATRIX):
        raw = path.read_bytes().decode('utf-8'); document = json.loads(raw)
        rows = ([dict(source=s, source_sha256=h) for s, h in document['source_pins'].items()]
                if path == IRQ_WORDS else [document])
        try:
            _, stale = prove_sources(rows)
            if stale and not check:
                out = OUT / 'input-irq'; out.mkdir(parents=True, exist_ok=True)
                if path == IRQ_WORDS:
                    from portable.tests.input_irq.normal_words import check as verify
                    document['source_pins'] = {r['source']: sha_file(r['source']) for r in rows}
                    receipt = verify(proof=document)
                else:
                    import modules, compiler
                    compiler.WORK = out / 'compiler'
                    manifest = modules.load_manifest()
                    unit = next(r for r in manifest['modules'].values() if r['source'] == document['source'])
                    receipt = modules.verify_module((ROOT/document['source']).read_text(), unit,
                                                    unit['claims'], man=manifest)
                    if not receipt['exact']:
                        raise ValueError('input matrix assembly no longer exact')
                    # Preserve every original observation/CSV byte pin.
                    document['source_sha256'] = sha_file(document['source'])
                (out/(path.stem + '-refresh.json')).write_text(json.dumps(receipt, indent=2)+'\n')
                write_like(path, document, raw)
            changed += ['input IRQ ' + p for p in stale]
        except Exception as exc:
            problems.append(path.name + ': ' + str(exc))
    return changed, problems


def check_automatic_census(check):
    """A historical triage baseline is never regenerated over changed code."""
    document = json.loads(AUTOMATICS.read_text())
    current = {m['source'] for m in json.loads((ROOT/'src/program.json').read_text())['modules'] if m['lang']=='c'}
    reviewed = {r['source'] for r in document['units']}
    problems = []
    if current != reviewed:
        problems.append(f'automatic-storage census inventory changed: {len(reviewed)} reviewed / {len(current)} current C TUs; reproduce and review census')
    stale = [r for r in document['units'] if not (ROOT/r['source']).is_file()
             or sha_file(r['source']) != r['source_sha256']]
    if not stale:
        return [], problems
    try:
        prove_sources(stale)
    except Exception as exc:
        return [], problems + ['automatic-storage census: ' + str(exc)]
    # Even identical source needs the original dataflow census to transport
    # declaration/site coordinates. Do not copy current hashes over old triage.
    return [], problems + ['automatic-storage census stale; reproduce portable/tests/uninitialised_locals/census.py before refreshing']


def main():
    global OUT
    import argparse
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--check', action='store_true')
    parser.add_argument('--out', type=Path, default=OUT, help='Recompiled contract proof/scratch directory')
    args = parser.parse_args()
    OUT = args.out.resolve()
    check = args.check
    changed, problems = [], []
    for step in (refresh_spans, refresh_words, refresh_evaluation, refresh_event, refresh_stamp,
                 refresh_returns, refresh_irq, check_automatic_census):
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
