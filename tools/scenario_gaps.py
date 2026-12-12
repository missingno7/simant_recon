"""Rank missing scenario evidence from the matrix and DOS catalogue.

Each row has one planning group. Area totals retain the matrix's overlaps.
A situation is a search suggestion, never a proof that a command reaches a PC.
"""
from collections import Counter, defaultdict
from pathlib import Path
import re

from coverage import AREAS, MODELS, ROOT, read
from lockfile import atomic_write_text

CATALOGUE = 'evidence/semantic/commands/catalogue.json'
# Match machine IDs, source stems and DOS names, in specificity order.
# Commands are joined independently from the catalogue's handler ranges.
SITUATIONS = (
    ('Save, change the world and reload', r'save_load|save-game|load-game|life-load|save-discard'),
    ('Exchange lives', r'LifeTransfer|LifeExchange|ExchangeLives'),
    ('Hunt as the spider', r'TargetAnt|EndTargetMode|processSpider|spider-commands'),
    ('Move to a populated patch', r'XferPatch|SpecialXfer|patch-selection'),
    ('Raise a swarm and found a remote colony', r'Reproduce|Migrate|NearbyPatches|FlyAway|Swarm|PlaceQueen|yard-expansion|RepoFly|RepoExit'),
    ('Transfer into a house patch', r'House|Floor|Kitchen|Outlet|Plug|Penny|Lint|Sink|TileFrame|MakeClip|MakeKnob|SimKidInside|indoor-boy'),
    ('Request a diagnostic or cheat', r'CheatKeys|AddSomeAnts|KillSomeAnts|MysteryButton'),
    ('Quit or reach a program exit', r'app_exit|app_cleanup|MenuQuit'),
    ('Lose the queen, score or end the game', r'GameOver|EndGame|Score|scenario-outcome|WinGame|LastColony|history-and-score'),
    ('Play through tutorial lessons', r'tutorial|Lesson|Tutor'),
    ('Run the mower and footsteps through the active patch', r'Boy|Kid|Mower|FootFall|MowDir'),
    ('Surround a hunting spider', r'Spider|SFoundAnt|ScanForAnts'),
    ('Surround the ant lion during a catch', r'Lion'),
    ('Block the caterpillar and turn it into food', r'Pill|segmented-creature'),
    ('Raise and drain the nest water table', r'Rain|Water|Drown|PlaceDrop|FloodNest'),
    ('Fight, die and return as the player', r'YellowDeath|YellowBirth|YellowFight|StartAttack|AnimYellow|YellowDialog'),
    ('Recruit workers or request food', r'Recruit|EatMyFood|Troph|ForceMode|YellowCommand'),
    ('Lift, carry and drop food, eggs or rocks', r'MyFood|MyEgg|MyRock|MyObject|Lift|DropPebble|FindEgg|FindLife|IsThisEgg'),
    ('Dig from the surface, then leave the nest', r'EnterNest|ExitNest|DigMy|NewHole|IsItAHole|entrance-creation|exit-potential'),
    ('Build a controlled nest or surface encounter with Experimental tools', r'experiment|ExpTool|processExp|ExpAdd|ExpDig|FillDirt|ClearLife|SmoothMany|SmoothACell|GetSM|SetSM|IsValidSLoc'),
    ('Raid the other nest and fight its occupants', r'Fight|Raid|Steal|Defend|Attack|LostHead'),
    ('Grow brood and change colony allocation', r'Queen|Egg|Tail|caste|Nesting|reproductive|allocation|strategy'),
    ('Forage, feed and starve', r'Food|Forage|Starv|Feed|Hunger'),
    ('Follow trails or spread alarm', r'Scent|Smell|Alarm|Pheromon'),
    ('Dig tunnels and smooth terrain', r'Dig|Tunnel|Dirt|digging'),
    ('Track the yard animals', r'Bird|Dog|\b(?:Sim)?Cat|Sow|yard_creatures'),
    ('Grow and lose neighbouring colonies', r'SimColonies|yard-colonies|yard-view|yard_window'),
    ('Start a different world or patch', r'world[_-]generation|map_patches|game-type|RandWorld|SGRand|SGSRand|random'),
    ('Move ants between lists, modes and planes', r'list-slot|raw-mode|dead-ant-ring|ant_lists|surface_ants|black_nest|red[_-]initiator|red_nest|life_tiles|maps_lists'),
    ('Navigate as the player', r'yellow_ant|yellow_commands|player-|GotoMyAnt|CenterAnt'),
    ('Change view during an RNG-consuming redraw', r'Balloon|DrawRain|DrawPalps|edit_view'),
    ('Use menus, options, pause or a clock boundary', r'schedule|main|game_menu|game_events|game_session|timer|option-words|game-speed|tool-and-pause'),
    ('Scroll, inspect or dismiss a window', r'info_cards|map_scrolling|minimap|editor_menus|application_windows|map_window|view_commands|scenario_dialogs|view_dialog_helpers|OverlayInsideTiles'),
)
PRESENTATION = 'Scroll, inspect or dismiss a window'


