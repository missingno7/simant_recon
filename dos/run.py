"""Separate pinned DOSBox-X executions for diagnostic source EXEs and the oracle.

Execution receipts never establish boot, VGA, interaction or closure by timeout.
Original executable bytes are permitted only with explicit --original mode;
diagnostic mode accepts only the hash-pinned product of dos/diagnostic.py.
"""
from __future__ import annotations

import argparse
import configparser
import json
import math
import os
from pathlib import Path
import re
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from dos import build, diagnostic


KEYBOARD_ENVIRONMENT = ROOT / 'dos/scenarios/keyboard-environment.conf'
KEYBOARD_ENVIRONMENT_SHA256 = '00d7b23f40dc498db1be9ebe4f3c7b5d7ca1402a05a45488aef91aed6bd4868a'


def keyboard_runner(runner):
    """Overlay the pinned reference environment without changing compiler runners."""
    raw, pin = build.read_pin(KEYBOARD_ENVIRONMENT, KEYBOARD_ENVIRONMENT_SHA256)
    config = configparser.ConfigParser()
    config.read_string(raw.decode('ascii'))
    conf = {section: dict(values) for section, values in runner['conf'].items()}
    for section in config.sections():
        conf.setdefault(section, {}).update(config[section])
    return {**runner, 'conf': conf}, pin


def keyboard_layout(log, query=None):
    """Actual DOS layout from the emulator, not its host/mapper layout lines."""
    found = re.findall(r'DOS keyboard layout loaded with main language code (\S+) for layout (\S+)', log)
    # DOS_GetLoadedLayout returns NULL when the foreign-layout mapper is off;
    # KEYB then emits only PROGRAM_KEYB_INFO. This is US BIOS translation.
    if query is not None and query.strip() in ('Codepage 437 has been loaded',
            'Codepage 437 has been loaded for layout us') and not found:
        return dict(language='us', layout='us')
    if not found:
        raise ValueError('DOS keyboard layout is not established by the host log')
    language, layout = found[-1]
    return dict(language=language.lower(), layout=layout.lower())


def observation_path(path):
    """Stored references are isolated outputs, alongside disposable captures."""
    resolved=path.resolve()
    if resolved.is_relative_to(ROOT/'build/reference'):
        return resolved
    return diagnostic.experimental_path(path)

RESOURCES = ('FONT1', 'FONT2', 'FONT3', 'FONT4', 'HCEGANT.DAT', 'HCEGANT.NDX',
             'SHARED.DAT', 'SHARED.NDX', 'SOUND.DAT', 'SOUND.NDX', 'SIMANT.CFG', 'INSTALL.EXE')

# Deliberately only guest keyboard keys, from the pinned runner's AUTOTYPE -list.
# Host mapper actions cannot enter a game-input recipe.
KEYS = frozenset('abcdefghijklmnopqrstuvwxyz0123456789') | frozenset(
    'enter esc space tab bspace up down left right home end pageup pagedown '
    'insert delete lshift rshift lctrl rctrl lalt ralt minus equals comma period '
    'slash backslash semicolon quote lbracket rbracket grave'.split()) | frozenset(
    'f' + str(i) for i in range(1, 13)) | frozenset(
    'kp_' + str(i) for i in range(10)) | {','}


def keyboard_command(keys, delay, pace):
    if not keys:
        return None
    if (len(keys) > 128 or any(k not in KEYS for k in keys) or
            not math.isfinite(delay) or not 0 <= delay <= 30 or
            not math.isfinite(pace) or not 0 <= pace <= 10):
        raise ValueError('keyboard recipe requires at most 128 known keys, delay 0..30 and pace 0..10 seconds')
    return f'AUTOTYPE -w {delay:g} -p {pace:g} ' + ' '.join(keys) + ' > INPUT.LOG'


SCRIPT_COMMANDS = {'key', 'keydown', 'keyup', 'mouse_move', 'mouse_button', 'dump', 'exit',
                   'watch', 'watch_summary', 'on_exec', 'io_watch'}
HEX = r'[0-9A-Fa-f]{1,8}'
NAME = r'[A-Za-z0-9_.-]{1,40}'
DUMP_EXPR = r'(?:[0-9A-Fa-f]{1,8}|ds:[0-9A-Fa-f]{1,4}|ss:sp\+[0-9A-Fa-f]{1,4}|farptr\(ss:sp\+[0-9A-Fa-f]{1,4}\))'


