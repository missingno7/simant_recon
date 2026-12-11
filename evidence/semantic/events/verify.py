"""Bounded event contracts executed in the hash-pinned original DOS image.

No compiled candidate, original-code patch, desktop or external interrupt source.
Service callbacks below are explicit boundaries, not claims about a live IRQ race.
"""
from functools import lru_cache
import hashlib
import json
from pathlib import Path
import struct
import sys
from types import SimpleNamespace

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / 'tools'))
import behavior as b

HERE = Path(__file__).resolve().parent
REENTRY = b.match.DGROUP_SEG * 16 + 0x2D3A  # S19:384C:000D,0019
PENDING = b.match.DGROUP_SEG * 16 + 0x8CEC  # root:218D:02E5,03DF,0401
DEST = 0x81000
W = b.words


def machine(entry):
    image = b.exe.load()
    assert image.sha256 == registry()['oracle_sha256']
    return b.Machine(SimpleNamespace(function=b.functions.get(entry), vectors={
        b.exe.MANAGER_SEG * 16 + v.offset: v for v in image.vectors}))


@lru_cache(None)
def registry():
    return json.loads((HERE / 'queue.json').read_text(encoding='utf-8'))


def check_registry():
    doc = registry()
    assert doc['schema'] == 'simant-events-v1'
    categories = {'essential_behavior', 'presentation', 'serialization',
                  'historical_artifact', 'original_bug', 'irrelevant', 'unresolved'}
    ids = set()
    for row in doc['records']:
        assert row['id'] not in ids
        ids.add(row['id'])
        assert row['category'] in categories and row['checks']
        if row['category'] == 'unresolved':
            assert row['missing_evidence']
        for ref in row['sources']:
            lines = (ROOT / ref['path']).read_text(encoding='utf-8').splitlines()
            a, z = ref['lines']
            text = '\n'.join(lines[a-1:z])
            assert 0 < a <= z <= len(lines)
            assert hashlib.sha256(text.encode()).hexdigest() == ref['sha256'], ref
    return len(ids)


def init(vm):
    assert vm.word(b.symbol_address('input_event_ring_modulus')) == 7
    # Distinct prior contents make accidental clearing/cross-slot copying observable.
    slots = [W(0xB000+i, *([0xCCCC]*7)) for i in range(7)]
    return [(b.symbol_address('input_event_ring_state'), W(0, 0, 0)),
            (b.symbol_address('input_event_buffer_offset'), W(b.symbol('input_queue')['off'])),
            (b.symbol_address('input_queue'), b''.join(slots)),
            (0x417, W(0x1204)), (0x46C, W(0xFFFE)),
            (PENDING, b'\0'), (DEST, b'\xDD'*16)], slots


def call(vm, entry, label, *, first=False, writes=(), args=(), regs=None, callbacks=None, pop=0):
    return vm.run(b.Case(label, args=list(args), writes=list(writes),
                        registers=regs or {}, callbacks=callbacks or {},
                        return_kind='void', callee_pop=pop, observe_at_calls=False),
                  preserve=not first, original_entry=b.functions.get(entry))


