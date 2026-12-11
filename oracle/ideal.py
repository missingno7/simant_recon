"""Compose semantic V2 event admission with the existing ideal-v1 observer."""
import argparse
import contextlib
import io
import json
from pathlib import Path

from dos.run import observation_path
from portable.tests.acceptance import ideal_build
from portable.tests.acceptance.audio_bindings import timer_binding
from portable.tests.acceptance.capture_dos_steps import countdown_points, seed_returns
from portable.tests.acceptance.modifier_reads import bind as bind_modifiers

from .build_observer import OBSERVER, replace_once
from .decode import ROOT


def extension(out):
    """Apply the composition to the scratch emulator sources before compilation."""
    dosbox = out / "dosbox.cpp"
    clock = out / "ideal/ideal_clock.inc"
    compact = out / "compact_observer.inc"
    text = dosbox.read_text(encoding="utf-8")
    text = replace_once(text, '#include "ideal/ideal_clock.inc"',
                        '#include <map>\n#include "semantic_observer.inc"\n#include "ideal/ideal_clock.inc"\n'
                        '#include "checkpoint_ideal.inc"')
    text = replace_once(text, '    if (!CompactHeld()) CompactInstruction(SegPhys(cs)+reg_eip);',
                        '    if (!CompactHeld()) {\n'
                        '        CompactInstruction(SegPhys(cs)+reg_eip);\n'
                        '        if (semantic_log && IdealActive) SemanticObserve(SegPhys(cs)+reg_eip);\n'
                        '    }')
    text = replace_once(text, 'if (!compact_initialized) { compact_initialized=true; CompactInit(); }',
                        'if (!compact_initialized) { compact_initialized=true; if (!semantic_ideal) CompactInit(); }')
    text = replace_once(text, '    if (CompactDefer(event_index)) return;',
                        '    if (CompactDefer(event_index)) return;\n'
                        '    if (semantic_log) SemanticLogDispatch(event_index);')
    text = replace_once(text, '    acceptance_pending = acceptance_events.size();',
                        '    acceptance_pending = acceptance_events.size();\n'
                        '    if (SemanticStart(true)) { CompactInit(); return; }')
    dosbox.write_text(text, encoding="utf-8")
    text = clock.read_text(encoding="utf-8")
    text = replace_once(text, 'static void IdealAdmitInputs() {',
                        'static void IdealAdmitInputs() {\n    if (SemanticIdealDue()) return;')
    clock.write_text(text, encoding="utf-8")
    text = compact.read_text(encoding="utf-8")
    text = replace_once(text, '    while (fgets(line,sizeof(line),spec)) {',
                        '    bool semantic_config=false;\n'
                        '    while (fgets(line,sizeof(line),spec)) {\n'
                        '        if (!strncmp(line,"SIMANT_SEMANTIC_ORACLE_2",24)) {\n'
                        '            semantic_config=true;break;\n        }')
    text = replace_once(text, 'if(getenv("SIMANT_IDEAL") && (!compact_context_fingerprints',
                        'if(getenv("SIMANT_IDEAL") && !semantic_config && (!compact_context_fingerprints')
    compact.write_text(text, encoding="utf-8")
    (out / OBSERVER.name).write_bytes(OBSERVER.read_bytes())
    checkpoint = Path(__file__).with_name("checkpoint_observer.inc")
    (out / checkpoint.name).write_bytes(checkpoint.read_bytes())
    continuation = Path(__file__).with_name("checkpoint_ideal.inc")
    (out / continuation.name).write_bytes(continuation.read_bytes())
    inputs = {str(path): ideal_build.sha(path) for path in (Path(__file__), OBSERVER, checkpoint, continuation)}
    # Reuse the pinned emulator's own component serializers. This exposes only
    # existing PIC/PIT/input/VGA components; no CPU, RAM or game engine is added.
    from portable.tests.acceptance.ideal_build import SOURCE
    for relative, label in (("src/hardware/pic.cpp", "Pic"), ("src/hardware/timer.cpp", "Timer"),
                            ("src/hardware/keyboard.cpp", "Keyboard"), ("src/ints/mouse.cpp", "Mouse"),
                            ("src/hardware/vga.cpp", "Vga")):
        source = SOURCE / relative
        destination = out / source.name
        inputs[str(source)] = ideal_build.sha(source)
        text = destination.read_text(encoding="utf-8") if destination.exists() else source.read_text(encoding="utf-8")
        fraction_save = ('double fraction=(double)IdealFraction; stream.write((const char*)&fraction,sizeof(fraction));'
                         if label == "Pic" else '')
        fraction_load = ('double fraction; stream.read((char*)&fraction,sizeof(fraction)); IdealFraction=fraction;'
                         if label == "Pic" else '')
        text += ('\n#include <sstream>\nstd::string CheckpointDevice' + label + '(const std::string *restore) {\n'
                 '    if (restore) { std::istringstream stream(*restore,std::ios::in|std::ios::binary);\n'
                 '        ' + fraction_load + '\n'
                 '        static_cast<SaveState::Component*>(&dummy)->setBytes(stream);\n'
                 '        if(!stream || stream.peek()!=std::char_traits<char>::eof()) abort(); return {}; }\n'
                 '    std::ostringstream stream(std::ios::out|std::ios::binary);\n'
                 '    ' + fraction_save + '\n'
                 '    static_cast<SaveState::Component*>(&dummy)->getBytes(stream);\n'
                 '    if(!stream) abort(); return stream.str();\n}\n')
        destination.write_text(text, encoding="utf-8")
    return inputs