def input_script(path, out):
    """Validate an emulated-time input/observation script for the acceptance runner.

    Lines are `<emulated_ms> <command> ...`. Dump destinations are bare names
    rewritten into the fresh output directory; no other host path is allowed.
    """
    path = Path(path).resolve()
    if not path.is_relative_to(ROOT / 'dos/scenarios'):
        path = observation_path(path)
    lines, last = [], -1
    for number, raw in enumerate(Path(path).read_text().splitlines(), 1):
        line = raw.split('#', 1)[0].strip()
        if not line:
            continue
        parts = line.split()
        if len(parts) < 2 or not parts[0].isdigit() or parts[1] not in SCRIPT_COMMANDS:
            raise ValueError(f'input script line {number}: expected <ms> <command>')
        ms = int(parts[0])
        if ms < last:
            raise ValueError(f'input script line {number}: times must not decrease')
        last = ms
        if parts[1] in ('key', 'keydown', 'keyup') and (len(parts) != 3 or parts[2] not in KEYS - {','}):
            raise ValueError(f'input script line {number}: unknown key')
        if parts[1] == 'mouse_move' and (len(parts) != 4 or not all(re.fullmatch(r'-?\d{1,4}', v) for v in parts[2:])):
            raise ValueError(f'input script line {number}: mouse_move <dx> <dy>')
        if parts[1] == 'mouse_button' and (len(parts) != 4 or parts[2] not in '012' or parts[3] not in ('down', 'up')):
            raise ValueError(f'input script line {number}: mouse_button <0|1|2> down|up')
        if parts[1] == 'dump':
            if len(parts) != 5 or not re.fullmatch(r'[0-9A-Fa-f]{1,6}', parts[2]) or \
                    not re.fullmatch(r'[0-9A-Fa-f]{1,6}', parts[3]) or not re.fullmatch(r'[A-Za-z0-9_.-]{1,40}', parts[4]):
                raise ValueError(f'input script line {number}: dump <lin_hex> <len_hex> <name>')
            parts[4] = str(out / ('dump-' + parts[4]))
        if parts[1] in ('watch', 'watch_summary'):
            if not (5 <= len(parts) <= 6 and re.fullmatch(HEX, parts[2]) and re.fullmatch(HEX, parts[3])
                    and re.fullmatch(NAME, parts[4]) and (len(parts) == 5 or parts[5] in ('r', 'w', 'rw'))):
                raise ValueError(f'input script line {number}: {parts[1]} <lin_hex> <len_hex> <name> [r|w|rw]')
            parts[4] = str(out / ('watch-' + parts[4]))
        if parts[1] == 'io_watch':
            if not (5 <= len(parts) <= 6 and re.fullmatch(r'[0-9A-Fa-f]{1,4}', parts[2]) and re.fullmatch(r'[0-9A-Fa-f]{1,4}', parts[3])
                    and re.fullmatch(NAME, parts[4]) and (len(parts) == 5 or parts[5] in ('in', 'out', 'inout'))):
                raise ValueError(f'input script line {number}: io_watch <port_lo> <port_hi> <name> [in|out|inout]')
            parts[4] = str(out / ('io-' + parts[4]))
        if parts[1] == 'on_exec':
            target = parts[2:4] if len(parts) > 3 and parts[2] == 'lin' else parts[2:3]
            rest = parts[2 + len(target):]
            ok = ((len(target) == 2 and re.fullmatch(HEX, target[1])) or
                  (len(target) == 1 and re.fullmatch(HEX + ':' + HEX, target[0])))
            if not (ok and len(rest) == 5 and rest[0].isdigit() and rest[1] == 'dump'
                    and re.fullmatch(DUMP_EXPR, rest[2]) and re.fullmatch(HEX, rest[3]) and re.fullmatch(NAME, rest[4])):
                raise ValueError(f'input script line {number}: on_exec <seg:off|lin hex> <hits> dump <expr> <len_hex> <name>')
            parts[-1] = str(out / ('exec-' + parts[-1]))
        if parts[1] == 'exit' and len(parts) != 2:
            raise ValueError(f'input script line {number}: exit takes no arguments')
        lines.append(' '.join(parts))
    if not lines:
        raise ValueError('input script is empty')
    return lines