def ring():
    vm = machine('input_enqueue_event_args')
    writes, slots = init(vm)
    call(vm, 'input_event_count', 'initialize', first=True, writes=writes)
    model, head, tail = [], 0, 0
    accepted = dropped = popped = 0
    # Full ring, duplicates, mixed classes, several wraps and an empty-pop control.
    actions = ['put']*9 + ['get']*3 + ['put']*5 + ['get']*9 + ['put', 'get']*16
    for i, action in enumerate(actions):
        if action == 'put':
            code = (0xFA06, 0xFD12, 0x0102, 0xFB01, 0x0102)[i % 5]
            args = [code, 0x4321, 0x0201, 120+i, 60+i]
            call(vm, 'input_enqueue_event_args', f'enqueue-{i}', args=args)
            if len(model) < 6:
                record = slots[head][:2] + W(0x1204, 0xFFFE, *args[2:], code, args[1])
                slots[head] = record
                model.append(record)
                head = (head + 1) % 7
                accepted += 1
            else:
                dropped += 1
        else:
            before = vm.read(DEST, 16)
            call(vm, 'input_pop_event', f'dequeue-{i}', args=[0, DEST//16])
            if model:
                assert vm.read(DEST, 16) == model.pop(0)
                tail = (tail + 1) % 7
                popped += 1
            else:
                assert vm.read(DEST, 16) == before
        assert vm.read(b.symbol_address('input_event_ring_state'), 6) == W(len(model), head, tail)
        assert vm.read(b.symbol_address('input_queue'), 112) == b''.join(slots)
    return dict(actions=len(actions), accepted=accepted, dropped=dropped, popped=popped)


def inherited_word():
    results = []
    for argc in (4, 5):
        for word in (0x1212, 0xABCD):
            vm = machine('input_enqueue_event_args')
            writes, _ = init(vm)
            # Append a synthetic ambient caller word outside the supplied argument frame.
            sp = 0xA400
            writes.append((b.match.DGROUP_SEG*16 + sp + 4 + argc*2, W(word)))
            args = [0xFD12, 0, 0, 0] + ([0] if argc == 5 else [])
            call(vm, 'input_enqueue_event_args', f'argc-{argc}-{word}', first=True,
                 writes=writes, args=args)
            record = vm.read(b.symbol_address('input_queue'), 16)
            assert struct.unpack_from('<H', record, 10)[0] == (word if argc == 4 else 0)
            results.append(record.hex())
    assert results[0] != results[1] and results[2] == results[3]
    return results


def services():
    return {name: b.Callback(0, lambda *_: 0) for name in
            ('ui_pre_event_hook_noop', 'snd_service_pending')}


def translation():
    vm = machine('win_GetEvent')
    writes, _ = init(vm)
    writes += [(b.symbol_address('clip_window_z_order'), W(0x0100))]
    call(vm, 'input_event_count', 'initialize', first=True, writes=writes)
    codes = [0xFA06, 0xFD12, 0x0102]
    for code in codes:
        call(vm, 'input_enqueue_event_args', 'post', args=[code, 0, 0, 0, 0])
    cb = services()
    # Object dispatch is observed at its entry, not replaced with a claimed implementation.
    cb['win_dispatch_object_event'] = b.Callback(2, lambda *_: 0, pop=4)
    call(vm, 'win_Events', 'prime', callbacks=cb)
    assert vm.word(b.symbol_address('input_event_ring_state')) == 2
    assert vm.read(PENDING, 1) == b'\1'
    for index, code in enumerate(codes):
        result = call(vm, 'win_GetEvent', 'get-with-lookahead', args=[0, DEST//16],
                      callbacks=cb, pop=4)
        assert vm.word(DEST+12) == code
        assert vm.word(b.symbol_address('input_event_ring_state')) == max(0, 1-index)
        if index < 2:
            assert vm.word(b.symbol_address('window_current_event')+12) == codes[index+1]
    assert vm.read(PENDING, 1) == b'\0'
    # A nonfront object record is consumed but not delivered; the next call can advance.
    call(vm, 'input_enqueue_event_args', 'nonfront', args=[0x0201, 0, 0, 0, 0])
    call(vm, 'win_Events', 'drop-nonfront', callbacks=cb)
    assert vm.read(PENDING, 1) == b'\0'
    assert vm.word(b.symbol_address('input_event_ring_state')) == 0
    return dict(delivered=codes, object_dispatches=1, nonfront_consumed=True)


def do_event():
    vm = machine('DoEvent')
    writes, _ = init(vm)
    writes += [(b.symbol_address('clip_window_z_order'), W(0x0100)),
               (REENTRY, W(0)),
               (b.symbol_address('ui_pending_menu_item'), W(0))]
    call(vm, 'input_event_count', 'initialize', first=True, writes=writes)
    for code in (0xFA06, 0xFD12, 0xFD11):
        call(vm, 'input_enqueue_event_args', 'post', args=[code, 0, 0, 0, 0])
    cb = services()
    order = []
    def hit(name, result=0):
        def handler(vm, args):
            order.append(name)
            return result
        return handler
    for name in ('win_NoWindowsShouldBeLocked', 'win_close_auto_dismiss', 'WinPrintf'):
        cb[name] = b.Callback(0, lambda *_: 0)
    cb['input_translate_special_key'] = b.Callback(2, hit('scan-dispatch'))
    cb['ProcMenu'] = b.Callback(2, hit('menu-dispatch'))
    cb['kbd_scan_state'] = b.Callback(1, hit('held-control'))
    cb['kbd_poll_bios_key'] = b.Callback(0, hit('bios-poll', 1))
    cb['input_dispatch_game_key'] = b.Callback(0, hit('bios-key'))
    for expected in ('scan-dispatch', 'menu-dispatch'):
        order.clear()
        call(vm, 'DoEvent', 'one-dispatch', callbacks=cb)
        assert order == [expected, 'held-control', 'bios-poll', 'bios-key'], order
        assert vm.word(REENTRY) == 0
    return dict(dispatches_per_call=1, order=list(order))


def main():
    count = check_registry()
    result = dict(registry_records=count, ring=ring(), inherited_word=inherited_word(),
                  translation=translation(), do_event=do_event(),
                  scope='Original instructions with synthetic callers and explicit service boundaries; no live IRQ interleaving claim.')
    out = ROOT / 'build/current/semantic/events'
    out.mkdir(parents=True, exist_ok=True)
    (out / 'verification.json').write_text(json.dumps(result, indent=2)+'\n')
    print('PASS: event registry, FIFO/capacity/reuse, inherited fifth word, window lookahead and DoEvent order')


if __name__ == '__main__':
    main()
