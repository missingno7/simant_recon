"""Classify the DOS function and data registries and project their dependency graph.

    python tools/semantic.py [--verify-fixups]

The generator joins canonical C references to decoded DOS call sites and relocated
operands within registered extents. It rebuilds the manifest's modules and binds
their OMF fixups, including offset-only fixups absent from the linked executable's
relocation table. --no-verify-fixups skips that rebuild. Computed targets are reported separately. An edge
denotes an observed static dependency; it does not prove execution on any path.
"""
from __future__ import annotations

import argparse
from collections import defaultdict, deque
from concurrent.futures import ThreadPoolExecutor
import json
from pathlib import Path
import re
import sys
import hashlib

import csrc
import dataref
import functions
import inventory
import match
import modules
import symbols
from capstone import Cs, CS_AC_READ, CS_AC_WRITE, CS_ARCH_X86, CS_MODE_16
from capstone.x86_const import X86_OP_IMM, X86_OP_MEM, X86_OP_REG

from lockfile import atomic_write_text

ROOT = functions.ROOT
OUTPUT = ROOT / "build/current/semantic"
OVERRIDES = ROOT / "evidence/semantic/classification-overrides.json"

DISPOSITIONS = {
    "core_simulation": ("reimplement_behaviour", "adapt_representation"),
    "world_generation": ("preserve_algorithm", "adapt_representation"),
    "ant_ai": ("preserve_algorithm", "adapt_representation"),
    "colony_management": ("reimplement_behaviour", "adapt_representation"),
    "strategic_yard": ("reimplement_behaviour", "adapt_representation"),
    "player_control": ("reimplement_behaviour", "adapt_representation"),
    "game_orchestration": ("reimplement_behaviour", "adapt_representation"),
    "tutorial_help": ("reimplement_behaviour", "adapt_representation"),
    "statistics_scoring": ("preserve_algorithm", "adapt_representation"),
    "resource_decoding": ("preserve_algorithm", "adapt_representation"),
    "persistence": ("preserve_algorithm", "adapt_representation"),
    "audio_logic": ("reimplement_behaviour", "adapt_representation"),
    "presentation_with_sim_effects": ("extract_side_effects", "extract_side_effects"),
    "pure_presentation": ("replace_modern", "replace_modern"),
    "historical_ui_window": ("replace_modern", "replace_modern"),
    "dos_platform": ("replace_modern", "replace_modern"),
    "hardware_specific": ("omit", "omit"),
    "compiler_runtime_linker": ("replace_modern", "replace_modern"),
    # The DOS body is empty: the entry returns without any effect, so its behaviour is
    # fully known. Its original role is not; the name stays address-based.
    "empty_entry": ("omit", "omit"),
    # Preserve the uncertainty. Migration must not silently discard these entries.
    "unknown": ("reimplement_behaviour", "adapt_representation"),
}
KINDS = {"calls", "writes", "reads", "RNG", "review"}
PRESENTATION = {"pure_presentation", "historical_ui_window", "presentation_with_sim_effects"}
SIMULATION = {"core_simulation", "world_generation", "ant_ai", "colony_management",
              "strategic_yard", "player_control", "game_orchestration",
              "statistics_scoring", "tutorial_help"}
OPAQUE = re.compile(r"^(?:f|o\d\d)_[0-9A-F]{4}_[0-9A-F]{4}$", re.I)
CODE_EDGES = {"call", "tail_call", "code_address", "callback"}

# Rules match descriptions of behaviour in the canonical module summaries. In mixed
# units this is only a seed. Writes, calls and reviewed exceptions are applied below.
SUMMARY_RULES = [
    (r"^Contains one empty|^Bundles ", "unknown", "mixed or unresolved role"),
    (r"planar |monochrome display|monochrome small map|256 colour display|vga|tandy|OPL2 registers|sound card DSP|CRTC|PSG style"
     r"|chip through|Probes available sound devices|graphics adapter|video BIOS",
     "hardware_specific", "legacy device or pixel format"),
    (r"Draws and updates the detailed ant view|renders the yard|Draws centred ribbon text"
     r"|Draws clipped lines|Draws screen rectangles|Measures and centres text|Fills a quadrilateral",
     "pure_presentation", "composes a display view"),
    (r"dialog waiting|map window events|small map window", "pure_presentation", "view or dialog support"),
    (r"DOS specific|jump entries into the memory manager",
     "dos_platform", "DOS configuration or memory indirection"),
    (r"speech balloon images", "pure_presentation", "constructs text balloon bitmaps"),
    (r"object cache lookup|Macintosh format bitmap fonts", "resource_decoding", "asset lookup or font decoding"),
    (r"random number generators", "core_simulation", "simulation random streams"),
    (r"saved games|save schema|file selector", "persistence", "save/load records or file selection"),
    (r"generates the yard|Builds house and yard patches|terrain builder",
     "world_generation", "constructs maps and starting state"),
    (r"yard simulation|moving surface creatures|swarms|yard creature", "strategic_yard",
     "yard or surface creature state"),
    (r"yellow ant commands|player yellow ant|editing tools|cheat key|experiment tool"
     r"|scent, editing, ant|colony control windows", "player_control", "applies player commands"),
    (r"tutorial lessons|information window", "tutorial_help", "lesson or information content"),
    (r"history window|history position|score and draws", "statistics_scoring", "history or scoring"),
    (r"selects colony strategy|Updates ant counts|caste population|caste and activity",
     "colony_management", "colony census or allocation"),
    (r"Advances ants|ant simulation|scans for prey|red colony initiator",
     "ant_ai", "ant movement, choices or interactions"),
    (r"Maintains surface, black nest|life and terrain|Updates colony scent|digs or smooths tunnels"
     r"|dead ant coordinate|ant lists|persistent patch transfer",
     "core_simulation", "simulation state, terrain or list maintenance"),
    (r"main game|game event dispatcher|game menu|new game and restores|application windows"
     r"|release version", "game_orchestration", "session, dispatch or lifecycle"),
    (r"MIDI|sound |digitized|AdLib|sample playback|sampled sound|voice backend|sample pointers",
     "audio_logic", "voices, sequencer or sound control"),
    (r"Decompresses|database|byte order|game string lists|bitmap fonts|prepared string list",
     "resource_decoding", "asset parsing, lookup or decoding"),
    (r"DOS specific|DOS mouse|BIOS|port input|EMS services|memory manager|allocat"
     r"|directory|directories and drives|memory per|debug entry",
     "dos_platform", "DOS services or memory model"),
    (r"menu bar|menus|window object|window resources|window events|window records"
     r"|window frames|window clipping|window zooming|window colour|window input"
     r"|text entry field|window clip|window icon|mouse position|window titles"
     r"|window master|per-window|clip list|confirmation questions",
     "historical_ui_window", "window toolkit or controls"),
    (r"draw|render|bitmap|view|cursor|pixel|glyph|animation|screen|font|intro|credits",
     "pure_presentation", "drawing or view state"),
]

rng_draw = re.compile(r"^(?:SRand(?:1|2|4|8|16|32|64|128|256)|SG[IS]?Rand|RRand|_rand)$")
rng_seed = re.compile(r"^(?:(?:Set|Get|Seed)[SR]Rand(?:Seed)?|_srand)$")
DISPLAY_VERB = re.compile(r"^(?:(?:win|yard|map|gfx|ui)_)?(?:Draw|Erase|Paint|Render|Display|"
                          r"Plot|Invert|Redraw|Show|Animate|Anim)", re.I)