def diagnostic_image(receipt):
    """Image from a successful diagnostic receipt or the canonical dos/build.py link."""
    receipt = Path(receipt).resolve()
    canonical = receipt == (ROOT / 'build/current/dos/build-report.json').resolve()
    if not canonical:
        receipt = diagnostic.experimental_path(receipt)
    raw, identity = build.read_pin(receipt)
    report = json.loads(raw)
    bytes_used = report.get('original_exe_bytes_used', {})
    shape_ok = (not report.get('errors') and not any(bytes_used.values()) and
                set(bytes_used) == {'game_code', 'game_data', 'fallback_debt', 'executable_fragments'})
    if canonical:
        shape_ok &= (report.get('schema') == 'simant-canonical-dos-build-v1' and
                     report.get('target') == 'CANONICAL_DOS' and
                     report.get('status') == 'LINKED_NOT_EXECUTED' and not report.get('blockers'))
    else:
        shape_ok &= (report.get('schema') == 'simant-diagnostic-dos-build-v1' and
                     report.get('target') == 'DIAGNOSTIC_DOS' and report.get('status') == 'DIAGNOSTIC_LINKED' and
                     report.get('closure_eligible') is False)
    if not shape_ok:
        raise ValueError('execution requires a successful canonical or diagnostic build receipt with zero original bytes')
    log_pin = report['link']['log']
    log_path = (ROOT / log_pin['path']).resolve() if canonical else diagnostic.experimental_path(ROOT / log_pin['path'])
    log_path.relative_to(receipt.parent / 'link')
    log_raw, log_identity = build.read_pin(log_path, log_pin['sha256'])
    if not log_raw.strip() or build.linker_diagnostics(log_raw.decode('latin1')):
        raise ValueError('execution requires a diagnostic link with no linker warnings or errors')
    candidate = report['link']['candidate_executable']
    path = (ROOT / candidate['path']).resolve() if canonical else diagnostic.experimental_path(ROOT / candidate['path'])
    path.relative_to(receipt.parent / 'link')
    raw, pin = build.read_pin(path, candidate['sha256'])
    if raw[:2] != b'MZ':
        raise ValueError('diagnostic image is not MZ')
    provenance = {field: report.get(field) for field in ('provisional_assumptions', 'canonical_blockers',
        'unproved_execution_contracts', 'unproved_initialized_data')}
    provenance['build_target'] = report['target']
    provenance['supported_execution_domain'] = report.get('supported_execution_domain')
    provenance['resolved_domain_contracts'] = report.get('resolved_domain_contracts', [])
    return path.name, raw, [identity, log_identity, pin], provenance


def pinned_resource(name, oracle):
    raw = (ROOT / 'assets' / name).read_bytes()
    expected = oracle['inputs'][name]
    if build.digest(raw) != expected['sha256'] or len(raw) != expected['size']:
        raise ValueError('runtime resource identity differs: ' + name)
    return raw, {'path': 'assets/' + name, 'sha256': build.digest(raw), 'size': len(raw)}


def saved_game_input(path):
    """Stage explicit runtime user data, never an executable/storage provider."""
    path = observation_path(path)
    if not re.fullmatch(r'[A-Za-z0-9_]{1,8}\.ANT', path.name, re.I):
        raise ValueError('saved game must have a DOS 8.3 .ANT filename')
    raw, pin = build.read_pin(path)
    return path.name.upper(), raw, pin


