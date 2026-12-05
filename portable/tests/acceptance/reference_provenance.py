"""Prove receipt continuity without modifying any retained reference pin."""
import hashlib
import json
import re
import subprocess
from functools import lru_cache
from threading import Lock
from .state_schema import ROOT, sha

_archive_lock = Lock()


@lru_cache(None)
def historical_constants(revision):
    paths = subprocess.check_output(['git', 'ls-tree', '-r', '--name-only', revision, 'include'],
                                    cwd=ROOT, text=True).splitlines()
    constants, pins = {}, {}
    for path in paths:
        if not path.endswith('_ids.h'):
            continue
        raw = subprocess.check_output(['git', 'show', revision + ':' + path], cwd=ROOT)
        pins[path] = hashlib.sha256(raw).hexdigest()
        constants.update(re.findall(r'^#define\s+(\w+)\s+(-?(?:0[xX][\da-fA-F]+|\d+))\s*$',
                                    raw.decode('latin1'), re.M))
    return constants, pins


@lru_cache(None)
def source_continuity(path, old_sha, new_sha):
    from portable.refresh_pins import pinned_source, recorded_renames, expand_literal_ids, rename, csrc
    revision, old = pinned_source(path, old_sha)
    current = (ROOT / path).read_bytes().decode('latin1')
    if sha(ROOT / path) != new_sha:
        raise ValueError('Source changed during receipt validation')
    mapping = dict(recorded_renames(revision))
    # Older source used contribution-relative g_XXXX spellings for two
    # globals which already had public DOS addresses. Bind them through the
    # original module placement, not a textual similarity substitution.
    manifest = json.loads(subprocess.check_output(['git', 'show', revision + ':layout/manifest.json'], cwd=ROOT))
    modules = json.loads((ROOT / 'src/program.json').read_text())['modules']
    module = next(m for m in modules if m['source'] == path)
    placement = manifest['modules'][module['key']]['placements'].get('_DATA')
    anchors = []
    symbols = json.loads((ROOT / 'layout/symbols.json').read_text())['data']
    if placement:
        for token in set(re.findall(r'\bg_([0-9A-Fa-f]{4})\b', old)):
            if re.search(r'\bg_' + token + r'\b', current):
                continue
            offset = int(token, 16)
            choices = [n for n, s in symbols.items() if not s.get('alias_of') and
                       (s['seg'], s['off']) == (placement['seg'], offset)]
            if placement['off'] <= offset < placement['off'] + placement['size'] and len(choices) == 1:
                name = 'g_' + token
                mapping[name] = choices[0]
                anchors.append(dict(old=name, current=choices[0], segment=placement['seg'], offset=offset,
                                    module=module['key'], evidence='original _DATA placement and layout/symbols.json'))
    constants, header_pins = historical_constants(revision)
    renamed = rename(old, mapping)
    normalized = ''.join(constants.get(t.text, t.text) if t.kind == 'id' else t.text
                         for t in csrc.tokenize(renamed))
    now = expand_literal_ids(current)
    # These three prototype repairs are already part of canonical declaration
    # unification. They change no observed function definition, initializer or
    # ID use. Keep the exact changes visible rather than ignoring declarations.
    repairs = {
        'src/graphics/anim.c': [('extern Handle far res_load_with_alloc_type(int, int, int);',
                               'extern char far * far res_load_with_alloc_type(int, int, int);')],
        'src/ui/view_dialog_helpers.c': [('extern void far DoEvent(void);', 'extern int far DoEvent(void);'),
            ('extern void _fastcall win_redraw_rect(struct Rect far *rect);',
             'extern void _fastcall win_redraw_rect(char far * rect);')]}
    declaration_changes = []
    for before, after in repairs.get(path, []):
        if before in normalized and after in now:
            if normalized.count(before) != 1 or now.count(after) != 1:
                raise ValueError('Ambiguous historical declaration repair')
            normalized = normalized.replace(before, after)
            declaration_changes.append(dict(recorded=before, current=after,
                evidence='evidence/semantic/declarations/',
                scope='Prototype only; all complete function definitions and remaining source tokens compare unchanged.'))
    def directives(text):
        return [t.text.strip() for t in csrc.tokenize(text) if t.kind == 'pp' and
                not re.fullmatch(r'#\s*include\s+"\w+_ids\.h"', t.text.strip())]
    def tokens(text):
        return [t.text for t in csrc.tokenize(text) if t.kind not in {'ws', 'nl', 'cmt', 'pp'}]
    if directives(normalized) != directives(now) or tokens(normalized) != tokens(now):
        raise ValueError('Observer source content changed: ' + path)
    digest = hashlib.sha256(json.dumps(tokens(now), separators=(',', ':')).encode()).hexdigest()
    return dict(kind='source-receipt', path=path, old_sha256=old_sha, current_sha256=new_sha,
                pinned_revision=revision, proof='Complete ordered source token equality after DOS-registered renames, literal ID expansion and the listed prototype repairs; all function definitions unchanged; other directives equal.',
                token_sha256=digest, token_count=len(tokens(now)), local_address_anchors=anchors,
                declaration_changes=declaration_changes,
                historical_literal_headers=header_pins,
                renames={a: b for a, b in mapping.items() if re.search(r'\b' + re.escape(a) + r'\b', old)})


def validate_rule(name, recorded, current):
    if recorded == current:
        return []
    if name != 'animation_identity_rule' or not isinstance(recorded, dict):
        raise ValueError('Missing/changed ideal-v1 observer rule: ' + name)
    old, new = dict(recorded), dict(current)
    sources = old.pop('sources', None); live = new.pop('sources', None)
    if old != new or sources is None or sources.keys() != live.keys():
        raise ValueError('Changed observer rule beyond source provenance: ' + name)
    return [source_continuity(p, sources[p], live[p]) for p in sources if sources[p] != live[p]]