# Simulation categories and ordinary command handlers may intentionally invoke
# presentation. Generic UI dispatch must not inherit simulation effects from commands.
COMMAND = re.compile(r"(?:^|_)(?:proc\w*Event|process\w*|DoEvent|.*Command\w*|"
                     r"YardArea|MapAreaEvent|menu_track\w*)$", re.I)


def address(row):
    return f"{row['unit']}:{row['seg']:04X}:{row['off']:04X}"


def linear(row):
    return row["seg"] * 16 + row["off"]


def read_json(path):
    def unique_fields(pairs):
        obj = dict(pairs)
        if len(obj) != len(pairs):
            raise ValueError(f"{path}: duplicate JSON field")
        return obj

    return json.loads(path.read_text(encoding="utf-8"), object_pairs_hook=unique_fields)


def classification(category, reason, *evidence, disposition=None, data=False):
    if category not in DISPOSITIONS or not reason.strip() or not set(evidence) <= KINDS or not evidence:
        raise ValueError(f"unclassified entry or invalid evidence: {category!r}, {reason!r}, {evidence!r}")
    disposition = disposition or DISPOSITIONS[category][int(data)]
    if disposition not in {d for pair in DISPOSITIONS.values() for d in pair}:
        raise ValueError(f"invalid disposition: {disposition}")
    return dict(category=category, disposition=disposition, reason=reason, evidence=list(evidence))


def module_seed(summary):
    for pattern, category, reason in SUMMARY_RULES:
        if re.search(pattern, summary, re.I):
            return category, reason
    return "unknown", "summary gives no single behavioural role"


class Graph:
    def __init__(self):
        self.edges = defaultdict(lambda: defaultdict(set))
        self.unresolved = defaultdict(set)

    def add(self, source, target, kind, evidence, site):
        self.edges[(source, target, kind)][evidence].add(site)

    def gap(self, source, reason, site):
        self.unresolved[(source, reason)].add(site)

    def records(self):
        return [
            dict(source=source, target=target, kind=kind,
                 evidence={tag: sorted(sites) for tag, sites in sorted(observations.items())})
            for (source, target, kind), observations in sorted(self.edges.items())
        ]


def backing_address(target, aliases, symbols):
    bases = {(r["seg"], r["off"] - a["offset"]) for a in aliases
             if a.get("kind") == "data" and a.get("target", "").lstrip("_") == target
             and isinstance(a.get("offset"), int) and a["offset"] >= 0
             and (r := symbols.get(a["alias"].lstrip("_")))}
    return bases.pop() if len(bases) == 1 else None


def file_definitions(program, manifest, syms):
    """Join the declaration census to placed PUBDEF and private CodeView offsets."""
    root = ROOT / "evidence/semantic/declarations"
    definitions = {d["symbol"]: d for d in read_json(root / "inventory.json")["declarations"]
                   if d["kind"] == "object" and d["role"] == "definition"
                   and d["scope"] == "file" and d["name"] not in syms["data"]}
    for key, group in read_json(root / "extents.json")["file_objects"].items():
        module = manifest["modules"][key]
        if (group["source_sha256"] != module["source_sha256"] or
                hashlib.sha256((ROOT / module["source"]).read_bytes()).hexdigest() != group["source_sha256"]):
            raise ValueError("stale file objects for " + key)
        for ident, view in group["objects"].items():
            decl = definitions.pop(ident)
            place = module["placements"][view["segment"]]
            if (decl["path"] != module["source"] or
                    not 0 <= view["offset"] < view["offset"] + view["bytes"] <= place["size"]):
                raise ValueError("invalid file object " + ident)
            yield dict(id=ident, name=decl["name"], seg=place["seg"], off=place["off"] + view["offset"],
                       registry="file_definition", module=key, view=view,
                       grounding="Canonical file definition within a manifest placement")
    # Source-owned communal backing a bank of registered interior slots.
    for ident, decl in definitions.items():
        base = backing_address(ident, program["aliases"], syms["data"])
        sizes = {c["length"] for m in program["modules"] if m["source"] == decl["path"]
                 for c in m.get("storage_contract", {}).get("communals", [])
                 if c["name"] == "_" + ident}
        if not base or len(sizes) != 1:
            raise ValueError("unplaced file object " + ident)
        yield dict(id=ident, name=decl["name"], seg=base[0], off=base[1],
                   registry="file_definition", view=dict(segment="communal", bytes=sizes.pop()),
                   grounding="Canonical communal and agreeing slot addresses in src/program.json")


def registry(program, manifest, syms, *, file_objects=False):
    claims = {address(claim): (key, claim) for key, module in manifest["modules"].items()
              for claim in module["claims"] if not modules.is_data_claim(claim)}
    reviewed = {row["function"] for row in program["semantics"]}
    by_module = {row["key"]: row for row in program["modules"]}
    if len(by_module) != len(program["modules"]):
        raise ValueError("duplicate canonical module")
    frame_modules = defaultdict(list)
    for key, module in manifest["modules"].items():
        unit, seg, origin = module["unit"], module["seg"], module.get("origin")
        lo, hi = modules.object_range(manifest, unit, seg, origin)
        frame_modules[unit, seg].append((lo, hi, key))
    code_names = {address(r): name for name, r in syms["code"].items() if "alias_of" not in r}
    rows, entries = {}, {}
    for row in functions.table()["functions"]:
        key = address(row)
        name = code_names.get(key, symbols.default_name(row["unit"], row["seg"], row["off"]))
        member = row.get("member")
        if member:
            name = next((entry["name"] for entry in row["entries"] if entry["off"] == row["off"]), member)
            module_key = None
        else:
            module_key = claims[key][0] if key in claims else next(
                (k for lo, hi, k in frame_modules[row["unit"], row["seg"]] if lo <= row["off"] < hi),
                None,
            )
        if key in rows or (not member and module_key not in by_module):
            raise ValueError(f"duplicate or unclassified function {key}")
        source = by_module[module_key]["source"] if module_key else None
        record = dict(id=key, name=name, unit=row["unit"], seg=row["seg"], off=row["off"],
                      size=row["size"], module=module_key, source=source,
                      source_proof="runtime_member" if member else "exact" if key in claims
                      else "behaviour_reviewed" if name in reviewed else "unverified")
        if member:
            record.update(library=row["library"], member=member, entries=row["entries"])
        rows[key] = record
        for off in [row["off"], *(e["off"] for e in row.get("entries", []))]:
            entries[(row["unit"], row["seg"] * 16 + off)] = key
    by_name = {}
    for name, record in {**syms["code"], **syms["runtime"]}.items():
        if record.get("kind") == "data":
            continue
        key = entries.get((record["unit"], linear(record)))
        if key:
            by_name[name] = key
            if name in syms["runtime"]:
                by_name.setdefault(match.c_name(name), key)
    for row in rows.values():
        by_name[row["name"]] = row["id"]

    data, aliases, at = {}, {}, defaultdict(list)
    for name, row in syms["data"].items():
        if "alias_of" in row:
            aliases[name] = row["alias_of"]
            continue
        data[name] = dict(id=name, name=name, seg=row["seg"], off=row["off"], registry="data")
        if row.get("grounding"):
            data[name]["grounding"] = row["grounding"]
        at[(row["seg"], row["off"])].append(name)
    for name, row in syms["runtime"].items():
        if row.get("kind") == "data":
            if name in data:
                raise ValueError(f"duplicate data name {name}")
            data[name] = dict(id=name, name=name, seg=row["seg"], off=row["off"],
                              registry="runtime", member=row["member"])
            at[(row["seg"], row["off"])].append(name)
    if file_objects:
        for row in file_definitions(program, manifest, syms):
            name = row["id"]
            if name in data or name in aliases:
                raise ValueError("duplicate file object " + name)
            data[name] = row
            # Keep the existing operand binding for registered interior
            # slots. Their source backing is joined by attach_storage_views.
            address_key = row["seg"], row["off"]
            if address_key not in at:
                at[address_key].append(name)
    for name, target in aliases.items():
        seen = {name}
        while target in aliases and target not in seen:
            seen.add(target)
            target = aliases[target]
        if target not in data:
            raise ValueError(f"unclassified data alias {name}: {target}")
        aliases[name] = target
    return rows, entries, by_name, data, aliases, at