def situation(row, machines):
    if row['kind'] == 'save_record':
        return SITUATIONS[0][0]
    record = row['registry_record']
    parts = record['pointer'].split('/')
    machine = machines.get((record['path'], parts[2]), '') if parts[1] == 'machines' else ''
    names = ' '.join(row['functions'])
    sources = ' '.join(sorted({Path(c['path']).stem for c in row['source_citations']}))
    for text in (machine, names, sources, row['kind']):
        for title, pattern in SITUATIONS:
            if re.search(pattern, text, re.I):
                return title
    return machine or sources or 'Unresolved situation'


def obstacle(row, title, commands, unreferenced):
    if row['functions'] and set(row['functions']) <= unreferenced and not commands:
        return 'no_known_path', 'No incoming call, tail call or code reference in the exported graph and only one source occurrence. Check indirect dispatch before ruling out execution.'
    if row['kind'] == 'save_record':
        return 'situation', 'Needs a verified save or load and a complete ordered transfer trace.'
    if title.startswith('Transfer into') and row['kind'] in ('function', 'random_draw'):
        return 'situation', 'Place queens and transfer into further house patches. The patch number selects the room generator.'
    if 'SpecialXfer' in row['functions']:
        return 'input', 'Relocation after death needs a Yard selection during the loss dialog.'
    if title == 'Hunt as the spider':
        return 'input', 'Life exchange is admitted. Spider walking, target selection and hunting controls are missing.'
    if set(row['functions']) & {'ClearLifeB', 'ClearLifeR', 'FillDirtB', 'FillDirtR'}:
        return 'input', 'Fill needs the alternate Experimental dig subtype or an Alt modifier. The current tool only excavates.'
    if title.startswith('Quit'):
        return 'input', 'The profile stops at a step boundary and has no quit, demo expiry or post-exit observation.'
    if title.startswith('Request a diagnostic') or commands and all(c.startswith(('cheat.', 'debug.')) for c in commands):
        return 'input', 'The catalogue lists diagnostic or cheat inputs, which logical-v2 does not admit.'
    if commands and set(commands) <= {'player.release', 'player.center', 'player.alarm_toggle', 'view.edit_scent',
                                     'dialog.cancel_popup', 'colony.health_warning', 'player.health_warning',
                                     'view.population', 'view.score', 'experiment.inspect'}:
        return 'input', 'The relevant catalogue control is outside the logical subset. See catalogue_handlers.'
    if title == PRESENTATION:
        return 'input', 'Requires additional window, popup or scrolling inputs.'
    if row['kind'] in ('transition', 'schedule'):
        if not any(c['direct'] and c['line'] and c.get('source_status') == 'current'
                   for c in row['source_citations']):
            return 'measurement', 'No current direct line for this rule. Bind the rule to a DOS instruction first.'
        return 'measurement', 'Needs a cited-line or transition witness in this situation. Entry alone cannot establish the rule.'
    if title.startswith('Raid'):
        return 'situation', 'Let red raiders reach the black nest. The scripted incursion currently sends black ants into red tunnels.'
    if title.startswith('Raise and drain'):
        return 'situation', 'Time another burst of rain with occupied lower tunnels, exits and the Yard view.'
    if title.startswith('Raise a swarm'):
        return 'situation', 'Keep Yard in mode 0 or 1 with queens in storage and an active swarm to exercise display-time draws.'
    if title.startswith('Grow and lose'):
        return 'situation', 'Continue across colony update cycles with both sides expanding. Full victory requires eviction and no remaining red colonies.'
    if title.startswith('Start a different'):
        return 'situation', 'Try another patch seed or transfer into a patch with different populations on both sides.'
    if title.startswith('Recruit workers'):
        return 'situation', 'Bring a hungry player into contact with a feeding worker or recruit in another task mode.'
    return 'situation', 'Script this situation or search another seed for the missing function or RNG path.'