def runtime_observations(raw, game_log=None):
    lines = raw.decode('latin1').splitlines()
    video = [line for line in lines if re.search(r'(?:set|setting).*video.*mode|640.*480', line, re.I)]
    reads = []
    for line in lines:
        match = re.search(r'Reading (\d+) bytes from (\S+)', line)
        if match and match[2].upper() in RESOURCES:
            reads.append({'file': match[2].upper(), 'bytes': int(match[1])})
    milestones = []
    kinds = {
        'unhandled_interrupt': [line for line in lines if re.search(r'\bERROR CPU:Illegal Unhandled Interrupt Called \d+\s*$', line)],
        'segment_limit': [line for line in lines if line.strip() == 'Segment limit violation'],
        'game_abort': [line for line in (game_log or '').splitlines() if line.strip() == 'FATAL ERROR: PROGRAM ABORTED'],
    }
    faults = [line for rows in kinds.values() for line in rows]
    mode = next((i for i, line in enumerate(lines) if re.search(r'INT10:Set Video Mode 12\s*$', line)), None)
    if mode is not None and any(re.search(r'VGA:640x480\b', line) for line in lines[mode+1:]):
        milestones.append({'id': 'VGA_640X480_ENTRY',
            'scope': 'Observed BIOS mode 12h followed by VGA 640x480; rendering, input and gameplay are unverified.'})
    return {'video_log_lines': video, 'resource_read_events': reads,
            'functional_milestones_verified': milestones,
            'runtime_faults': {'count': len(faults), 'first_lines': faults[:8],
                               'kind_counts': {kind: len(rows) for kind, rows in kinds.items()}}}


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument('--build-report', type=Path)
    mode.add_argument('--original', action='store_true')
    parser.add_argument('--out', required=True, type=Path)
    parser.add_argument('--seconds', type=int, default=15)
    parser.add_argument('--argument', action='append', default=[])
    parser.add_argument('--prepare-only', action='store_true')
    parser.add_argument('--visible', action='store_true')
    parser.add_argument('--trace-runtime', action='store_true',
        help='enable documented DOSBox-X video/exec/file logs without guest instrumentation')
    parser.add_argument('--key', action='append', default=[], help='scheduled guest key; repeat for a sequence; comma adds a pace delay')
    parser.add_argument('--key-delay', type=float, default=5, help='seconds before scheduled keys begin (0..30)')
    parser.add_argument('--key-pace', type=float, default=2, help='seconds between scheduled keys (0..10)')
    parser.add_argument('--capture-video', action='store_true', help='record guest video through DOSBox-X DX-CAPTURE')
    parser.add_argument('--capture-directory', type=Path,
                        help='explicit fresh capture directory outside the guest drive (keeps file-dialog listings unchanged)')
    parser.add_argument('--capture-sound', action='store_true',
                        help='record OPL register writes (DROv2) and mixed audio (WAV) through DX-CAPTURE')
    parser.add_argument('--cycles', type=int, help='fixed emulated CPU cycles per ms (default: pinned runner value)')
    parser.add_argument('--input-script', type=Path,
                        help='emulated-time input/dump script for the pinned acceptance runner (exclusive with --key)')
    parser.add_argument('--fixed-clock', action='store_true', help='set guest DOS date/time to a fixed value before launch')
    parser.add_argument('--capture-observer', type=Path, help='Explicit scratch observer build receipt (v5 holds synthetic input at service boundaries)')
    parser.add_argument('--observer-config', type=Path, help='Compact service/admission specification (requires --capture-observer)')
    parser.add_argument('--ideal-clock', type=Path, help='ideal-v1 service entries for an ideal observer and tick script')
    parser.add_argument('--saved-game', type=Path, help='copy an explicit worker/scratch .ANT save into the guest drive')
    parser.add_argument('--sound-off',action='store_true',help='Stage shipped SIMANT.CFG Sound Mode: 0; never alter original assets')
    args = parser.parse_args(argv)
    # Scripted acceptance runs end with their own emulated-time `exit`; the
    # host limit is only a safety net there.
    if not 1 <= args.seconds <= (7200 if args.input_script else 60):
        parser.error('--seconds must be between 1 and 60 (7200 with --input-script)')
    if any(not re.fullmatch(r'[A-Za-z0-9_./:=+-]+', a) for a in args.argument):
        parser.error('DOS arguments must be single safe tokens')
    try:
        input_command = keyboard_command(args.key, args.key_delay, args.key_pace)
        saved_game = saved_game_input(args.saved_game) if args.saved_game else None
    except (ValueError, OSError) as error:
        parser.error(str(error))
    out = observation_path(args.out)
    captures = observation_path(args.capture_directory) if args.capture_directory else out / 'capture'
    if args.capture_directory and (not (args.capture_video or args.capture_sound) or captures.is_relative_to(out)):
        parser.error('--capture-directory requires capture and must be outside the guest drive')
    build.prepare_output(out, ROOT / 'build/current/dos-runtime')
    report = {'schema': 'simant-dos-execution-v1',
        'target': 'ORIGINAL_ORACLE' if args.original else 'DIAGNOSTIC_DOS',
        'closure_eligible': False, 'human_acceptance': False, 'functional_milestones_verified': [],
        'inputs': [], 'errors': [], 'seconds': args.seconds}
    try:
        oracle = json.loads((ROOT / 'layout/oracle.lock.json').read_text())
        if args.original:
            name = 'SIMANT.EXE'
            raw, pin = pinned_resource(name, oracle)
            report['inputs'].append(pin)
        else:
            name, raw, pins, provenance = diagnostic_image(args.build_report)
            report['inputs'] += pins
            report.update(provenance)
            report['target'] = provenance['build_target']
        domain = report.get('supported_execution_domain')
        if domain:
            report['domain_launch_matches'] = args.argument == domain['launch_arguments']
            report['domain_scope'] = 'Launch arguments and staged resource pins are checked; successful resource operations and valid runtime state remain proof premises, not facts inferred from a timeout.'
        (out / name).write_bytes(raw)
        for resource in RESOURCES:
            raw, pin = pinned_resource(resource, oracle)
            report['inputs'].append(pin)
            (out / resource).write_bytes(raw)
        if args.sound_off:
            from portable.tests.acceptance.sound_off import select_config,configuration_receipt
            config=out/'SIMANT.CFG';raw=config.read_bytes()
            report['sound_configuration']=configuration_receipt(raw)
            config.write_bytes(select_config(raw))
        if saved_game:
            save_name, save_raw, save_pin = saved_game
            (out / save_name).write_bytes(save_raw)
            report['inputs'].append(save_pin)
            report['staged_saved_game'] = {'source': save_pin, 'guest_name': save_name,
                'scope': 'Unmodified runtime user data. Staging does not establish successful Load or restored state equality.'}
        report['inert_runtime_file'] = {'path': 'INSTALL.EXE',
            'role': 'main opens this file five times to check DOS file-handle availability; never executed by the runner'}
        if args.input_script and args.key:
            raise ValueError('--input-script and --key are exclusive')
        observing = args.input_script and any(
            line.split()[1:2] and line.split()[1] in ('watch', 'watch_summary', 'on_exec', 'io_watch')
            for line in Path(args.input_script).read_text().splitlines() if not line.lstrip().startswith('#'))
        runner = build.compiler.toolchain()['runners'][
            'dosbox-x-observation' if observing else 'dosbox-x-acceptance' if args.input_script else 'dosbox-x']
        runner, environment_pin = keyboard_runner(runner)
        report['keyboard_environment'] = environment_pin
        report['runner'] = build.read_pin(runner['path'], runner['sha256'])[1]
        if bool(args.capture_observer) != bool(args.observer_config):
            raise ValueError('--capture-observer and --observer-config must be supplied together')
        if args.ideal_clock and not args.capture_observer:
            raise ValueError('--ideal-clock requires an ideal-v1 observer')
        if args.capture_observer:
            observer_path = diagnostic.experimental_path(args.capture_observer)
            observer = json.loads(observer_path.read_text())
            if args.ideal_clock and observer.get('contract') not in ('ideal-v1', 'logical-v2'):
                raise ValueError('--ideal-clock cannot be mixed with a legacy observer')
            if observer.get('schema') not in ('simant-read-only-observer-build-v1',
                    'simant-boundary-observer-build-v6', 'simant-boundary-observer-build-v7', 'simant-boundary-observer-build-v8', 'simant-boundary-observer-build-v9', 'simant-boundary-observer-build-v10', 'simant-ideal-observer-build-v1',
                    'simant-semantic-observer-build-v2'):
                raise ValueError('Unknown observer receipt')
            observer_exe = diagnostic.experimental_path(Path(observer['executable']))
            runner = {**runner, 'path': str(observer_exe)}
            report['runner'] = build.read_pin(observer_exe, observer['sha256'])[1]
            config_path = observation_path(args.observer_config)
            report['capture_observer'] = {'receipt': build.read_pin(observer_path)[1],
                'config': build.read_pin(config_path)[1], 'scope': observer['scope']}
            report['input_contract'] = ('service-samples-v'+observer['schema'].rsplit('-v',1)[1]
                if observer['schema'].startswith('simant-boundary-observer-build-v') else 'emulated-time-v4')
            if observer['schema']=='simant-ideal-observer-build-v1':
                if not args.ideal_clock:raise ValueError('ideal-v1 requires --ideal-clock')
                if observer.get('contract') == 'logical-v2' and not args.sound_off:
                    raise ValueError('logical-v2 requires --sound-off')
                report['input_contract']=observer.get('contract', 'ideal-v1')
                ideal_path=observation_path(args.ideal_clock)
                report['ideal_clock']=build.read_pin(ideal_path)[1]
            if observer['schema'] == 'simant-semantic-observer-build-v2':
                report['input_contract'] = 'semantic-events-v2'
        if args.input_script:
            if args.ideal_clock and not args.input_script.read_text().startswith('# clock: bios-ticks'):
                raise ValueError('ideal-v1 requires # clock: bios-ticks')
            script = input_script(args.input_script, out)
            (out / 'INPUT.SCR').write_text('\n'.join(script) + '\n')
            report['input_script'] = {'source': str(args.input_script), 'events': len(script),
                'scope': 'Emulated-time scheduled input and memory dumps; deterministic for fixed cycles and guest clock.'}
        batch = ['@echo off', 'keyb > KEYBOARD.TXT']
        if args.fixed_clock:
            batch += ['date 01-01-1992', 'time 12:00:00']
            report['guest_clock'] = 'DATE 01-01-1992, TIME 12:00:00 set by the batch before input scheduling and launch'
        if input_command:
            batch.append(input_command)
            report['scheduled_keyboard'] = {'keys': args.key, 'delay_seconds': args.key_delay,
                'pace_seconds': args.key_pace, 'command': input_command,
                'scope': 'Scheduled emulator key events; scheduling alone does not prove game delivery or handling. Timing is not a state synchronization barrier.'}
        launch = name + ' ' + ' '.join(args.argument)
        if args.capture_video or args.capture_sound:
            launch = ('DX-CAPTURE ' + ('/V ' if args.capture_video else '/-V ') +
                      ('/A /O ' if args.capture_sound else '/-A ') + '/-M ' + launch)
            captures.mkdir(parents=True)
        batch += ['echo STARTED>STARTED.TXT', launch + ' > GAME.LOG']
        # DOSBox-X's COMMAND.COM does not expand %ERRORLEVEL%; IF ERRORLEVEL
        # is the DOS command contract used by the historical tools.
        batch += [f'if errorlevel {n} goto RC{n}' for n in range(255, -1, -1)]
        for n in range(256):
            batch += [f':RC{n}', f'echo {n}>GAME.RC', 'goto DONE']
        batch += [':DONE', 'echo RETURNED>RETURNED.TXT']
        (out / 'RUN.BAT').write_bytes(('\r\n'.join(batch) + '\r\n').encode('ascii'))
        conf = []
        for section, settings in runner['conf'].items():
            if section == 'cpu' and args.cycles is not None:
                if not 100 <= args.cycles <= 1000000:
                    raise ValueError('--cycles must be 100..1000000')
                settings = {**settings, 'cycles': f'fixed {args.cycles}'}
                report['cpu_cycles'] = settings['cycles']
            conf += ['[' + section + ']'] + [f'{k}={v}' for k, v in settings.items()]
            if section == 'dosbox' and args.input_script:
                conf += ['acceptance script=' + str(out / 'INPUT.SCR'), 'acceptance log=' + str(out / 'INPUT.LOG')]
            if section == 'dosbox' and (args.capture_video or args.capture_sound):
                conf += ['captures=' + str(captures), 'show recorded filename=false']
        if args.trace_runtime:
            conf += ['[log]', 'logfile=' + str(out / 'dosbox-runtime.log'),
                     'vga=debug', 'int10=debug', 'files=debug', 'exec=debug', 'fileio=true']
            report['trace_scope'] = 'DOSBox-X video mode, executable and DOS file I/O logs; no guest code changes'
        if args.ideal_clock:
            conf += ['[dos]', 'hard drive data rate limit=0', 'floppy drive data rate limit=0']
            conf += ['[sblaster]', 'dsp write busy delay=0', 'dsp busy cycle duty=0', 'instant direct dac=true']
        conf += ['[autoexec]', f'mount c "{out}"', 'c:', 'call RUN.BAT', 'exit']
        path = out / 'dosbox.conf'
        path.write_text('\n'.join(conf) + '\n')
        command = [runner['path'], '-conf', str(path), '-fastlaunch', '-exit', '-nomenu']
        report['command'] = command
        report['status'] = 'PREPARED'
        if not args.prepare_only:
            env = dict(os.environ)
            env.pop('SIMANT_CAPTURE_OBSERVER', None)
            env.pop('SIMANT_IDEAL', None)
            if args.ideal_clock:env['SIMANT_IDEAL']=str(ideal_path)
            if args.capture_observer:
                env['SIMANT_CAPTURE_OBSERVER'] = str(config_path)
            if not args.visible:
                env.update(SDL_VIDEODRIVER='dummy', SDL_AUDIODRIVER='dummy')
            with (out / 'host.log').open('wb') as log:
                try:
                    process = subprocess.run(command, cwd=out, env=env,
                        stdout=log, stderr=subprocess.STDOUT, timeout=args.seconds,
                        creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0))
                    report['host_exit_code'] = process.returncode
                    report['status'] = 'RETURNED' if (out / 'RETURNED.TXT').is_file() else 'EMULATOR_EXITED'
                except subprocess.TimeoutExpired:
                    report['status'] = 'TIME_LIMIT'
            report['guest_started'] = (out / 'STARTED.TXT').is_file()
            query = (out / 'KEYBOARD.TXT').read_text(encoding='latin1')
            report['keyboard_layout_query'] = build.read_pin(out / 'KEYBOARD.TXT')[1]
            report['keyboard_layout'] = keyboard_layout((out / 'host.log').read_text(encoding='latin1'), query)
            if report['keyboard_layout'] != dict(language='us', layout='us'):
                raise ValueError('Effective DOS keyboard layout differs from pinned US environment')
            rc = out / 'GAME.RC'
            report['guest_exit_code'] = rc.read_text().strip() if rc.is_file() else None
            game_log = out / 'GAME.LOG'
            report['game_log'] = game_log.read_text(encoding='latin1') if game_log.is_file() else None
            if input_command:
                input_log = out / 'INPUT.LOG'
                report['keyboard_log'] = input_log.read_text(encoding='latin1') if input_log.is_file() else None
            if args.capture_video:
                report['video_captures'] = [build.read_pin(p)[1] for p in sorted(captures.glob('*.avi'))]
            if args.capture_sound:
                report['sound_captures'] = [build.read_pin(p)[1] for p in sorted(captures.glob('*'))
                                            if p.suffix.lower() in ('.dro', '.wav')]
                report['video_scope'] = 'Guest video only; no audio recording. A time-limited emulator kill may leave an unfinalized AVI. Inspect decoded screen states; elapsed time is not gameplay equivalence.'
            trace = out / 'dosbox-runtime.log'
            raw = b''
            if args.trace_runtime and trace.is_file():
                raw = trace.read_bytes()
                report['runtime_log'] = {'path': trace.relative_to(ROOT).as_posix(),
                    'sha256': build.digest(raw), 'size': len(raw)}
            report.update(runtime_observations(raw, report['game_log']))
            if report['runtime_faults']['count']:
                report['status'] = 'GUEST_FAULT_OBSERVED'
    except (ValueError, OSError, KeyError, subprocess.SubprocessError) as error:
        report['status'] = 'FAILED'
        report['errors'].append(str(error))
    (out / 'execution-report.json').write_text(json.dumps(report, indent=2) + '\n')
    print(json.dumps({k: report.get(k) for k in ('status', 'target', 'guest_started', 'guest_exit_code',
        'runtime_log', 'video_log_lines', 'functional_milestones_verified', 'runtime_faults', 'errors')}, indent=2))
    return 1 if report['status'] in ('FAILED', 'GUEST_FAULT_OBSERVED') else 0


if __name__ == '__main__':
    raise SystemExit(main())