def direct_id(expr):
    expr = csrc.strip_paren(expr)
    return expr.name if isinstance(expr, csrc.Id) else None


def source_body(graph, key, src, fn, by_name, data_names, pointers):
    """Report direct reads/writes; address escapes and pointer stores stay explicit."""
    local = {name for _, name in fn.params}
    local.update(d.name for node in csrc.walk(fn.body) if isinstance(node, csrc.Decl)
                 and node.storage != "extern" for d in node.decls if not d.is_func)

    def site(node):
        return src.text.count("\n", 0, node.s) + 1

    def expr(node, access="read"):
        if isinstance(node, csrc.Id):
            if node.name in data_names and node.name not in local:
                graph.add(key, data_names[node.name], access, "source", site(node))
            elif node.name in by_name and node.name not in local:
                graph.add(key, by_name[node.name], "code_address", "source", site(node))
            return
        if isinstance(node, csrc.Call):
            name = direct_id(node.f)
            if name in by_name and name not in local:
                graph.add(key, by_name[name], "call", "source", site(node))
            else:
                expr(node.f)
                if name is None or name in local or name in data_names:
                    graph.gap(key, "computed source call", site(node))
            for index, arg in enumerate(node.args):
                # Recognize the explicit destination of bulk memory operations.
                value = csrc.strip_paren(arg)
                while isinstance(value, csrc.Cast):
                    value = csrc.strip_paren(value.x)
                if index == 0 and name in {"memset", "_fmemset", "memcpy", "_fmemcpy", "memmove",
                                            "_fmemmove"}:
                    if isinstance(value, csrc.Unary) and value.op == "&":
                        expr(value.x, "write")
                    elif direct_id(value) in data_names and direct_id(value) not in pointers:
                        expr(value, "write")
                expr(arg)
            return
        if isinstance(node, csrc.Assign):
            expr(node.l, "write")
            if node.op != "=":
                expr(node.l)
            expr(node.r)
            return
        if isinstance(node, (csrc.Unary, csrc.Post)):
            if node.op == "sizeof":
                return
            if node.op in {"++", "--"}:
                expr(node.x, "write")
            if node.op == "&":
                expr(node.x, "address")
                return
            if node.op == "*" and access == "write":
                graph.gap(key, "store through pointer", site(node))
            expr(node.x)
            return
        if isinstance(node, csrc.Member) and node.op == "->":
            if access == "write":
                graph.gap(key, "store through pointer", site(node))
            expr(node.x)
            return
        if isinstance(node, csrc.Index) and direct_id(node.a) in pointers:
            if access == "write":
                graph.gap(key, "store through pointer", site(node))
            expr(node.a)
            expr(node.i)
            return
        if isinstance(node, (csrc.Paren, csrc.Member, csrc.Index)):
            expr(node.a if isinstance(node, csrc.Index) else node.x, access)
            if isinstance(node, csrc.Index):
                expr(node.i)
            return
        for child in node.children():
            expr(child)

    expr(fn.body)


def global_pointers(src, data_names):
    """Collect scalar pointer declarations to distinguish p[i] from array[i]."""
    starts = True
    depth = 0
    pointers = set()
    for index, token in enumerate(src.sig):
        if starts and depth == 0 and token.kind == "id" and token.text != "typedef":
            parser = csrc.Parser(src, src.sig)
            parser.i = index
            try:
                declaration = parser.declaration()
            except csrc.ParseError:
                pass
            else:
                pointers.update(d.name for d in declaration.decls
                                if d.name in data_names and d.is_pointer and not d.is_array)
        if token.kind == "op":
            depth += int(token.text == "{") - int(token.text == "}")
        starts = depth == 0 and token.kind == "op" and token.text in {";", "}"}
    return pointers


def scan_source(graph, program, rows, by_name, data_names):
    parsed_units = []
    typedefs = set()
    for path in (ROOT / "include").rglob("*.h"):
        try:
            typedefs.update(csrc.Source(path.read_text(encoding="latin1")).typedefs)
        except csrc.ParseError:
            continue
    for key, module in program.items():
        if module["lang"] != "c":
            continue
        raw = (ROOT / module["source"]).read_text(encoding="latin1")
        group = [row for row in rows.values() if row["module"] == key]
        if not group:
            continue
        src = csrc.Source(raw)
        src.typedefs.update(typedefs)
        local_names = {**data_names, **{name.split("::", 1)[1]: name for name in data_names
                                      if name.startswith(module["source"] + "::")}}
        pointers = global_pointers(src, local_names)
        try:
            parsed = {fn.name: fn for fn in src.functions()}
        except csrc.ParseError:
            parsed = {}
        bodies = {}
        for row in group:
            ident = row["id"]
            try:
                fn = parsed.get(row["name"]) or src.function(row["name"])
            except (KeyError, csrc.ParseError):
                graph.gap(ident, "C body unavailable to source parser; DOS scan used", 0)
                continue
            row["source_line"] = raw.count("\n", 0, fn.body.s) + 1
            row["source_empty"] = not fn.body.items
            bodies[ident] = fn
            source_body(graph, ident, src, fn, by_name, local_names, pointers)
        parsed_units.append((module["source"], src, bodies))
    return parsed_units