def report(document, before, root=ROOT, functions=()):
    handlers = defaultdict(set)
    for command in read(root / CATALOGUE)['commands']:
        for handler in command['handlers']:
            handlers[handler['function']].add(command['id'])
    machines = {(path, str(i)): machine.get('id') or machine['name'] for path in MODELS
                for i, machine in enumerate(read(root / path)['machines'])}
    referenced = {ref['function_id'] for fn in functions for ref in fn['address_references']}
    # A data table can contain function pointers outside the exported
    # function-to-function graph. Conservatively retain every extra mention.
    mentions = Counter()
    for path in (root / 'src').rglob('*'):
        if path.suffix in ('.c', '.asm'):
            mentions.update(re.findall(r'\b[A-Za-z_]\w*', path.read_text(encoding='latin1')))
    unreferenced = {fn['name'] for fn in functions if not fn['callers'] and fn['id'] not in referenced
                    and mentions[fn['name']] == 1 and not mentions['_' + fn['name']]}
    for row in document['rows']:
        if row['kind'] == 'function' and row['status'] != 'not_executed':
            unreferenced.difference_update(row['functions'])
    groups = defaultdict(list)
    totals = {name: Counter() for name in ('all', *AREAS, 'unassigned')}
    for row in document['rows']:
        logical = [e['case_id'] for e in row['evidence'] if e['kind'] == 'logical_v2_dos']
        prior = before[row['id']]
        control = 'exact_scenario' if any(name.startswith('quick-') for name in logical) else prior
        for area in ['all', *(row['gameplay_areas'] or ['unassigned'])]:
            for stage, status in (('baseline', prior), ('with_quick', control), ('after', row['status'])):
                totals[area][stage + '_' + status] += 1
        if prior != 'not_executed':
            continue
        commands = sorted({c for name in row['functions'] for c in handlers[name]})
        title = situation(row, machines)
        reason, detail = obstacle(row, title, commands, unreferenced)
        groups[title, reason, detail].append(dict(id=row['id'], functions=row['functions'],
            areas=row['gameplay_areas'] or ['unassigned'], catalogue_handlers=commands, covered_by=logical))
    ranked = []
    for (title, reason, detail), rows in groups.items():
        pending = [row['id'] for row in rows if not row['covered_by']]
        quick = sum(not any(c.startswith('quick-') for c in r['covered_by']) for r in rows)
        ranked.append(dict(situation=title, reason=reason, detail=detail, before=len(rows), with_quick=quick,
                           after=len(pending), remaining=pending, rows=rows))
    rank = {'situation': 0, 'input': 1, 'measurement': 2, 'no_known_path': 3}
    ranked.sort(key=lambda g: (g['situation'] == PRESENTATION, rank[g['reason']], -g['with_quick'],
                               -g['before'], g['situation'], g['detail']))
    index = defaultdict(list)
    for number, group in enumerate(ranked, 1):
        group['rank'] = number
        by_area = defaultdict(list)
        for row in group['rows']:
            for area in row['areas']:
                by_area[area].append(row)
        for area, rows in sorted(by_area.items()):
            index[area].append(dict(rank=number, before=len(rows), after=sum(not r['covered_by'] for r in rows)))
    keys = [stage + '_' + status for stage in ('baseline', 'with_quick', 'after')
            for status in ('exact_scenario', 'not_executed')]
    return dict(scope='One group per baseline gap. Areas overlap. Handler links indicate possible commands, '
                      'not reachability. Rank by feasibility then gaps after Quick, presentation last. '
                      'Transitions need direct witnesses and SaveRec needs record traversal even if the input is added. '
                      'No known path does not prove impossibility.',
                counts={a: {k: c[k] for k in keys} for a, c in totals.items()}, by_subsystem=index, groups=ranked)


def write_summary(path, plan):
    lines = ['# Directed scenario coverage', '', plan['scope'], '',
             'Each pair is exact at scenario level / unexecuted. Baseline excludes logical-v2. '
             'Quick adds the eight controls. All includes the directed cases.', '',
             '| Subsystem | Baseline | Quick | All |', '|---|---:|---:|---:|']
    for area, counts in plan['counts'].items():
        pairs = [f"{counts[s + '_exact_scenario']} / {counts[s + '_not_executed']}"
                 for s in ('baseline', 'with_quick', 'after')]
        lines.append('| ' + ' | '.join([area, *pairs]) + ' |')
    lines += ['', '## Ranked situations', '', 'See scenario-gaps.json for row IDs, catalogue links, '
              'subsystem index and covering cases. Each count below is unexecuted.', '',
              '| Rank | Situation | Baseline | Quick | All | Remaining obstacle |', '|---:|---|---:|---:|---:|---|']
    for g in plan['groups']:
        detail = g['detail'] if g['after'] else 'Covered'
        lines.append(f"| {g['rank']} | {g['situation']} | {g['before']} | {g['with_quick']} | {g['after']} | {detail} |")
    atomic_write_text(path, '\n'.join(lines) + '\n')