def bind(memory, base, addresses, build_report):
    """Bind the same ideal services for each executable's independently located image."""
    from capstone import Cs, CS_ARCH_X86, CS_MODE_16
    from capstone.x86 import X86_OP_MEM, X86_OP_REG, X86_REG_BL, X86_REG_CS

    def pc(name):
        return base + addresses[name]

    seeds = seed_returns(memory, base, addresses)
    sound = timer_binding(memory, base, {**addresses,
                                          "f_28BC_0000": addresses["snd_timer_code_state"]})
    spec = ["semantic-clock.log", f'K {pc("kbd_process_scan"):X} 0',
            f'M {pc("mouse_event_callback"):X} 0', f'Y {pc("kbd_int15_scan_hook"):X} 0']
    spec.extend(f"{kind} {address:X} 0" for kind, address in sound["entries"])
    spec.extend(f'x {address:X} {int(address == sound["reentrant_iret"]):X}' for address in sound["completions"])
    start = pc("kbd_disable_mouse_emulation")
    decoder = Cs(CS_ARCH_X86, CS_MODE_16)
    decoder.detail = True
    flags = [ins.operands[0].mem.disp for ins in decoder.disasm(memory[start:start + 32], start)
             if ins.mnemonic == "mov" and len(ins.operands) > 1
             and ins.operands[0].type == X86_OP_MEM and ins.operands[0].mem.segment == X86_REG_CS
             and ins.operands[1].type == X86_OP_REG and ins.operands[1].reg == X86_REG_BL]
    if len(flags) != 1:
        raise ValueError("Keyboard-hook flag is ambiguous")
    tick_segment = int.from_bytes(memory[seeds["SeedSRand"] - 2:seeds["SeedSRand"]], "little")
    spec.append(f"O {16 * tick_segment + flags[0]:X} 0")
    clock = ["1000000", f'A {pc("main"):X} attach',
             "QUEUE " + " ".join(f"{pc(name):X}" for name in ("input_event_ring_modulus",
                         "input_event_write_index", "input_event_read_index"))]
    for name, service in (("TickCount", "TickCount"), ("timer_bios_tick_count", "host_ticks"),
                          ("input_event_count", "input_event_count"), ("kbd_scan_state", "kbd_scan_state"),
                          ("kbd_scroll_lock_state", "kbd_scroll_lock_state"),
                          ("mouse_refresh_cursor", "mouse_refresh_cursor")):
        clock.append(f"R {pc(name):X} {service}")
    clock += [f'M {pc("mouse_initialize_driver"):X} portable_input_time_host_get_input_state',
              f'E {pc("input_enqueue_event"):X} host_ticks',
              f'I {pc("mouse_event_callback"):X} internal_mouse_callback']
    bios = int.from_bytes(memory[0x58:0x5a], "little") + 16 * int.from_bytes(memory[0x5a:0x5c], "little")
    if bios < 0xf0000 or memory[bios:bios + 3] != b"\xfb\xfe\x38":
        raise ValueError("Unbound BIOS INT16 callback")
    clock.append(f"F {bios + 1:X} bios")
    original = build_report is None
    executable = ROOT / ("assets/SIMANT.EXE" if original else json.loads(
        build_report.read_text())["link"]["candidate_executable"]["path"])
    for read in bind_modifiers(original, executable, base):
        clock.append("B {pc:X} {segment} {base} {index} {displacement:X} {signature}".format(**read))
    for kind, address in countdown_points(memory, base, addresses, seeds):
        if kind == "C":
            clock.append(f"R {address:X} portable_m1b73_source_countdown_get")
    return "\n".join(spec) + "\n", "\n".join(clock) + "\n"


def logical_extension(out):
    """Keep ideal-v1's frozen PIC and main attach, replace foreground scheduling."""
    inputs = extension(out)
    logical = Path(__file__).with_name("logical_observer.inc")
    (out / logical.name).write_bytes(logical.read_bytes())
    inputs[str(logical)] = ideal_build.sha(logical)
    dosbox = out / "dosbox.cpp"
    text = replace_once(dosbox.read_text(encoding="utf-8"), '#include "semantic_observer.inc"',
                        '#define SIMANT_LOGICAL_V2\n#include "semantic_observer.inc"')
    text = replace_once(text, '#include "checkpoint_ideal.inc"',
                        '#include "checkpoint_ideal.inc"\n#include "logical_observer.inc"')
    text = replace_once(text, '    if (IdealBefore(SegPhys(cs)+reg_eip)) return;',
                        '    if (IdealActive) { LogicalInstruction(SegPhys(cs)+reg_eip); return; }\n'
                        '    if (IdealBefore(SegPhys(cs)+reg_eip)) return;')
    dosbox.write_text(text, encoding="utf-8")
    return inputs


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--logical-v2", action="store_true", help="Build the sound-off game schedule observer")
    args = parser.parse_args()
    out = observation_path(args.out)
    if args.logical_v2:
        with contextlib.redirect_stdout(io.StringIO()):
            ideal_build.build(out, extension=logical_extension)
        path = out / "observer-build.json"
        receipt = json.loads(path.read_text())
        receipt.update(contract="logical-v2", clock_revision="logical-v2",
                       scope="Frozen PIC, game wait ticks, seed inputs and boundary command admission")
        path.write_text(json.dumps(receipt, indent=2) + "\n")
        print("logical-v2", path)
    else:
        ideal_build.build(out, extension=extension)


if __name__ == "__main__":
    main()