def scan_callbacks(graph, parsed_units, program, rows, by_name, data_names, data):
    """Union of established callback bindings, not a feasible runtime call trace.

    Follow C initializers, function-address stores and callback parameters passed
    at direct call sites (including setter forwarding). Do not infer a target
    just because a function address escaped. Keep computed-transfer gaps: these
    sets are evidence of possible targets, not proof of pointer-alias closure.
    """
    bindings = defaultdict(lambda: defaultdict(set))
    flows, invocations = [], []
    all_bodies = {key: fn for _, _, bodies in parsed_units for key, fn in bodies.items()}
    # csrc's ordinary parameter-name heuristic sees the last identifier in a
    # nested function-pointer prototype. Recover the declarator's *hook name,
    # not the callback's final argument (e.g. "type" in db_set_recall_hook).
    parameters = {key: [(m[1] if (m := re.search(r"\(\s*(?:\w+\s+)*\*\s*(\w+)\s*\)", typ)) else name)
                        for typ, name in fn.params] for key, fn in all_bodies.items()}

    def base(node):
        node = csrc.strip_paren(node)
        if isinstance(node, csrc.Id):
            return node.name
        if isinstance(node, (csrc.Cast, csrc.Unary)):
            return base(node.x) if not isinstance(node, csrc.Unary) or node.op in {"*", "&"} else None
        if isinstance(node, csrc.Index):
            return base(node.a)
        return None

    def bind(slot, target, site):
        bindings[slot][target].add(site)

    for path, src, bodies in parsed_units:
        # Parse only top-level declarations; strings/comments and function-local
        # initializers cannot supply a binding for a global with the same name.
        depth, starts = 0, True
        globals_ = {}
        for index, token in enumerate(src.sig):
            if starts and depth == 0 and token.kind == "id" and token.text != "typedef":
                parser = csrc.Parser(src, src.sig)
                parser.i = index
                try:
                    declaration = parser.declaration()
                except csrc.ParseError:
                    pass
                else:
                    for d in declaration.decls:
                        if d.is_func and d.init is None:
                            continue
                        globals_[d.name] = data_names.get(d.name, (path if declaration.storage == "static" else "global", d.name))
                        if d.init is None:
                            continue
                        # InitList is intentionally opaque in csrc. Inspect its
                        # significant tokens, never strings or comment text.
                        for token_ in src.sig:
                            if d.init.s <= token_.s < d.init.e and token_.kind == "id" and token_.text in by_name:
                                bind(globals_[d.name], by_name[token_.text],
                                     f"{path}:{src.text.count(chr(10), 0, token_.s) + 1}")
            if token.kind == "op":
                depth += int(token.text == "{") - int(token.text == "}")
            starts = depth == 0 and token.kind == "op" and token.text in {";", "}"}
        for key, fn in bodies.items():
            params = set(parameters[key])
            locals_ = params | {d.name for node in csrc.walk(fn.body) if isinstance(node, csrc.Decl)
                                and node.storage != "extern" for d in node.decls}

            def slot(node):
                name = base(node)
                if name is None:
                    return None
                return (key, name) if name in locals_ else globals_.get(name, data_names.get(name))

            def transfer(dest, value, site):
                candidate = csrc.strip_paren(value)
                while isinstance(candidate, csrc.Cast) or isinstance(candidate, csrc.Unary) and candidate.op == "&":
                    candidate = csrc.strip_paren(candidate.x)
                name = direct_id(candidate)
                if name in by_name and name not in locals_:
                    bind(dest, by_name[name], site)
                elif slot(value) is not None:
                    flows.append((dest, slot(value), site))

            for node in csrc.walk(fn.body):
                site = f"{path}:{src.text.count(chr(10), 0, node.s) + 1}"
                if isinstance(node, csrc.Assign) and node.op == "=" and slot(node.l) is not None:
                    transfer(slot(node.l), node.r, site)
                elif isinstance(node, csrc.Call):
                    name = direct_id(node.f)
                    if name in by_name and name not in locals_:
                        for index, arg in enumerate(node.args):
                            callee = all_bodies.get(by_name[name])
                            if callee is not None and index < len(parameters[by_name[name]]):
                                transfer((by_name[name], parameters[by_name[name]][index]), arg, site)
                    elif slot(node.f) is not None:
                        invocations.append((key, slot(node.f), site))

    # The four DOS raster tables have the same proven 25-far-pointer ABI.
    # gfx_install_driver_callbacks copies 50 words to the slot array beginning
    # at gfx_set_attributes_hook. Resolve its entries from symbolic assembly,
    # rather than duplicating a second list of backend functions here.
    start = data["gfx_set_attributes_hook"]
    slots = {r["off"] - start["off"]: name for name, r in data.items()
             if r.get("registry") != "file_definition" and r["seg"] == start["seg"]
             and 0 <= r["off"] - start["off"] < 100}
    asm_units = []
    copier_path = "src/platform/video/bios_bitmap.asm"
    copier = (ROOT / copier_path).read_text(encoding="latin1")
    copier_match = re.search(r"^_gfx_install_driver_callbacks\s+proc\s+far\s*\n\s*push ds\s*\n\s*push di\s*\n\s*mov ax, es\s*\n\s*les di, dword ptr _gfx_callback_table_pointer\s*\n\s*mov ds, ax\s*\n\s*mov cx, 32h\s*\n\s*rep movsw", copier, re.M | re.I)
    table_base = re.search(r"^_gfx_callback_table_pointer\s+dd\s+_gfx_set_attributes_hook\b", copier, re.M)
    if program and (copier_match is None or table_base is None):
        raise ValueError("raster callback copy ABI changed; review its source/destination and 25-entry extent")
    for module in program.values():
        if module["lang"] != "asm":
            continue
        path = module["source"]
        raw = (ROOT / path).read_text(encoding="latin1")
        asm_units.append((path, raw))
        for table in re.finditer(r"^DispatchS\d+\s+label\s+dword\s*\n((?:\s*dd\s+_\w+\s*\n){25})", raw, re.M | re.I):
            targets = re.findall(r"\bdd\s+_(\w+)", table[1], re.I)
            for index, target in enumerate(targets):
                if target not in by_name:
                    raise ValueError(f"unbound raster callback in {path}: {index}: {target}")
                if index * 4 in slots:
                    bind(slots[index * 4], by_name[target], f"{path}:{raw.count(chr(10), 0, table.start()) + index + 2}")
                    bind(slots[index * 4], by_name[target], f"{copier_path}:{copier.count(chr(10), 0, copier_match.start()) + 1}")
        # Named near/far callback tables (line driver and sample output pointers).
        for table in re.finditer(r"^_(\w+)\s+d[dw]\s+([^;\n]+)", raw, re.M | re.I):
            name = data_names.get(table[1])
            if name is not None:
                for target in re.findall(r"_(\w+)", table[2]):
                    if target in by_name:
                        bind(name, by_name[target], f"{path}:{raw.count(chr(10), 0, table.start()) + 1}")
        # Known pointer-to-pointer copies are an explicit assembly dataflow rule.
        if path == "src/graphics/lines.asm":
            copy = re.search(r"mov ax, word ptr \[bx\+_gfx_buffer_line_draw_table\]\s*\n\s*mov word ptr _gfx_buffer_line_draw_pointer, ax", raw)
            if copy is None:
                raise ValueError("line callback table-to-pointer copy changed")
            flows.append(("gfx_buffer_line_draw_pointer", "gfx_buffer_line_draw_table",
                          f"{path}:{raw.count(chr(10), 0, copy.start()) + 1}"))
    changed = True
    while changed:
        changed = False
        for dest, source, site in flows:
            for target, sites in list(bindings[source].items()):
                before = len(bindings[dest][target])
                bindings[dest][target].update(sites | {site})
                changed |= len(bindings[dest][target]) != before
    for path, raw in asm_units:
        for proc in re.finditer(r"^_(\w+)\s+proc\b.*?^_\1\s+endp", raw, re.M | re.S | re.I):
            if proc[1] not in by_name:
                continue
            for call in re.finditer(r"^\s*(?:call|jmp)\s+(?:dword|word)\s+ptr\s+([^;\n]+)", proc[0], re.M | re.I):
                for name in re.findall(r"_(\w+)", call[1]):
                    if name in data_names:
                        invocations.append((by_name[proc[1]], data_names[name],
                                            f"{path}:{raw.count(chr(10), 0, proc.start() + call.start()) + 1}"))
    for caller, slot, site in invocations:
        for target, registrations in sorted(bindings[slot].items()):
            graph.add(caller, target, "callback", "callback_invocation", site)
            for registration in registrations:
                graph.add(caller, target, "callback", "callback_binding", registration)


def scan_save_records(graph, data, data_names, code_names):
    """Project the SaveRec pointer indirection using the DOS acceptance parser."""
    sys.path.insert(0, str(ROOT))
    from dos.acceptance import save_schema

    for index, _, size, _, expression in save_schema():
        match_offset = re.fullmatch(r"\((\w+) \+ (\d+)\)", expression)
        name, extra = (match_offset[1], int(match_offset[2])) if match_offset else (expression, 0)
        target = data_names.get(name)
        if target is None:
            graph.gap(code_names["LoadGame"], "save record has no registered base symbol", index)
            continue
        data[target].setdefault("save_records", []).append({"index": index, "offset": extra, "bytes": size})
        for fn, kind in (("LoadGame", "write"), ("SaveGame", "read")):
            graph.add(code_names[fn], target, kind, "save_record", index)