def archived_build(pin, executable_sha256):
    """An archived report is the identical recorded input, never today's build."""
    archive = ROOT / 'build/reference/provenance' / pin['sha256'] / 'build-report.json'
    if not archive.is_file() or sha(archive) != pin['sha256']:
        raise ValueError('Missing/changed archived canonical build provenance: ' + str(archive))
    report = json.loads(archive.read_text())
    if report['link']['candidate_executable']['sha256'] != executable_sha256:
        raise ValueError('Archived report belongs to a different DOS executable')
    return dict(kind='archived-build-input', recorded_path=pin['path'], resolved_path=archive.relative_to(ROOT).as_posix(),
                old_sha256=pin['sha256'], resolved_sha256=sha(archive),
                current_path_sha256=sha(ROOT / pin['path']) if (ROOT / pin['path']).is_file() else None,
                executable_sha256=executable_sha256, proof='Byte-identical recorded report; candidate executable identity agrees with reference.')


def archive_build(pin, executable_sha256):
    """Preserve a new capture's exact report, executable and MAP before retirement."""
    report_path = ROOT / pin['path']
    raw = report_path.read_bytes()
    if hashlib.sha256(raw).hexdigest() != pin['sha256']:
        raise ValueError('Capture build report changed before archival')
    report = json.loads(raw)
    candidate = report['link']['candidate_executable']
    if candidate['sha256'] != executable_sha256:
        raise ValueError('Capture report belongs to a different DOS executable')
    payloads = {'build-report.json': raw}
    for name, source in (('SOURCE.EXE', candidate), ('SOURCE.MAP', report['link']['vectors']['map'])):
        data = (ROOT / source['path']).read_bytes()
        if hashlib.sha256(data).hexdigest() != source['sha256']:
            raise ValueError('Capture playback input changed before archival: ' + name)
        payloads[name] = data
    archive = ROOT / 'build/reference/provenance' / pin['sha256']
    # Recorder lanes share this directory. Validate the complete batch before
    # writing; never overwrite a damaged archive.
    with _archive_lock:
        for name, data in payloads.items():
            destination = archive / name
            if destination.exists() and destination.read_bytes() != data:
                raise ValueError('Changed existing playback archive: ' + str(destination))
        archive.mkdir(parents=True, exist_ok=True)
        for name, data in payloads.items():
            destination = archive / name
            if not destination.exists():
                with destination.open('xb') as output:
                    output.write(data)
    return archived_build(pin, executable_sha256)


def playback_image(pin, executable_sha256):
    """Resolve the recorded executable AND its address map by existing pins."""
    report_path = ROOT / pin['path']
    migrations = []
    if not report_path.is_file() or sha(report_path) != pin['sha256']:
        receipt = archived_build(pin, executable_sha256)
        migrations.append(receipt)
        report_path = ROOT / receipt['resolved_path']
    report = json.loads(report_path.read_text())
    candidate = report['link']['candidate_executable']
    map_pin = report['link']['vectors']['map']
    if candidate['sha256'] != executable_sha256:
        raise ValueError('Playback report/executable identity differs')
    executable = ROOT / candidate['path']
    address_map = ROOT / map_pin['path']
    if not executable.is_file() or sha(executable) != executable_sha256 or not address_map.is_file() or sha(address_map) != map_pin['sha256']:
        executable = ROOT/'build/reference/provenance'/pin['sha256']/'SOURCE.EXE'
        address_map = executable.with_name('SOURCE.MAP')
        for path, digest in ((executable, executable_sha256), (address_map, map_pin['sha256'])):
            if not path.is_file() or sha(path) != digest:
                raise ValueError('Missing/changed archived playback input: ' + str(path))
        migrations.append(dict(kind='archived-playback-image',
            recorded_executable=candidate['path'], resolved_executable=executable.relative_to(ROOT).as_posix(),
            old_executable_sha256=executable_sha256, resolved_executable_sha256=sha(executable),
            recorded_map=map_pin['path'], resolved_map=address_map.relative_to(ROOT).as_posix(),
            old_map_sha256=map_pin['sha256'], resolved_map_sha256=sha(address_map),
            proof='Byte-identical recorded executable and address map; pins come from the immutable recorded build report.'))
    return executable, migrations


def playback_names(pin, addresses):
    """Carry MAP names through registered DOS identities, keeping MAP values."""
    from portable.refresh_pins import pinned_source, recorded_renames
    path = ROOT / pin['path']
    if not path.is_file() or sha(path) != pin['sha256']:
        path = ROOT/'build/reference/provenance'/pin['sha256']/'build-report.json'
    if sha(path) != pin['sha256']:
        raise ValueError('Changed MAP-name provenance report')
    report = json.loads(path.read_text())
    program_pin = next(p for p in report['inputs'] if p['path'] == 'src/program.json')
    revision, _ = pinned_source(program_pin['path'], program_pin['sha256'])
    result, changes = dict(addresses), []
    for old, new in recorded_renames(revision).items():
        if old not in addresses:
            continue
        if new in result and result[new] != addresses[old]:
            raise ValueError('Conflicting recorded MAP name migration: ' + new)
        if new not in result:
            result[new] = addresses[old]
            changes.append(dict(recorded_name=old, current_name=new, map_address=addresses[old]))
    return result, dict(kind='map-names', pinned_program_sha256=program_pin['sha256'],
        pinned_revision=revision, changes=changes,
        proof='Old and current registered DOS unit/segment/offset identities agree; address values come only from the hash-pinned historical MAP.')