def dos_sites(inv, entries, rows):
    """Keep recursive-descent entries inside their registered extent, including
    public and internal entry points of each runtime member."""
    owners = defaultdict(list)
    member_spans = [(linear(row), linear(row) + row["size"], key)
                    for key, row in rows.items() if "member" in row]
    for (unit, pc), owner in inv.insn_owner.items():
        key = entries.get(owner)
        if key is None and unit == "root" and pc >= inventory.MSC_TEXT_SEG * 16:
            key = next((k for lo, hi, k in member_spans if lo <= pc < hi), None)
        if key and linear(rows[key]) <= pc < linear(rows[key]) + rows[key]["size"]:
            owners[key].append(pc)
    return owners


def access_kinds(insn, op):
    if insn.mnemonic == "lea":
        return ("address",)
    flags = op.access
    if not flags and insn.mnemonic in {"lds", "les", "bound"}:
        flags = CS_AC_READ
    return tuple(kind for flag, kind in ((CS_AC_READ, "read"), (CS_AC_WRITE, "write")) if flags & flag)


def scan_dos(graph, rows, entries, at):
    inv = inventory.Inventory().run()
    owners = dos_sites(inv, entries, rows)
    md = Cs(CS_ARCH_X86, CS_MODE_16)
    md.detail = True
    dg, dg_reloc = dataref.dgroup_bytes()
    far_sites = {}
    for unit, site, target_unit, target, kind in inv.call_sites:
        if kind != "near_call" and target_unit:
            far_sites[(unit, site)] = (target_unit, target, kind)
    instructions = defaultdict(dict)
    for key, row in rows.items():
        unit, seg = row["unit"], row["seg"]
        binary = inv.units[unit]
        relocs = binary.reloc_sites
        for pc in sorted(owners[key]):
            insn = next(md.disasm(binary.data[pc - binary.base:pc - binary.base + 16], pc), None)
            if insn is not None:
                instructions[key][pc] = insn
        if not instructions[key]:
            # The inventory stops before the root hook thunks. A registered
            # one-instruction tail jump can still be resolved from its relocation.
            pc = linear(row)
            payload = binary.data[pc - binary.base:pc - binary.base + row["size"]]
            insn = next(md.disasm(payload, pc), None)
            if insn is not None and insn.mnemonic == "ljmp" and insn.size == row["size"]:
                instructions[key][pc] = insn
            else:
                graph.gap(key, "no reachable DOS instructions assigned to entry", row["off"])
        for pc, insn in instructions[key].items():
            site = pc - seg * 16
            target = None
            if insn.bytes[0] in {0x9A, 0xEA} and insn.mnemonic in {"lcall", "ljmp"}:
                resolved = far_sites.get((unit, pc))
                if resolved:
                    target = entries.get(resolved[:2])
                elif insn.bytes[0] == 0xEA and pc + 3 in relocs:
                    off = binary.word(pc + 1)
                    frame = relocs[pc + 3]
                    target_unit, target_linear, _ = inv.resolve_far(unit, frame, off)
                    target = entries.get((target_unit, target_linear))
                if target:
                    graph.add(key, target, "call" if insn.bytes[0] == 0x9A else "tail_call", "dos_relocation", site)
                else:
                    graph.gap(key, "unresolved DOS far transfer", site)
            elif insn.mnemonic in {"call", "jmp"} and insn.operands[0].type == X86_OP_IMM:
                target_linear = seg * 16 + ((insn.operands[0].imm - seg * 16) & 0xFFFF)
                target = entries.get((unit, target_linear))
                if target and (insn.mnemonic == "call" or target != key):
                    graph.add(key, target, "call" if insn.mnemonic == "call" else "tail_call",
                              "dos_direct", site)
                elif insn.mnemonic == "call":
                    graph.gap(key, "unregistered DOS near call target", site)
            elif insn.mnemonic in {"call", "lcall", "ljmp"}:
                graph.gap(key, "computed DOS transfer", site)
        tables = inv.funcs.get((unit, linear(row)), {}).get("jump_tables", [])
        scan_memory(graph, key, row, binary, instructions[key], tables, dg, dg_reloc, at)
    return instructions


def scan_memory(graph, key, row, binary, instructions, tables, dg, dg_reloc, at):
    """Track only segment values that agree along all observed control-flow paths.
    DGROUP CONST indirections and relocated immediates use dataref's DOS model."""
    base = row["seg"] * 16
    entries = [base + row["off"], *(base + e["off"] for e in row.get("entries", []))]
    frames = {pc: {"ds": dataref.DGROUP} for pc in entries if pc in instructions}
    pending = deque(frames)
    switch_targets = {
        table["site"]: [base + binary.word(table["table"] + 2 * i) for i in range(table["count"])]
        for table in tables
    }

    def address_of(insn, op, state):
        regs = [insn.reg_name(reg) for reg in (op.mem.base, op.mem.index) if reg]
        seg = insn.reg_name(op.mem.segment) if op.mem.segment else "ss" if "bp" in regs else "ds"
        return (row["seg"] if seg == "cs" else state.get(seg)), op.mem.disp & 0xFFFF

    def static_address(insn, op, state):
        if op.type == X86_OP_MEM and not (op.mem.base or op.mem.index):
            return address_of(insn, op, state)
        return None, None

    while pending:
        pc = pending.popleft()
        insn, state = instructions[pc], frames[pc]
        after = dict(state)
        mnemonic, ops = insn.mnemonic, insn.operands
        for reg in insn.regs_access()[1]:
            name = insn.reg_name(reg)
            after.pop(name, None)
            if name in {"al", "ah", "bl", "bh", "cl", "ch", "dl", "dh"}:
                after.pop(name[0] + "x", None)
        if mnemonic == "mov" and len(ops) == 2 and ops[0].type == X86_OP_REG and ops[0].size == 2:
            dest, src = insn.reg_name(ops[0].reg), ops[1]
            frame, off = static_address(insn, src, state)
            if src.type == X86_OP_REG and insn.reg_name(src.reg) in state:
                after[dest] = state[insn.reg_name(src.reg)]
            elif src.type == X86_OP_IMM and pc + insn.imm_offset in binary.reloc_sites:
                after[dest] = binary.reloc_sites[pc + insn.imm_offset]
            elif frame == dataref.DGROUP and off in dg_reloc:
                after[dest] = int.from_bytes(dg[off:off + 2], "little")
        elif mnemonic.startswith(("call", "lcall")) or mnemonic == "int":
            after = {reg: value for reg, value in after.items() if reg == "ds"}
        branch = mnemonic.startswith(("j", "loop"))
        targets = list(switch_targets.get(pc, ()))
        if branch and ops and ops[0].type == X86_OP_IMM and mnemonic != "ljmp":
            targets.append(base + ((ops[0].imm - base) & 0xFFFF))
        if mnemonic not in {"jmp", "ljmp", "ret", "retf", "iret"}:
            targets.append(pc + insn.size)
        for target in targets:
            if target not in instructions:
                continue
            before = frames.get(target)
            joined = (after if before is None else {reg: value for reg, value in before.items()
                                                    if after.get(reg) == value})
            if before != joined:
                frames[target] = joined
                pending.append(target)
    for pc, insn in instructions.items():
        state = frames.get(pc)
        if state is None:
            continue
        for op in insn.operands:
            if op.type != X86_OP_MEM:
                continue
            frame, off = address_of(insn, op, state)
            names = at.get((frame, off), [])
            # A zero displacement with a register is an arbitrary pointer, never
            # evidence of the object at offset zero. Indexed array bases are used
            # only when source or fixups can supply their symbolic identity.
            if len(names) == 1 and not (op.mem.base or op.mem.index):
                for kind in access_kinds(insn, op):
                    graph.add(key, names[0], kind, "dos_operand", pc - base)


def fixup_code_id(code_names, target):
    # Fixups carry OBJ spellings. _font_FontHeight calls the C wrapper
    # font_FontHeight, while __font_FontHeight calls the helper taking a font.
    # Retain exact public lookup for runtime symbols without a C spelling.
    return code_names.get(match.c_name(target)) or code_names.get(target)


def verified_fixups(graph, instructions, rows, data_names, code_names, at, program, manifest, jobs):
    """Reuse the same manifest placements and exact binder as validation."""
    def rebuild(item):
        module_key, module = item
        canonical = program[module_key]
        collected = {}
        result = modules.verify_module(
            (ROOT / module["source"]).read_bytes().decode("latin1"), module, module["claims"],
            collect=collected, man=manifest,
            code_references=canonical.get("owned_code_references"),
            data_frame_references=canonical.get("data_frame_references"),
        )
        if not result["compile_ok"]:
            raise ValueError(f"{module_key}: fixup rebuild failed: {result['log']}")
        code = [bound for bound in collected.get("code", []) if not modules.is_data_claim(bound)]
        if {c["name"] for c in module["claims"] if not modules.is_data_claim(c)} != {c["name"] for c in code}:
            raise ValueError(f"{module_key}: missing manifest claim in fixup rebuild")
        for bound in code:
            if not bound["exact"]:
                raise ValueError(f"{module_key}: {bound['name']} fixup proof failed: "
                                 f"{result['claims'][bound['name']]['reasons']}")
        return module["placements"], code

    units = [(key, module) for key, module in manifest["modules"].items()
             if any(not modules.is_data_claim(c) for c in module["claims"])]
    with ThreadPoolExecutor(max_workers=jobs) as pool:
        verified = list(pool.map(rebuild, units))
    for placements, code in verified:
        for bound in code:
            key = code_names[bound["name"]]
            nodes = instructions[key]
            covering = {pc + i: insn for pc, insn in nodes.items() for i in range(insn.size)}
            for fixup in bound["fixups"]:
                pc = bound["linear"] + fixup["at"]
                insn = covering.get(pc)
                if insn is None:
                    continue
                target = fixup["target"]
                site = insn.address - rows[key]["seg"] * 16
                if fixup["kind"] == "code":
                    id_ = fixup_code_id(code_names, target)
                    if id_ is not None:
                        kind = {0xE8: "call", 0x9A: "call", 0xE9: "tail_call",
                                0xEB: "tail_call", 0xEA: "tail_call"}.get(insn.bytes[0], "code_address")
                        graph.add(key, id_, kind, "bound_fixup", site)
                elif fixup["kind"] in {"data", "placed", "own"}:
                    name = data_names.get(target) or data_names.get(match.c_name(target))
                    mem = [op for op in insn.operands if op.type == X86_OP_MEM]
                    offset_fixup = fixup["loc"] in {"offset16", "loader-offset16"}
                    memory_operand = (offset_fixup and insn.disp_size and len(mem) == 1
                                      and insn.address + insn.disp_offset == pc)
                    placement = placements.get(target) if fixup["kind"] == "placed" else None
                    if placement and offset_fixup:
                        offset = int.from_bytes(insn.bytes[pc - insn.address:pc - insn.address + 2], "little")
                        start = placement["off"]
                        if start <= offset < start + placement["size"]:
                            names = at.get((placement["seg"], offset), [])
                            name = names[0] if len(names) == 1 else None
                    elif fixup["kind"] == "own" and memory_operand and rows[key]["unit"] == "root":
                        if insn.reg_name(mem[0].mem.segment) == "cs":
                            names = at.get((rows[key]["seg"], mem[0].mem.disp & 0xFFFF), [])
                            name = names[0] if len(names) == 1 else None
                    if name is None:
                        continue
                    if memory_operand:
                        for kind in access_kinds(insn, mem[0]):
                            graph.add(key, name, kind, "bound_fixup", site)
                    else:
                        graph.add(key, name, "address", "bound_fixup", site)

def outgoing(graph, *, include_callbacks=False):
    calls, reads, writes, users = (defaultdict(set) for _ in range(4))
    for source, target, kind in graph.edges:
        if kind in {"call", "tail_call"} or include_callbacks and kind == "callback":
            calls[source].add(target)
        if kind in {"read", "write", "address"}:
            users[target].add(source)
        if kind == "read":
            reads[source].add(target)
        if kind == "write":
            writes[source].add(target)
    return calls, reads, writes, users


def apply_overrides(records, overrides, *, data=False):
    source_hashes = {}
    for key, override in overrides.items():
        if key not in records:
            raise ValueError(f"override names an absent entry: {key}")
        if set(override) - {"category", "disposition", "reason", "evidence", "resolve", "review_source", "scenario_exclusion"}:
            raise ValueError(f"invalid override fields for {key}")
        row = records[key]
        if "scenario_exclusion" in override:
            if data or override["scenario_exclusion"] != "unreferenced_far_entry" or "review_source" not in override:
                raise ValueError(f"invalid scenario exclusion for {key}")
            row["scenario_exclusion"] = override["scenario_exclusion"]
        if "review_source" in override:
            review = override["review_source"]
            path = ROOT / review["path"]
            if not path.resolve().is_relative_to(ROOT.resolve()):
                raise ValueError(f"classification review outside repository: {key}")
            if path not in source_hashes:
                source_hashes[path] = hashlib.sha256(path.read_bytes()).hexdigest()
            if source_hashes[path] != review["sha256"]:
                raise ValueError(f"stale classification review for {key}: {review['path']}")
            row["review_source"] = review
        row.update(classification(override["category"], override["reason"], *override["evidence"],
                                  disposition=override.get("disposition"), data=data))
        row["classification_basis"] = "reviewed_override"
        row.pop("unknown_resolution", None)
        if override.get("resolve"):
            row["unknown_resolution"] = override["resolve"]


def classify_functions(rows, modules_by_key, calls, reads, writes, overrides):
    for key, row in rows.items():
        name = row["name"]
        if "member" in row:
            category, reason = "compiler_runtime_linker", "located MSC runtime library member"
        else:
            module = modules_by_key[row["module"]]
            category, reason = module_seed(module["summary"])
        evidence = ["review"]
        basis = "runtime_member" if "member" in row else "module_summary"
        callees = {rows[id_]["name"] for id_ in calls[key]}
        app_display = (category not in {"hardware_specific", "compiler_runtime_linker", "dos_platform"}
                       and not COMMAND.search(name))
        draws = any(DISPLAY_VERB.match(n) or n.startswith(("hanim_", "GBitBlt", "GRect"))
                    for n in callees)
        if app_display and DISPLAY_VERB.match(name) and (draws or category == "pure_presentation"):
            category, reason = "pure_presentation", "draws or composes a display view"
            basis = "function_dependencies"
            evidence = ["calls"] if draws else ["review"]
        if category != "compiler_runtime_linker" and (rng_draw.fullmatch(name) or rng_seed.fullmatch(name)):
            category, reason = "core_simulation", "simulation random stream primitive"
            basis, evidence = "function_behaviour", ["RNG"]
        if COMMAND.search(name) and category == "pure_presentation":
            category, reason = "player_control", "dispatches input or applies a view action"
            basis, evidence = "function_dependencies", ["calls"]
        if OPAQUE.fullmatch(name) and row.get("source_empty"):
            category, reason = "empty_entry", "empty DOS entry without effect; original role unknown"
            basis, evidence = "function_behaviour", ["review"]
        if category == "unknown":
            row["unknown_resolution"] = ("Trace inputs, outputs and all callers of this DOS entry, "
                                         "including dispatch slots, to identify its observable role.")
            if row.get("source_empty"):
                row["unknown_resolution"] = ("Check callback slots and callers, or find a DOS-checked "
                                             "cross-version correspondence that establishes the omitted role.")
            if reads[key] or writes[key]:
                row["unknown_resolution"] = ("Establish the role of the globals read or written "
                                             "and verify their consumers in DOS.")
        row.update(classification(category, reason, *evidence), classification_basis=basis)
    apply_overrides(rows, overrides)


def classify_data(data, rows, reads, writes, users, overrides, manifest, program):
    writers = defaultdict(set)
    readers = defaultdict(set)
    for source, objects in writes.items():
        for name in objects:
            writers[name].add(source)
    for source, objects in reads.items():
        for name in objects:
            readers[name].add(source)

    runtime_spans = [(span["linear"], span["linear"] + span["size"], member["member"])
                     for member in manifest["runtime"]["data_members"] for span in member["data_segments"]]
    definitions = {}
    for module in program.values():
        contract = module.get("storage_contract", {})
        for symbol in contract.get("publics", []) + contract.get("communals", []):
            definitions[match.c_name(symbol["name"])] = module

    def roles(function_ids):
        return {("pure_presentation" if rows[source]["category"] == "presentation_with_sim_effects"
                 else rows[source]["category"]) for source in function_ids} - {"persistence"}

    for name, row in data.items():
        writer_roles = roles(writers[name])
        reader_roles = roles(readers[name])
        # A loader may initialise any state. A renderer may cache derived state.
        # Neither is sufficient to overrule a gameplay owner.
        gameplay_writers = writer_roles & SIMULATION
        presentation_roles = writer_roles & PRESENTATION
        substantive = writer_roles - {"unknown", "persistence", "game_orchestration"}
        evidence, basis = ["review"], "unresolved"
        category = "unknown"
        placed = next((member for start, stop, member in runtime_spans if start <= linear(row) < stop), None)
        if row["registry"] == "runtime" or placed:
            category, reason = "compiler_runtime_linker", "within located runtime data placement"
            basis = "runtime_member"
            row.setdefault("member", placed)
        elif len(gameplay_writers) == 1 and not presentation_roles:
            category, = gameplay_writers
            reason, basis, evidence = "written by one gameplay domain", "function_dependencies", ["writes"]
        elif len(gameplay_writers) > 1 and not presentation_roles:
            category, reason = "core_simulation", "shared state written by gameplay domains"
            basis, evidence = "function_dependencies", ["writes"]
        elif len(substantive) == 1:
            category, = substantive
            reason, basis, evidence = "written by one behavioural domain", "function_dependencies", ["writes"]
        elif writer_roles and len(writer_roles) == 1 and "unknown" not in writer_roles:
            category, = writer_roles
            reason, basis, evidence = "written by one behavioural domain", "function_dependencies", ["writes"]
        elif not writer_roles and len(reader_roles) == 1 and "unknown" not in reader_roles:
            category, = reader_roles
            reason, basis, evidence = "read by one behavioural domain", "function_dependencies", ["reads"]
        elif not writer_roles and not reader_roles and len(roles(users[name])) == 1 and "unknown" not in roles(users[name]):
            category, = roles(users[name])
            reason, basis = "address used by one behavioural domain", "function_dependencies"
        elif name in definitions and module_seed(definitions[name]["summary"])[0] != "unknown":
            module = definitions[name]
            category, reason = module_seed(module["summary"])
            basis = "storage_contract_summary"
            row["storage_source"] = module["source"]
        else:
            reason = "mixed users without a proven state role" if users[name] else "no bound users in static scan"
            row["unknown_resolution"] = (
                "Trace initialization and stores through pointers, then determine which consumers use the value."
                if users[name] else "Locate an exact DOS operand, fixup or table slot naming this address, "
                "then follow the owning object's accesses."
            )
        row.update(classification(category, reason, *evidence, data=True), classification_basis=basis)
    apply_overrides(data, overrides, data=True)


def reverse_paths(calls, roots, allowed=None):
    """Shortest static witness from each caller to one of the requested roots."""
    parents = defaultdict(set)
    for caller, targets in calls.items():
        for target in targets:
            parents[target].add(caller)
    paths = {root: [root] for root in sorted(roots)}
    pending = deque(paths)
    while pending:
        target = pending.popleft()
        for parent in sorted(parents[target]):
            if parent not in paths and (allowed is None or parent in allowed):
                paths[parent] = [parent, *paths[target]]
                pending.append(parent)
    return paths


def apply_presentation_effects(rows, data, calls, reads, writes):
    presentation = {key for key, row in rows.items() if row["category"] in PRESENTATION}
    state = {name for name, row in data.items() if row["category"] in SIMULATION}
    observed_state = state | {name for name, row in data.items() if "save_records" in row}
    draw_rng = {key for key, row in rows.items() if rng_draw.fullmatch(row["name"])
                or row.get("entries") and any(rng_draw.fullmatch(entry["name"]) for entry in row["entries"])}
    seed_rng = {key for key, row in rows.items() if row["name"] in {"SetSRandSeed", "SeedSRand", "SeedRRand"}}
    seed_rng.update(key for key, row in rows.items() if any(entry["name"] == "_srand"
                                                          for entry in row.get("entries", [])))
    gameplay_paths = {key for key, row in rows.items() if "member" not in row}
    # Runtime-member rows group several public entries. Following arbitrary
    # calls through them can connect a stack check to the process entry point.
    # Keep runtime members in the graph and use them only as RNG endpoints here.
    rng_paths = reverse_paths(calls, draw_rng, gameplay_paths)
    lfsr_paths = reverse_paths(calls, {key for key in draw_rng if rows[key]["name"].startswith("S")},
                               gameplay_paths)
    crt_paths = reverse_paths(calls, {key for key in draw_rng if not rows[key]["name"].startswith("S")},
                              gameplay_paths)
    rng_presentation = reverse_paths(calls, draw_rng | seed_rng, presentation)
    # Saved bytes are externally observable even when only their renderer uses
    # them. Keep those writes distinct from the writes into gameplay state.
    state_writers = {key for key in presentation if writes[key] & observed_state}
    writer_paths = reverse_paths(calls, state_writers, presentation)
    explicit = {key for key in presentation if rows[key]["category"] == "presentation_with_sim_effects"}
    effect_paths = reverse_paths(calls, explicit | state_writers | (presentation & rng_presentation.keys()),
                                 presentation)
    for key, row in rows.items():
        if key in rng_paths:
            row["rng"] = {"path": rng_paths[key], "direct_targets": sorted(calls[key] & draw_rng),
                          "streams": {stream: paths[key] for stream, paths in
                                      (("lfsr", lfsr_paths), ("crt", crt_paths)) if key in paths}}
        if key not in presentation:
            continue
        row["simulation_access"] = {
            "reads": sorted(reads[key] & state), "writes": sorted(writes[key] & state),
            "saved_writes": sorted(name for name in writes[key] if "save_records" in data[name]),
            "calls": sorted(target for target in calls[key] if rows[target]["category"] in SIMULATION),
        }
        if key in rng_presentation:
            row["presentation_effect"] = {"via": rng_presentation[key], "kind": "RNG"}
        elif key in writer_paths:
            row["presentation_effect"] = {"via": writer_paths[key], "kind": "writes"}
        elif key in effect_paths:
            row["presentation_effect"] = {"via": effect_paths[key], "kind": "calls" if key not in explicit else "review"}
        if key in effect_paths and row["classification_basis"] != "reviewed_override":
            kind = row["presentation_effect"]["kind"]
            reason = {"RNG": "can advance or seed simulation RNG", "writes": "writes gameplay or saved state",
                      "calls": "invokes a presentation side effect"}[kind]
            if len(row["presentation_effect"]["via"]) > 1 and kind == "writes":
                reason = "calls a presentation state writer"
            row.update(classification("presentation_with_sim_effects", reason, kind),
                       classification_basis="function_dependencies")


def review_counts(records):
    return {status: sum(row["category_status"] == status for row in records)
            for status in ("unknown", "provisional", "reviewed")}


def record_review_status(records):
    for row in records.values():
        row["category_status"] = ("unknown" if row["category"] == "unknown" else
                                  "reviewed" if row["classification_basis"] in
                                  {"reviewed_override", "runtime_member", "function_behaviour"}
                                  else "provisional")


def validate_classifications(records, *, data=False):
    for key, row in records.items():
        try:
            classification(row["category"], row["reason"], *row["evidence"],
                           disposition=row["disposition"], data=data)
        except (KeyError, TypeError, ValueError) as error:
            raise ValueError(f"unclassified {'data object' if data else 'function'} {key}: {error}") from error
        if row["category"] == "unknown" and not row.get("unknown_resolution"):
            raise ValueError(f"unknown entry lacks a way to resolve it: {key}")


def category_boundaries(rows, data, edges):
    boundaries = defaultdict(list)
    for edge in edges:
        source, target = edge["source"], edge["target"]
        kind = edge["kind"]
        start = rows[source]["category"]
        end = (rows if kind in CODE_EDGES else data)[target]["category"]
        if start != end:
            boundaries[(start, end, kind)].append([source, target])
    return [
        dict(source_category=start, target_category=end, kind=kind, count=len(pairs),
             functions=sorted({source for source, _ in pairs}),
             target_functions=sorted({target for _, target in pairs if target in rows}), dependencies=pairs)
        for (start, end, kind), pairs in sorted(boundaries.items())
    ]


def build(verify_fixups=False, overrides_path=OVERRIDES, jobs=4, *, file_objects=False):
    program = read_json(ROOT / "src/program.json")
    manifest = modules.load_manifest()
    syms = symbols.load()
    overrides = read_json(overrides_path)
    if overrides.get("schema") != "simant-semantic-overrides-v1":
        raise ValueError("unrecognized classification overrides")
    rows, entries, code_names, data, aliases, at = registry(program, manifest, syms, file_objects=file_objects)
    data_names = {**{name: name for name in data}, **aliases}
    graph = Graph()
    module_rows = {row["key"]: row for row in program["modules"]}
    parsed_units = scan_source(graph, module_rows, rows, code_names, data_names)
    scan_callbacks(graph, parsed_units, module_rows, rows, code_names, data_names, data)
    scan_save_records(graph, data, data_names, code_names)
    instructions = scan_dos(graph, rows, entries, at)
    if verify_fixups:
        verified_fixups(graph, instructions, rows, data_names, code_names, at, module_rows, manifest, jobs)
    calls, reads, writes, users = outgoing(graph)
    classify_functions(rows, module_rows, calls, reads, writes, overrides["functions"])
    classify_data(data, rows, reads, writes, users, overrides["data"], manifest, module_rows)
    apply_presentation_effects(rows, data, calls, reads, writes)
    callback_calls, _, _, _ = outgoing(graph, include_callbacks=True)
    rng_roots = {key for key, row in rows.items() if rng_draw.fullmatch(row["name"])}
    paths = reverse_paths(callback_calls, rng_roots, {key for key, row in rows.items() if "member" not in row})
    for key, path in paths.items():
        if any((a, b, "callback") in graph.edges for a, b in zip(path, path[1:])):
            rows[key]["callback_rng"] = {"path": path,
                "scope": "Possible callback target union; window id, backend, guards and registration lifetime are not filtered. This witness alone does not change the behavioural category."}
    record_review_status(rows)
    record_review_status(data)
    validate_classifications(rows)
    validate_classifications(data, data=True)
    edges = graph.records()
    counts = {
        group: {category: sum(row["category"] == category for row in records.values())
                for category in DISPOSITIONS}
        for group, records in (("functions", rows), ("data", data))
    }
    categories = {
        name: {"function_disposition": pair[0], "data_disposition": pair[1]}
        for name, pair in DISPOSITIONS.items()
    }
    return {
        "schema": "simant-semantic-program-v1",
        "oracle_sha256": manifest["oracle_sha256"],
        "verified_object_fixups": verify_fixups,
        "categories": categories,
        "dispositions": sorted({d for pair in DISPOSITIONS.values() for d in pair}),
        "functions": list(rows.values()),
        "data": list(data.values()),
        "data_aliases": aliases,
        "counts": counts,
        "review_counts": {group: review_counts(list(records.values()))
                          for group, records in (("functions", rows), ("data", data))},
        "edges": edges,
        "unresolved_dependencies": [
            dict(function=key, reason=reason, sites=sorted(sites))
            for (key, reason), sites in sorted(graph.unresolved.items())
        ],
        "scope": {
            "source": "Direct C references. Computed targets and escaped addresses need review.",
            "dos_direct": "Reachable direct near transfers within registered DOS extents.",
            "dos_relocation": "Reachable far transfers from the pinned original relocation/vector tables.",
            "dos_operand": "Fixed-address operands at a unique registry address with a known segment.",
            "bound_fixup": "Exact OMF fixups rebuilt and bound through the canonical manifest when enabled.",
            "save_record": "Read or write through the canonical SaveRec pointer table. Sites are record indices.",
            "callback": "Possible indirect targets from C initializers/stores/parameter forwarding and symbolic DOS driver tables. Union across slots/guards; invocation and binding citations are file:line. Not a complete alias analysis; computed-transfer gaps remain.",
            "sites": "C source line numbers for source evidence; DOS code-frame offsets for disassembly and fixups.",
            "classification": "category_status separates unknown, provisional inference and reviewed categories. Module and storage summaries and dependency heuristics remain provisional without an explicit review. Source-proof and category review are separate claims.",
            "transitive_paths": "Static witnesses only. Guards, scheduling, and indirect targets need separate proof."
        },
    }, {"schema": "simant-semantic-category-boundaries-v1", "categories": list(categories),
        "edges": category_boundaries(rows, data, edges)}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--verify-fixups", action=argparse.BooleanOptionalAction, default=True,
                        help="rebuild and bind manifest object fixups (default)")
    parser.add_argument("--jobs", type=int, default=4, help="parallel pinned tool invocations")
    args = parser.parse_args()
    if args.jobs < 1:
        parser.error("--jobs must be positive")
    try:
        program, boundaries = build(args.verify_fixups, jobs=args.jobs)
        OUTPUT.mkdir(parents=True, exist_ok=True)
        for name, document in (("program.json", program), ("category-boundaries.json", boundaries)):
            atomic_write_text(OUTPUT / name, json.dumps(document, indent=2) + "\n")
    except (OSError, ValueError, csrc.ParseError) as error:
        print(f"semantic: {error}", file=sys.stderr)
        return 1
    print(f"Classified {len(program['functions'])} functions and {len(program['data'])} data entries "
          f"({len(program['data_aliases'])} aliases); {len(program['edges'])} dependencies, "
          f"{len(boundaries['edges'])} category boundaries")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
