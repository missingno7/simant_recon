"""Build a generated semantic export for a separate SimAnt reimplementation.

    python tools/export.py [--no-verify-fixups]

The export is a projection of the current registries and a fresh tools.semantic
graph. Unknown fields stay explicit. Files are written only below build/.
"""
from __future__ import annotations

import argparse
from collections import Counter, defaultdict
import hashlib
import importlib.util
import json
from pathlib import Path
import re
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
sys.path.insert(0, str(ROOT))  # oracle package before tools/oracle.py

from oracle import checkpoint, portable_state
import audio
import declaration_behaviour
import exe
import formats
import modules
import semantic
import symbols
from lockfile import atomic_write_text

OUT = ROOT / "build/current/semantic/export"
NAME_KINDS = {"descriptive", "recovered", "opaque", "runtime", "unrecorded"}


def read_json(path: Path):
    return json.loads(path.read_text(encoding="utf-8"))


def unique_by(items, key):
    result = defaultdict(list)
    for item in items:
        result[key(item)].append(item)
    return result


def source_anchor(path, line):
    if path:
        return {"status": "present", "path": path,
                "line": line if isinstance(line, int) else None,
                "origin": "program_inventory"}
    return {"status": "missing", "path": None, "line": None,
            "reason": "No canonical source location is recorded."}


def address_key(unit, seg, off):
    try:
        return (str(unit), int(seg), int(off))
    except (TypeError, ValueError):
        return None


def runtime_member_info(fn, symbol_registry):
    library, member = fn.get("library"), fn.get("member")
    if not library or not member:
        return None
    rows = [(public, record) for public, record in symbol_registry.get("runtime", {}).items()
            if record.get("library") == library and record.get("member") == member and
            record.get("kind") != "data"]
    exact = [(public, record) for public, record in rows if public == fn.get("name")]
    if exact:
        rows = exact
    publics = sorted(public for public, _ in rows)
    return {"library": library, "member": member, "public": publics[0] if len(publics) == 1 else None,
            "publics": publics, "public_addresses": [
                {"public": public, "address": f"{record.get('unit')}:{record.get('seg', 0):04X}:{record.get('off', 0):04X}"}
                for public, record in sorted(rows)]}


def masm_entry_line(path, name):
    """Find the source PROC or public/local label for one manifest claim."""
    source = ROOT / path
    if not source.is_file():
        return None
    accepted = {name.casefold(), ('_' + name.lstrip('_')).casefold()}
    lines = source.read_text(encoding="latin1").splitlines()
    for index, line in enumerate(lines):
        code = line.split(";", 1)[0]
        proc = re.match(r"^\s*([\w@$?]+)\s+(proc)\s+(near|far)\b", code, re.I)
        label = re.match(r"^\s*([\w@$?]+)\s+(label)\s+(byte|word|dword|qword|tbyte|near|far)\b", code, re.I)
        colon = re.match(r"^\s*([\w@$?]+)\s*:", code)
        match = proc or label or colon
        if not match or match.group(1).casefold() not in accepted:
            continue
        if proc:
            kind, distance, declared_type = "proc", proc.group(3).lower(), None
        elif label:
            kind, distance, declared_type = "label", None, label.group(3).lower()
        else:
            kind, distance, declared_type = "label", None, None
        return {"line": index + 1, "symbol": match.group(1), "line_kind": kind,
                "distance": distance, "declared_type": declared_type,
                "source_line": line.strip(), "path": path, "lines": lines}
    return None


def assembly_function_sources(program, manifest):
    claims_by_address = defaultdict(list)
    for module_key, module in manifest.get("modules", {}).items():
        if module.get("lang") != "asm" or not module.get("source"):
            continue
        for claim in module.get("claims", []):
            key = address_key(claim.get("unit", module.get("unit")), claim.get("seg"), claim.get("off"))
            if key is not None:
                claims_by_address[key].append({"module": module_key, "source": module["source"],
                                               "name": claim.get("name"), "kind": claim.get("kind")})
    result = {}
    for fn in program["functions"]:
        try:
            unit, seg, off = fn["id"].split(":")
            key = address_key(unit, int(seg, 16), int(off, 16))
        except (ValueError, TypeError):
            continue
        candidates = claims_by_address.get(key, [])
        if not candidates:
            continue
        exact = [row for row in candidates if row.get("name") == fn["name"]]
        chosen = exact if exact else candidates
        if len(chosen) != 1:
            continue
        claim = chosen[0]
        entry = masm_entry_line(claim["source"], claim.get("name") or fn["name"])
        result[fn["id"]] = {**claim, "entry": entry}
    return result


def assembly_signature(source_record):
    if not source_record or not source_record.get("entry"):
        return None
    claim = source_record
    entry = claim["entry"]
    if claim.get("kind") == "DATA" or (
            entry["line_kind"] == "label" and entry.get("declared_type") in
            {"byte", "word", "dword", "qword", "tbyte"}):
        return None
    interface = assembly_register_comments(entry["lines"], entry["line"] - 1)
    return {
        "status": "from_assembly_source",
        "type": {"kind": "assembly_entry", "entry_kind": entry["line_kind"],
                 "symbol": entry["symbol"], "distance": entry["distance"],
                 "declared_type": entry["declared_type"],
                 "register_interface_comments": interface,
                 "interface_documentation": "present" if interface else "not_documented"},
        "source": {"path": entry["path"], "line": entry["line"],
                   "source_line": entry["source_line"]},
    }


def function_signatures(program, inventory, assembly_sources, symbol_registry):
    declarations = unique_by(
        (row for row in inventory["declarations"] if row["kind"] == "function"),
        lambda row: row["name"],
    )
    result = {}
    for fn in program["functions"]:
        candidates = declarations.get(fn["name"], [])
        definitions = [row for row in candidates if row["role"] == "definition"]
        if fn.get("source"):
            local = [row for row in definitions if row["path"] == fn["source"]]
            if local:
                definitions = local
        chosen = definitions or candidates
        signatures = {json.dumps(row["type"], sort_keys=True): row["type"] for row in chosen}
        if len(signatures) == 1:
            declaration = next((row for row in chosen if row["role"] == "definition"), chosen[0])
            result[fn["id"]] = {
                "status": "from_declaration_census",
                "type": declaration["type"],
                "parameter_names": declaration.get("parameter_names"),
                "declaration": {"path": declaration["path"], "line": declaration["line"],
                                "source_line": declaration.get("source_line"),
                                "role": declaration.get("role")},
                "other_declarations": [
                    {"path": row["path"], "line": row["line"], "source_line": row.get("source_line")}
                    for row in candidates if row is not declaration
                ],
            }
        elif assembly_signature(assembly_sources.get(fn["id"])):
            result[fn["id"]] = assembly_signature(assembly_sources[fn["id"]])
            result[fn["id"]]["other_declarations"] = [
                {"type": row["type"], "path": row["path"], "line": row["line"],
                 "source_line": row.get("source_line")} for row in candidates]
        elif len(signatures) > 1:
            result[fn["id"]] = {
                "status": "conflicting_declarations", "type": None,
                "candidates": [
                    {"type": row["type"], "path": row["path"], "line": row["line"],
                     "source_line": row.get("source_line")}
                    for row in chosen
                ],
            }
        elif (assembly_sources.get(fn["id"]) and
              assembly_sources[fn["id"]].get("entry") and
              assembly_sources[fn["id"]]["entry"].get("line_kind") == "label" and
              assembly_sources[fn["id"]]["entry"].get("declared_type") in
              {"byte", "word", "dword", "qword", "tbyte"}):
            entry = assembly_sources[fn["id"]]["entry"]
            result[fn["id"]] = {
                "status": "not_callable_data_label", "type": None,
                "source": {"path": entry["path"], "line": entry["line"],
                           "source_line": entry["source_line"]},
                "reason": "The assembly entry is a typed data label, not a callable procedure.",
            }
        elif fn.get("source_proof") == "runtime_member":
            runtime = runtime_member_info(fn, symbol_registry)
            if runtime:
                result[fn["id"]] = {
                    "status": "from_runtime_member_public",
                    "type": {"kind": "runtime_public", **runtime},
                    "runtime_inventory": "layout/symbols.json",
                }
            else:
                result[fn["id"]] = {
                    "status": "missing", "type": None,
                    "reason": "Runtime function has no library member/public record.",
                }
        else:
            result[fn["id"]] = {
                "status": "missing", "type": None,
                "reason": "No function declaration is present in the declaration census.",
            }
        assembly = assembly_signature(assembly_sources.get(fn["id"]))
        if assembly and result[fn["id"]]["status"] == "from_declaration_census":
            # Keep the C declaration as the callable type while preserving any
            # register-interface documentation attached to the assembly entry.
            result[fn["id"]]["assembly_source"] = {
                "type": assembly["type"], "source": assembly["source"]}
    return result


def reference(function_id, name, kind, evidence):
    return {"function_id": function_id, "name": name, "kind": kind, "evidence": evidence}


def function_topic(program, declarations, symbol_registry, manifest):
    rows = program["functions"]
    by_id = {row["id"]: row for row in rows}
    name_to_ids = defaultdict(list)
    for row in rows:
        name_to_ids[row["name"]].append(row["id"])

    def resolve(name):
        values = name_to_ids.get(name, [])
        return values[0] if len(values) == 1 else None

    assembly_sources = assembly_function_sources(program, manifest)
    signatures = function_signatures(program, declarations, assembly_sources, symbol_registry)
    symbol_rows = {**symbol_registry.get("code", {}), **symbol_registry.get("runtime", {})}
    callers, callees, code_addresses = defaultdict(list), defaultdict(list), defaultdict(list)
    reads, writes = defaultdict(list), defaultdict(list)
    for edge in program["edges"]:
        source, target, kind = edge["source"], edge["target"], edge["kind"]
        if kind in {"call", "tail_call"}:
            if source in by_id and target in by_id:
                callees[source].append(reference(target, by_id[target]["name"], kind, edge["evidence"]))
                callers[target].append(reference(source, by_id[source]["name"], kind, edge["evidence"]))
        elif kind in {"callback", "code_address"} and source in by_id and target in by_id:
            code_addresses[source].append(reference(target, by_id[target]["name"], kind, edge["evidence"]))
        elif kind in {"read", "write"} and source in by_id:
            item = {"global_id": target, "name": target.split("::")[-1], "kind": kind, "evidence": edge["evidence"]}
            (reads if kind == "read" else writes)[source].append(item)

    result = []
    for fn in rows:
        symbol = symbol_rows.get(fn["name"], {})
        if fn.get("member"):
            name_kind, name_kind_status = "runtime", "recorded_by_runtime_inventory"
        elif symbol.get("name_kind") in NAME_KINDS:
            name_kind, name_kind_status = symbol["name_kind"], "recorded"
        elif semantic.OPAQUE.fullmatch(fn["name"]):
            name_kind, name_kind_status = "opaque", "derived_from_address_spelling"
        else:
            name_kind, name_kind_status = "unrecorded", "missing"

        rng = fn.get("rng")
        rng_use = ({"status": "static_path", "path": rng["path"],
                    "direct_targets": rng["direct_targets"], "streams": rng.get("streams", {}),
                    "scope": "Static call-graph witness; guards and runtime reachability are not implied."}
                   if rng else
                   {"status": "no_static_path", "path": [], "direct_targets": [], "streams": {},
                    "scope": "No RNG path was found in the generated static graph."})
        signature = signatures[fn["id"]]
        source = source_anchor(fn.get("source"), fn.get("source_line"))
        declaration = signature.get("declaration", {})
        if declaration.get("role") == "definition":
            source = {"status": "present", "path": declaration["path"],
                      "line": declaration["line"], "origin": "declaration_census_definition"}
        elif not isinstance(source.get("line"), int) and fn["id"] in assembly_sources:
            asm_source = assembly_sources[fn["id"]]
            entry = asm_source.get("entry")
            source = {"status": "present", "path": asm_source["source"],
                      "line": entry.get("line") if entry else None,
                      "origin": "assembly_manifest_claim",
                      "symbol": entry.get("symbol") if entry else fn["name"],
                      "line_kind": entry.get("line_kind") if entry else None}
        elif not isinstance(source.get("line"), int) and fn.get("source_proof") == "runtime_member":
            runtime = runtime_member_info(fn, symbol_registry)
            if runtime:
                source = {"status": "runtime_library_member",
                          "path": f"{runtime['library']}/{runtime['member']}", "line": None,
                          "registry": "layout/symbols.json", **runtime}
        purpose = function_purpose(fn, symbol, source, signature)
        result.append({
            "id": fn["id"],
            "name": fn["name"],
            "name_kind": name_kind,
            "name_kind_status": name_kind_status,
            "category": fn["category"],
            "category_status": fn["category_status"],
            "disposition": fn["disposition"],
            "signature": signature,
            "purpose": purpose,
            "callers": sorted(callers[fn["id"]], key=lambda x: (x["function_id"], x["kind"])),
            "callees": sorted(callees[fn["id"]], key=lambda x: (x["function_id"], x["kind"])),
            "address_references": sorted(code_addresses[fn["id"]], key=lambda x: (x["function_id"], x["kind"])),
            "reads": sorted(reads[fn["id"]], key=lambda x: x["global_id"]),
            "writes": sorted(writes[fn["id"]], key=lambda x: x["global_id"]),
            "rng_use": rng_use,
            "source": source,
            "source_proof": fn["source_proof"],
            **({"scenario_exclusion": fn["scenario_exclusion"]} if "scenario_exclusion" in fn else {}),
        })
    return {"schema": "simant-semantic-export-functions-v1", "functions": result}


def model_meanings():
    registries = [
        ("evidence/semantic/ant-model/fields.json", "records", "name", "meaning"),
        ("evidence/semantic/world-model/fields.json", "records", "id", "meaning"),
        ("evidence/semantic/yard-model/fields.json", "fields", "symbol", "meaning"),
    ]
    result = defaultdict(list)
    for path, group, key, meaning_key in registries:
        document = read_json(ROOT / path)
        for row in document.get(group, []):
            name = row.get(key)
            if name and row.get(meaning_key):
                result[name].append({"meaning": row[meaning_key], "source": path,
                                     "record_id": row.get("id", row.get("name", name))})
            if path.endswith("yard-model/fields.json") and row.get("id") and row.get("id") != name:
                if row.get(meaning_key):
                    result[row["id"]].append({"meaning": row[meaning_key], "source": path,
                                               "record_id": row.get("id")})
    game = read_json(ROOT / "evidence/semantic/game-model/fields.json")
    for domain in game.get("domains", []):
        for name in domain.get("symbols", []):
            result[name].append({"meaning": domain.get("meaning"),
                                 "source": "evidence/semantic/game-model/fields.json",
                                 "record_id": domain.get("id")})
    # Collapse duplicate descriptions while retaining their separate evidence paths.
    for name, rows in result.items():
        deduped = {}
        for row in rows:
            key = (row["meaning"], row["source"], row["record_id"])
            deduped[key] = row
        result[name] = list(deduped.values())
    return result


def model_ownership_evidence():
    registries = [
        ("evidence/semantic/ant-model/fields.json", "records", "name",
         ("historical_owner", "definitions")),
        ("evidence/semantic/world-model/fields.json", "records", "id",
         ("canonical_definition", "ownership_limit", "consumer_declarations")),
        ("evidence/semantic/yard-model/fields.json", "fields", "symbol",
         ("storage_declarations", "storage_proof", "original_base")),
    ]
    result = defaultdict(list)
    for path, group, key, fields in registries:
        document = read_json(ROOT / path)
        for row in document.get(group, []):
            name = row.get(key)
            evidence = {field: row[field] for field in fields if row.get(field) not in (None, [], {})}
            if name and evidence:
                result[name].append({"registry": path,
                                     "record_id": row.get("id", row.get("name", name)),
                                     "evidence": evidence})
            if path.endswith("yard-model/fields.json") and row.get("id") and row.get("id") != name and evidence:
                result[row["id"]].append({"registry": path, "record_id": row["id"],
                                          "evidence": evidence})
    return result


def storage_owners(storage):
    result = defaultdict(list)
    for provider in storage.get("providers", []):
        for owner in provider.get("owners", []):
            for name in {owner.get("name"), (owner.get("DOS_public") or "").lstrip("_")} - {None, ""}:
                result[name].append({"module": provider.get("module"),
                                     "canonical_source": provider.get("canonical_source"),
                                     "DOS_extent_bytes": owner.get("DOS_extent_bytes"),
                                     "C_declaration": owner.get("C_declaration"),
                                     "size_verdict": owner.get("size_verdict"),
                                     "proof_refs": provider.get("proof_refs", [])})
    return result


def scalar_size(type_row):
    if not isinstance(type_row, dict):
        return None
    kind = type_row.get("kind")
    if kind == "scalar":
        name = type_row.get("name", "")
        if "char" in name:
            return 1
        if "long" in name:
            return 4
        if "short" in name or "int" in name:
            return 2
        return None
    if kind == "pointer":
        qualifiers = set(type_row.get("qualifiers", []))
        if "function_near" in qualifiers:
            return 2
        if "function_far" in qualifiers:
            return 4
        # `T far * near p` is a four-byte pointer stored in near memory.
        # The pointer node's own qualifier describes p's storage; its pointee
        # qualifier describes the address held by p. /AL defaults to far.
        return 2 if "near" in type_row.get("to", {}).get("qualifiers", []) else 4
    if kind == "array":
        dimension = type_row.get("dimension")
        if dimension is None:
            return None
        try:
            count = int(str(dimension), 0)
        except ValueError:
            return None
        base = scalar_size(type_row.get("of"))
        return count * base if base is not None else None
    # Record layout, enums, bitfields and function objects are deliberately not
    # guessed from declaration spelling.
    return None


def assembler_width(type_row):
    if not isinstance(type_row, dict):
        return None
    name = type_row.get("directive") or type_row.get("spelling")
    return {"db": 1, "byte": 1, "dw": 2, "word": 2,
            "dd": 4, "dword": 4, "dq": 8, "qword": 8,
            "dt": 10, "tbyte": 10}.get(str(name).lower())


def masm_number(value):
    value = value.strip().replace("_", "")
    if re.fullmatch(r"[0-9]+", value):
        return int(value, 10)
    match = re.fullmatch(r"([0-9][0-9a-f]*)h", value, re.I)
    if match:
        try:
            return int(match.group(1), 16)
        except ValueError:
            return None
    match = re.fullmatch(r"([01]+)b", value, re.I)
    if match:
        return int(match.group(1), 2)
    match = re.fullmatch(r"([0-7]+)[oq]", value, re.I)
    if match:
        return int(match.group(1), 8)
    # Literal-only arithmetic used by the LZSS allocation. Never evaluate
    # arbitrary MASM expressions, symbols or Python code.
    if re.fullmatch(r"[0-9]+(?:\s*[+-]\s*[0-9]+)+", value):
        parts = re.findall(r"[+-]?\s*[0-9]+", value)
        result = sum(int(re.sub(r"\s", "", part)) for part in parts)
        return result if result >= 0 else None
    return None


def split_masm_items(value):
    items, start, depth, quote, index = [], 0, 0, None, 0
    while index < len(value):
        char = value[index]
        if quote:
            if char == quote:
                if index + 1 < len(value) and value[index + 1] == quote:
                    index += 1
                else:
                    quote = None
        elif char in "'\"":
            quote = char
        elif char == "(":
            depth += 1
        elif char == ")":
            depth -= 1
        elif char == "," and depth == 0:
            items.append(value[start:index].strip())
            start = index + 1
        index += 1
    items.append(value[start:].strip())
    return [item for item in items if item]


def masm_data_size(source_line, directive):
    """Return bytes for a direct MASM data directive when its extent is literal."""
    width = assembler_width({"directive": directive})
    if width is None:
        return None
    code = source_line.split(";", 1)[0].strip()
    match = re.match(r"^[\w@$?]+\s+" + re.escape(directive) + r"\s*(.*)$", code, re.I)
    if not match:
        return None

    def item_size(item):
        dup = re.fullmatch(r"(.+?)\s+dup\s*\((.*)\)", item, re.I)
        if dup:
            count = masm_number(dup.group(1))
            nested = split_masm_items(dup.group(2))
            sizes = [item_size(value) for value in nested]
            if count is None or any(value is None for value in sizes):
                return None
            return count * sum(sizes)
        if len(item) >= 2 and item[0] == item[-1] and item[0] in "'\"":
            if directive.lower() != "db":
                return None
            return len(item[1:-1].replace(item[0] * 2, item[0]).encode("cp1252"))
        if item == "?" or masm_number(item) is not None:
            return width
        # A relocation changes the initializer, never the directive's width.
        # Accept a single symbolic address, including MASM's segment override;
        # do not interpret macros, aggregate initializers or DUP expressions.
        if re.fullmatch(r"(?:(?:offset|seg)\s+)?(?:[\w@$?]+:)?[A-Za-z_@$?][\w@$?]*", item, re.I):
            return width
        return None

    items = split_masm_items(match.group(1))
    if not items:
        return None
    sizes = [item_size(item) for item in items]
    return None if any(value is None for value in sizes) else sum(sizes)


def attach_storage_views(rows, inventory, symbol_registry, storage=None, declarations=None):
    """Export existing, address-checked views without inventing allocations.

    A view extent is not the owner's allocation size or a recovered C type.
    Conflicting declarations stay conflicting even when the DOS view is known.
    """
    by_name = {row["id"]: row for row in rows}
    aliases = inventory.get("aliases", [])
    symbols_ = symbol_registry.get("data", {})
    # Canonical backing objects need not be historical registered publics.
    # Recover their binding only from explicit aliases whose independently
    # registered addresses agree; never from the next symbol or segment gaps.
    backing = {}
    if storage is not None and declarations is not None:
        contracts = storage_owners(storage)
        definitions = unique_by((d for d in declarations["declarations"]
            if d["kind"] == "object" and d["role"] == "definition" and d["scope"] == "file"),
            lambda d: d["name"])
        for alias in aliases:
            target = alias.get("target", "").lstrip("_")
            if target in symbols_ or target in backing or len(definitions.get(target, [])) != 1:
                continue
            base = semantic.backing_address(target, aliases, symbols_)
            if base is None:
                continue
            definition = definitions[target][0]
            sizes = {c["DOS_extent_bytes"] for c in contracts.get(target, [])
                     if isinstance(c.get("DOS_extent_bytes"), int)}
            size = next(iter(sizes)) if len(sizes) == 1 else scalar_size(definition["type"])
            backing[target] = ({"id": None, "size_bytes": {"bytes": size},
                "owner": {"canonical_source": definition["path"], "line": definition["line"]}}, base[0]*16 + base[1])
    for alias in aliases:
        if alias.get("kind") != "data" or not alias.get("view"):
            continue
        name, target = alias["alias"].lstrip("_"), alias["target"].lstrip("_")
        row, owner = by_name.get(name), by_name.get(target)
        source_owner = backing.get(target)
        if owner is None and source_owner:
            owner = source_owner[0]
        if row is None or owner is None or row is owner:
            continue
        offset = alias.get("offset")
        named, backed = symbols_.get(name), symbols_.get(target)
        base = (backed["seg"] * 16 + backed["off"] if backed else source_owner[1] if source_owner else None)
        if (not named or base is None or not isinstance(offset, int) or offset < 0 or
                named["seg"] * 16 + named["off"] != base + offset):
            continue
        view = {"source": "src/program.json", "alias": alias["alias"],
                "target_id": owner["id"], "target_symbol": target, "offset_bytes": offset,
                "reason": alias.get("reason"), **alias["view"]}
        extent = view.get("DOS_view_extent_bytes")
        owner_extent = owner["size_bytes"].get("bytes")
        if isinstance(extent, int) and owner_extent is not None and offset + extent > owner_extent:
            continue
        if (isinstance(extent, int) and extent > 0 and
                (owner_extent is None or offset + extent <= owner_extent)):
            if row["size_bytes"]["bytes"] is None:
                row["size_bytes"] = {
                    "status": "recorded_storage_view_extent", "bytes": extent,
                    "basis": "Address-checked DOS view in src/program.json; no separate allocation or historical object boundary is implied."}
        # Attach ownership only when the backing object has a canonical source.
        # Dynamic/escaped pointer views without a bound owner stay unresolved.
        if row["owner"]["status"] == "missing" and owner["owner"].get("canonical_source"):
            row["owner"] = {
                "status": "canonical_storage_view",
                "canonical_source": owner["owner"]["canonical_source"],
                "line": owner["owner"].get("line"),
                "historical_owner": row["owner"]["historical_owner"],
                "storage_contracts": [], "storage_view": view,
                "basis": "Interior view of existing canonical storage; not a separate definition or a historical-owner claim."}
        row["type"]["storage_view"] = view
        if row["type"].get("status") == "missing" and view.get("DOS_view_type"):
            row["type"]["status"] = "recorded_storage_view_type"
            row["type"]["reason"] = "Address-checked DOS representation type in src/program.json; no new C declaration or independent allocation is implied."
        if row.get("meaning", {}).get("status") == "missing" and row.get("name_kind") in {"descriptive", "recovered"}:
            # A named, reviewed interior view has evidence even when no separate
            # definition exists to carry a comment. Opaque bytes stay missing.
            expression = view.get("logical_expression")
            name_record = symbols_.get(name, {})
            histories = name_record.get("history", [])
            grounding = (histories[-1].get("why") if histories and row["name_kind"] == "descriptive"
                         else name_record.get("grounding") if row["name_kind"] == "descriptive" else None)
            if expression or grounding:
                row["meaning"] = {"status": "recorded_storage_view", "evidence": [{
                    "meaning": "; ".join(str(v) for v in (view.get("kind"), expression, grounding) if v),
                    "source": "src/program.json", "record_id": alias["alias"],
                    "name_evidence_source": "layout/symbols.json" if grounding else None,
                    "scope": "Recorded representation/consumer evidence; preserves the view's stated uncertainty and does not establish a new allocation or omitted producer."}]}


def assembler_rows_by_name(inventory):
    result = defaultdict(list)
    for row in inventory.get("assembler", []):
        result[row.get("c_name")].append(row)
    return result


def assembler_definitions(rows):
    return [row for row in rows if row.get("role") == "definition" and
            row.get("type", {}).get("directive") not in {"proc"}]


def runtime_data_bindings(manifest, symbol_registry):
    """Use accepted complete runtime segments and exact library PUBDEFs."""
    from omf import OmfReader
    runtime = manifest.get("runtime", {})
    reader = OmfReader(communals=True)
    libraries = {}
    for name, pin in runtime.get("libraries", {}).items():
        raw = Path(pin["path"]).read_bytes()
        if hashlib.sha256(raw).hexdigest() != pin["sha256"]:
            raise ValueError("pinned runtime library changed: " + name)
        libraries[name] = reader.split_library(raw)
    result = {}
    data = symbol_registry.get("data", {})
    for member in runtime.get("members", []) + runtime.get("data_members", []):
        if not member.get("data_segments"):
            continue
        name, raw = libraries[member["library"]][member["module_index"]]
        if name != member["member"] or hashlib.sha256(raw).hexdigest() != member["member_sha256"]:
            raise ValueError("pinned runtime member changed: " + member["member"])
        obj = reader.read(raw, name)
        placements = {s["segment"]: s for s in member["data_segments"]}
        for public in obj.publics:
            name = public["name"][1:] if public["name"].startswith("_") else public["name"]
            registered, placed = data.get(name), placements.get(public["segment"])
            if (registered and placed and registered["seg"] * 16 + registered["off"] ==
                    placed["linear"] + public["offset"]):
                result[name] = {"library": member["library"], "member": member["member"],
                    "public": public["name"], "member_sha256": member["member_sha256"],
                    "segment": public["segment"], "offset": public["offset"],
                    "binding_source": "layout/manifest.json runtime placements and pinned library PUBDEF"}
    return result


def file_initializer(row):
    """Unrelocated DOS image view, with loader segment words identified."""
    start = semantic.linear(row)
    size = row["view"]["bytes"]
    if row["view"]["segment"] in {"_BSS", "communal"}:
        # __astart 29F4:009F..00A9 clears [8B9E,94F0) in DGROUP.
        if row["seg"] != semantic.match.DGROUP_SEG or not 0x8B9E <= row["off"] <= 0x94F0 - size:
            raise ValueError("outside CRT zero fill: " + row["id"])
        return dict(hex=bytes(size).hex(), source="__astart zero fill", relocation_offsets=[])
    image = exe.load()
    raw = image.read("S27", start, size)
    if len(raw) != size:
        raise ValueError("outside S27 data: " + row["id"])
    return dict(hex=raw.hex(), source="SIMANT.EXE S27 before relocation",
                relocation_offsets=sorted(a-start for a in image.reloc_sites("S27") if start <= a < start+size))


def global_topic(program, declarations, symbol_registry, storage):
    data_rows = program["data"]
    primary = {row["id"]: row for row in data_rows}
    data_decls = [row for row in declarations["declarations"] if row["kind"] == "object"]
    decls_by_name = unique_by(data_decls, lambda row: row["name"])
    asm_by_name = assembler_rows_by_name(declarations)
    extent_path = ROOT / "evidence/semantic/declarations/extents.json"
    measured = {row["name"]: row for row in read_json(extent_path)["records"]} if extent_path.is_file() else {}
    meanings = model_meanings()
    ownership = model_ownership_evidence()
    owners = storage_owners(storage)
    runtime_bindings = runtime_data_bindings(read_json(ROOT / "layout/manifest.json"), symbol_registry)
    readers, writers = defaultdict(list), defaultdict(list)
    for edge in program["edges"]:
        if edge["kind"] not in {"read", "write"} or edge["target"] not in primary:
            continue
        item = {"function_id": edge["source"], "name": None,
                "evidence": edge["evidence"], "source": "semantic_graph"}
        (readers if edge["kind"] == "read" else writers)[edge["target"]].append(item)
    fn_names = {row["id"]: row["name"] for row in program["functions"]}
    result = []
    for row in data_rows:
        name = row["id"]
        private = row["registry"] == "file_definition"
        candidates = [d for d in decls_by_name.get(row["name"], []) if d.get("scope") == "file"
                      and (not private or d["symbol"] == name)]
        definitions = [d for d in candidates if d.get("role") == "definition"]
        definition = definitions[0] if len(definitions) == 1 else None
        asm_candidates = asm_by_name.get(name, [])
        asm_defs = assembler_definitions(asm_candidates)
        asm_definition = asm_defs[0] if len(asm_defs) == 1 else None
        type_views = []
        seen_views = set()
        for declaration in candidates:
            key = json.dumps(declaration["type"], sort_keys=True)
            if key not in seen_views:
                seen_views.add(key)
                type_views.append({"type": declaration["type"],
                                   "path": declaration["path"], "line": declaration["line"],
                                   "role": declaration["role"],
                                   "source_line": declaration.get("source_line")})
        signature_types = {json.dumps(d["type"], sort_keys=True) for d in candidates}
        if definition:
            type_info = {"status": "from_canonical_definition", "c_type": definition["type"],
                         "declaration": {"path": definition["path"], "line": definition["line"],
                                         "source_line": definition.get("source_line")},
                         "other_views": [view for view in type_views
                                         if view["path"] != definition["path"] or view["line"] != definition["line"]]}
            byte_count = scalar_size(definition["type"])
        elif len(signature_types) == 1:
            declaration = candidates[0]
            type_info = {"status": "from_declaration_census", "c_type": declaration["type"],
                         "declaration": {"path": declaration["path"], "line": declaration["line"],
                                         "role": declaration.get("role"),
                                         "source_line": declaration.get("source_line")},
                         "other_views": [view for view in type_views
                                         if view["path"] != declaration["path"] or view["line"] != declaration["line"]]}
            byte_count = scalar_size(declaration["type"])
        elif len(signature_types) > 1:
            type_info = {"status": "conflicting_declarations", "c_type": None,
                         "declaration": None, "other_views": type_views,
                         "reason": "File-scope declarations disagree in the declaration census."}
            if asm_definition:
                type_info["assembler_definition"] = {
                    "path": asm_definition["path"], "line": asm_definition["line"],
                    "source_line": asm_definition.get("source_line"), "type": asm_definition["type"]}
            byte_count = None
        elif asm_definition:
            type_info = {"status": "from_assembler_definition", "c_type": None,
                         "declaration": {"path": asm_definition["path"], "line": asm_definition["line"],
                                         "source_line": asm_definition.get("source_line")},
                         "assembler_type": asm_definition["type"], "other_views": type_views,
                         "element_bytes": assembler_width(asm_definition.get("type"))}
            byte_count = masm_data_size(asm_definition.get("source_line", ""),
                                        asm_definition.get("type", {}).get("directive", ""))
        elif asm_candidates:
            asm_types = {json.dumps(view.get("type"), sort_keys=True)
                         for view in asm_candidates}
            if len(asm_types) == 1:
                type_info = {"status": "from_assembler_declaration", "c_type": None,
                             "declaration": None, "other_views": type_views,
                             "assembler_type": asm_candidates[0].get("type"),
                             "assembler_views": [{"path": view["path"], "line": view["line"],
                                                  "source_line": view.get("source_line"),
                                                  "type": view.get("type")}
                                                 for view in asm_candidates],
                             "reason": "Consistent MASM EXTRN access type; C signedness and object extent are not implied."}
            else:
                type_info = {"status": "declaration_only", "c_type": None,
                             "declaration": None, "other_views": type_views,
                             "assembler_views": [{"path": view["path"], "line": view["line"],
                                                  "source_line": view.get("source_line"),
                                                  "type": view.get("type")}
                                                 for view in asm_candidates],
                             "reason": "Only conflicting assembler extern declarations are recorded; no definition type is present."}
            byte_count = None
        else:
            type_info = {"status": "missing", "c_type": None,
                         "declaration": None, "other_views": [],
                         "reason": "No file-scope object declaration is present in the census."}
            byte_count = None

        if byte_count is not None:
            size_info = {"status": "derived_from_declaration_census" if candidates else "derived_from_assembler_definition",
                         "bytes": byte_count,
                         "basis": "MSC /AL declaration type and literal extent from the canonical definition."}
        else:
            size_info = {"status": "missing", "bytes": None,
                         "reason": "No exact object extent follows from the available declaration or storage contract."}

        if private:
            extent = row["view"]["bytes"]
            if not definition or byte_count not in (None, extent):
                raise ValueError("inconsistent file definition " + name)
            size_info = {"status": "canonical_file_definition", "bytes": extent,
                         "basis": row["grounding"], "placement": row["view"],
                         "module": row.get("module")}
        owner_evidence = owners.get(name, [])
        extents = [item["DOS_extent_bytes"] for item in owner_evidence
                   if isinstance(item.get("DOS_extent_bytes"), int)]
        if size_info["bytes"] is None and extents and len(set(extents)) == 1:
            size_info = {"status": "canonical_storage_contract_extent", "bytes": extents[0],
                         "basis": "Current canonical source storage view; historical allocation extent is not implied."}
        measurement = measured.get(name)
        if size_info["bytes"] is None and definition and measurement:
            path = definition["path"]
            if (measurement["path"] != path or
                    hashlib.sha256((ROOT / path).read_bytes()).hexdigest() != measurement["source_sha256"]):
                raise ValueError("stale definition extent for " + name + "; run tools/declaration_extents.py --write")
            size_info = {"status": "compiler_measured_definition_extent", "bytes": measurement["bytes"],
                         "basis": "Pinned MSC sizeof over the unique canonical definition; not a historical allocation-boundary claim.",
                         "evidence": {"path": "evidence/semantic/declarations/extents.json", "name": name}}
        if measurement and measurement.get('kind') == 'assembly_view' and asm_definition:
            path = measurement['path']
            if (path != asm_definition['path'] or
                    hashlib.sha256((ROOT / path).read_bytes()).hexdigest() != measurement['source_sha256']):
                raise ValueError('stale assembly extent for ' + name + '; run tools/declaration_extents.py --write')
            consumer = measurement.get('consumer_source')
            if consumer and hashlib.sha256((ROOT / consumer).read_bytes()).hexdigest() != measurement['consumer_sha256']:
                raise ValueError('stale assembly access proof for ' + name)
            size_info = {'status': 'recorded_assembly_view_extent', 'bytes': measurement['bytes'],
                         'basis': 'Symbolic canonical assembly emission/access view; not an independent allocation or C array capacity.',
                         'extent_verdict': measurement['extent_verdict'],
                         'evidence': {'path': 'evidence/semantic/declarations/extents.json', 'name': name}}
            type_info['assembly_storage_view'] = {key: measurement[key] for key in (
                'element_type', 'extent_verdict', 'historical_allocation_claim', 'expression')}
            for key in ('owner', 'owner_offset_bytes', 'count', 'stride_bytes', 'consumer_limit', 'overlap'):
                if key in measurement:
                    type_info['assembly_storage_view'][key] = measurement[key]
        if measurement and measurement.get('kind') == 'runtime_view':
            if measurement['runtime_binding'] != runtime_bindings.get(name):
                raise ValueError('stale runtime extent binding for ' + name)
            consumer = measurement.get('consumer_source')
            if consumer and hashlib.sha256((ROOT / consumer).read_bytes()).hexdigest() != measurement['consumer_sha256']:
                raise ValueError('stale runtime access proof for ' + name)
            size_info = {'status': 'recorded_runtime_view_extent', 'bytes': measurement['bytes'],
                         'basis': 'Accepted pinned historical runtime data; the record distinguishes a complete table from an accessed word.',
                         'extent_verdict': measurement['extent_verdict'],
                         'evidence': {'path': 'evidence/semantic/declarations/extents.json', 'name': name}}
            type_info['runtime_storage_view'] = {key: measurement[key] for key in (
                'element_type', 'extent_verdict', 'historical_allocation_claim', 'expression')}
        if size_info["bytes"] is None and asm_definition:
            extent = masm_data_size(asm_definition.get("source_line", ""),
                                    asm_definition.get("type", {}).get("directive", ""))
            if extent is not None:
                size_info = {"status": "derived_from_assembler_definition", "bytes": extent,
                             "basis": "Width and literal item count of the canonical MASM definition; conflicting C views remain recorded."}
        if type_info["c_type"] is None and owner_evidence:
            declarations_from_contract = {item.get("C_declaration") for item in owner_evidence
                                          if item.get("C_declaration")}
            if len(declarations_from_contract) == 1:
                type_info["declared_type_spelling"] = next(iter(declarations_from_contract))
                type_info["type_source"] = "evidence/canonical/storage.json"
        if definition:
            owner_info = {"status": "canonical_definition", "canonical_source": definition["path"],
                          "line": definition["line"], "historical_owner": ownership.get(name, []),
                          "storage_contracts": owner_evidence}
        elif asm_definition:
            owner_info = {"status": "assembler_definition", "canonical_source": asm_definition["path"],
                          "line": asm_definition["line"], "historical_owner": ownership.get(name, []),
                          "storage_contracts": owner_evidence,
                          "definition": {"source_line": asm_definition.get("source_line"),
                                         "type": asm_definition.get("type")}}
        elif owner_evidence:
            owner_info = {"status": "storage_contract", "canonical_source": owner_evidence[0]["canonical_source"],
                          "line": None, "historical_owner": ownership.get(name, []),
                          "storage_contracts": owner_evidence}
        else:
            owner_info = {"status": "missing", "canonical_source": None, "line": None,
                          "historical_owner": ownership.get(name, []), "storage_contracts": [],
                          "reason": "No canonical file-scope definition or storage-owner contract is recorded."}

        model = meanings.get(name, [])
        if model:
            meaning_info = {"status": "recorded", "evidence": model}
        else:
            meaning_source = definition or asm_definition
            comment = (source_comment(meaning_source["path"], meaning_source["line"])
                       if meaning_source else None)
            if comment:
                meaning_info = {"status": "source_comment", "evidence": [{
                    "meaning": comment["text"], "source": "source_comment",
                    "path": meaning_source["path"], "line": comment["line"]}]}
            else:
                meaning_info = {"status": "missing", "evidence": [],
                                "reason": "No field registry or leading source comment assigns a meaning to this symbol."}
        symbol = symbol_registry.get("data", {}).get(name, {})
        if name in runtime_bindings:
            if owner_info["status"] == "missing":
                owner_info = {**owner_info, "status": "runtime_library_member",
                              "runtime_member": runtime_bindings[name],
                              "reason": "Exact public in an accepted pinned runtime data contribution; no game definition is invented."}
            if meaning_info["status"] == "missing" and symbol.get("grounding"):
                meaning_info = {"status": "runtime_public_evidence", "evidence": [{
                    "meaning": symbol["grounding"], "source": "layout/symbols.json",
                    "record_id": name, "runtime_member": runtime_bindings[name]}]}
        if symbol.get("name_kind") in NAME_KINDS:
            name_kind, name_kind_status = symbol["name_kind"], "recorded"
        elif re.fullmatch(r"(?:[gsb]_[0-9A-Fa-f]{4}|fd_[0-9A-Fa-f]{4}_[0-9A-Fa-f]{4})", row["name"]):
            name_kind, name_kind_status = "opaque", "derived_from_address_spelling"
        elif private:
            name_kind, name_kind_status = "descriptive", "canonical_source_spelling"
        else:
            name_kind, name_kind_status = "unrecorded", "missing"
        save_records = row.get("save_records", [])
        result.append({
            "id": name,
            "name": row["name"],
            **({"initial_bytes": file_initializer(row)} if private else {}),
            "name_kind": name_kind,
            "name_kind_status": name_kind_status,
            "category": row["category"],
            "category_status": row["category_status"],
            "disposition": row["disposition"],
            "type": type_info,
            "size_bytes": size_info,
            "owner": owner_info,
            "meaning": meaning_info,
            "save_records": save_records,
            "save_status": "serialized" if save_records else "not_in_save_record_table",
            "readers": sorted(
                [{**item, "name": fn_names.get(item["function_id"])} for item in readers[name]],
                key=lambda x: (x["function_id"], json.dumps(x["evidence"], sort_keys=True))),
            "writers": sorted(
                [{**item, "name": fn_names.get(item["function_id"])} for item in writers[name]],
                key=lambda x: (x["function_id"], json.dumps(x["evidence"], sort_keys=True))),
            "address": {"segment": row.get("seg"), "offset": row.get("off")},
            "classification_reason": row.get("reason"),
        })
    attach_storage_views(result, read_json(ROOT / "src/program.json"), symbol_registry, storage, declarations)
    aliases = []
    census_aliases = {row["alias"]: row for row in declarations.get("aliases", [])}
    for alias, target in sorted(program["data_aliases"].items()):
        symbol = symbol_registry.get("data", {}).get(alias, {})
        census = census_aliases.get(alias, {})
        aliases.append({"name": alias, "target_id": target,
                        "offset": symbol.get("offset", census.get("offset")),
                        "kind": symbol.get("kind", census.get("kind")),
                        "reason": symbol.get("reason", census.get("reason")),
                        "view": symbol.get("view", census.get("view"))})
    return {"schema": "simant-semantic-export-globals-v1", "globals": result, "aliases": aliases}


def types_topic(declarations, functions, globals_document):
    typedefs = [{"id": row["id"], "name": row["name"], "type": row["type"],
                 "path": row["path"], "line": row["line"],
                 "source_line": row.get("source_line"), "scope": row["scope"]}
                for row in declarations["declarations"] if row["kind"] == "typedef"]
    records = declarations.get("records", [])
    record_ids = {row["id"] for row in records}
    unresolved = set()

    def visit(value):
        if isinstance(value, dict):
            record = value.get("record")
            if isinstance(record, str) and record not in record_ids:
                unresolved.add(record)
            for child in value.values():
                visit(child)
        elif isinstance(value, list):
            for child in value:
                visit(child)

    visit(typedefs)
    visit(records)
    visit([row["signature"].get("type") for row in functions["functions"]])
    visit([row["type"].get("c_type") for row in globals_document["globals"]])
    return {"schema": "simant-semantic-export-types-v1", "typedefs": typedefs,
            "records": records,
            "record_groups": declarations.get("record_groups", []),
            "unresolved_records": [{"id": name, "status": "incomplete_or_unregistered"}
                                   for name in sorted(unresolved)]}


def comment_block(lines, index):
    i = index - 1
    while i >= 0 and not lines[i].strip():
        i -= 1
    if i < 0:
        return None
    if "*/" in lines[i]:
        end = i
        while i >= 0 and "/*" not in lines[i]:
            i -= 1
        if i >= 0:
            return {"text": "\n".join(lines[i:end + 1]).strip(), "line": i + 1}
    if lines[i].lstrip().startswith("//"):
        end = i
        while i >= 0 and lines[i].lstrip().startswith("//"):
            i -= 1
        return {"text": "\n".join(lines[i + 1:end + 1]).strip(), "line": i + 2}
    if lines[i].lstrip().startswith(";"):
        end = i
        while i >= 0 and lines[i].lstrip().startswith(";"):
            i -= 1
        text = "\n".join(line.lstrip()[1:].lstrip() for line in lines[i + 1:end + 1])
        return {"text": text.strip(), "line": i + 2}
    return None


def preceding_comment(lines, index):
    comment = comment_block(lines, index)
    return comment["text"] if comment else None


def source_comment(path, line):
    if not path or not isinstance(line, int):
        return None
    source = ROOT / path
    if not source.is_file():
        return None
    lines = source.read_text(encoding="latin1").splitlines()
    return comment_block(lines, line - 1) if 0 < line <= len(lines) else None


def assembly_register_comments(lines, index):
    comments = []
    before = comment_block(lines, index)
    if before:
        for offset, line in enumerate(before["text"].splitlines()):
            cleaned = line.lstrip().removeprefix(";").strip()
            if re.search(r"\b(?:ax|bx|cx|dx|si|di|bp|sp|cs|ds|es|ss|carry|zero|flags)\b\s*(?:=|:)|"
                         r"\b(?:inputs?|outputs?|returns?|result|clobbers?|preserv(?:es|ed)|carry set|carry clear)\b",
                         cleaned, re.I):
                comments.append({"line": before["line"] + offset, "text": cleaned})
    i = index + 1
    while i < len(lines):
        if not lines[i].strip():
            i += 1
            continue
        if not lines[i].lstrip().startswith(";"):
            break
        cleaned = lines[i].lstrip()[1:].strip()
        if re.search(r"\b(?:ax|bx|cx|dx|si|di|bp|sp|cs|ds|es|ss|carry|zero|flags)\b\s*(?:=|:)|"
                     r"\b(?:inputs?|outputs?|returns?|result|clobbers?|preserv(?:es|ed)|carry set|carry clear)\b",
                     cleaned, re.I):
            comments.append({"line": i + 1, "text": cleaned})
        i += 1
    deduped = {(row["line"], row["text"]): row for row in comments}
    return list(deduped.values())


def function_purpose(fn, symbol, source, signature):
    if signature.get("status") == "not_callable_data_label":
        return {"status": "not_applicable", "text": None,
                "evidence": [{"source": "assembly_source", **signature.get("source", {})}]}
    for key in ("purpose", "meaning"):
        value = symbol.get(key)
        if isinstance(value, str) and value.strip():
            return {"status": "recorded", "text": value,
                    "evidence": [{"source": "layout/symbols.json", "field": key}]}
    declaration = signature.get("declaration", {})
    comment_source = (declaration if declaration.get("role") == "definition" else source)
    comment = source_comment(comment_source.get("path"), comment_source.get("line"))
    if comment and comment["text"]:
        return {"status": "source_comment", "text": comment["text"],
                "evidence": [{"source": "source_comment", "path": comment_source["path"],
                              "line": comment["line"]}]}
    return {"status": "missing", "text": None, "evidence": [],
            "reason": "No function-purpose registry entry or leading source comment is available."}


def constant_topic():
    result = []
    for path in sorted((ROOT / "include").glob("*_ids.h")):
        rel = path.relative_to(ROOT).as_posix()
        lines = path.read_text(encoding="cp1252").splitlines()
        i = 0
        while i < len(lines):
            start = i
            logical = lines[i]
            while logical.rstrip().endswith("\\") and i + 1 < len(lines):
                logical = logical.rstrip()[:-1] + lines[i + 1].lstrip()
                i += 1
            match = re.match(r"^\s*#\s*define\s+([A-Za-z_]\w*)(\([^\n]*?\))?\s*(.*)$", logical)
            if match:
                value_expression = match[3].strip() or None
                prior = lines[start - 1].strip() if start else ""
                guard = re.fullmatch(r"#\s*ifndef\s+" + re.escape(match[1]) + r"\s*", prior)
                if not (value_expression is None and guard):
                    result.append({"name": match[1], "parameters": match[2],
                                   "value_expression": value_expression,
                                   "header": rel, "line": start + 1,
                                   "evidence_comment": preceding_comment(lines, start)})
            i += 1
    return {"schema": "simant-semantic-export-constants-v1", "constants": result}


def state_machines_topic():
    registries = [
        "evidence/semantic/ant-model/state-machines.json",
        "evidence/semantic/world-model/state-machines.json",
        "evidence/semantic/yard-model/state-machines.json",
        "evidence/semantic/game-model/state-machines.json",
    ]
    machines = []
    for path in registries:
        document = read_json(ROOT / path)
        for item in document.get("machines", []):
            machines.append({"registry": path, "machine": item})
    schedule_path = "evidence/semantic/execution-model/schedule.json"
    schedule = read_json(ROOT / schedule_path)
    return {"schema": "simant-semantic-export-state-machines-v1",
            "machines": machines,
            "entity_lifecycle": read_json(ROOT / "evidence/semantic/ant-model/lifecycle.json"),
            "execution_schedule": {"registry": schedule_path,
                                  "startup": schedule.get("startup", []),
                                  "new_game": schedule.get("new_game", []),
                                  "outer_loop": schedule.get("outer_loop", []),
                                  "simulation_step": schedule.get("simulation_step", []),
                                  "transitions": schedule.get("transitions", []),
                                  "timers": schedule.get("timers", []),
                                  "cross_edition": read_json(
                                      ROOT / "evidence/semantic/scheduling/clocks.json")["cross_edition"],
                                  "uncertainties": schedule.get("uncertainties", [])}}


def rng_topic(rng, program, symbol_registry):
    name_to_ids = defaultdict(list)
    for row in program["functions"]:
        name_to_ids[row["name"]].append(row["id"])

    runtime_c_names = defaultdict(list)
    for public, record in symbol_registry.get("runtime", {}).items():
        if record.get("kind") == "data" or not public.startswith("_"):
            continue
        runtime_c_names[public[1:]].append({
            "public": public, "library": record.get("library"), "member": record.get("member"),
            "address": f"{record.get('unit')}:{record.get('seg', 0):04X}:{record.get('off', 0):04X}",
            "function_ids": name_to_ids.get(public, []),
        })

    def resolve(name):
        values = name_to_ids.get(name, [])
        if len(values) == 1:
            return values[0], None
        if values:
            return None, None
        runtime_values = runtime_c_names.get(name, [])
        if len(runtime_values) != 1:
            return None, None
        runtime = runtime_values[0]
        function_ids = runtime["function_ids"]
        if len(function_ids) == 1:
            return function_ids[0], runtime
        return None, runtime

    consumers = []
    for row in rng.get("consumers", []):
        caller_id, caller_runtime = resolve(row.get("caller"))
        callee_id, callee_runtime = resolve(row.get("callee"))
        status = ("resolved" if caller_id and callee_id else
                  "resolved_runtime_public" if caller_id and callee_runtime else
                  "missing_symbol_reference")
        consumers.append({
            "caller_id": caller_id, "caller_name": row.get("caller"),
            "callee_id": callee_id, "callee_name": row.get("callee"),
            "caller_runtime_public": caller_runtime, "callee_runtime_public": callee_runtime,
            "subsystem": row.get("subsystem"), "condition": row.get("condition"),
            "citation": row.get("citation"),
            "reference_status": status,
        })
    return {"schema": "simant-semantic-export-rng-v1",
            "implementations": rng.get("implementations", []),
            "evaluation_order": rng.get("evaluation_order", []),
            "consumers": consumers,
            "consumer_scope": rng.get("scope"),
            "original_call_edges": rng.get("original_edges", []),
            "instruction_count_explanations": rng.get("instruction_count_explanations", [])}


def presentation_topic(execution_effects):
    path = "evidence/semantic/presentation/effects.json"
    cross_version = read_json(ROOT / path)
    return {"schema": "simant-semantic-export-presentation-v1",
            "execution_model": {"registry": "evidence/semantic/execution-model/presentation-effects.json",
                                "scope": execution_effects.get("scope"),
                                "decisions": execution_effects.get("decisions", []),
                                "effects": execution_effects.get("effects", []),
                                "bounded_checks": execution_effects.get("bounded_checks", [])},
            "cross_version_registry": {"registry": path,
                                       "references": cross_version.get("references", []),
                                       "graph": cross_version.get("graph", {}),
                                       "inferred_classes": cross_version["inferred_classes"],
                                       # Only the original cohort has incidence measurements.
                                       "effects": cross_version["effects"] + cross_version["additional_effects"]}}


def save_records_topic(program):
    from dos.acceptance import save_schema

    source_layout = save_schema()
    documented_layout = formats.save_layout()
    if len(source_layout) != len(documented_layout):
        raise ValueError("canonical SaveRec table and documented save layout have different record counts")
    for source_row, documented_row in zip(source_layout, documented_layout):
        index, offset, byte_count, element_size, expression = source_row
        doc_index, doc_offset, doc_size, doc_count, doc_name = documented_row
        if (index, offset, element_size, byte_count, expression) != (
                doc_index, doc_offset, doc_size, doc_size * doc_count, doc_name):
            raise ValueError(f"SaveRec source/docs mismatch at record {index}: {source_row} != {documented_row}")

    rows = []
    data_aliases = program["data_aliases"]
    data_ids = {row["id"] for row in program["data"]}
    for index, offset, byte_count, element_size, expression in source_layout:
        match = re.fullmatch(r"\(?\s*([A-Za-z_]\w*)(?:\s*\+\s*(\d+))?\s*\)?", expression)
        symbol = match[1] if match else None
        interior_offset = int(match[2]) if match and match[2] else 0
        target = data_aliases.get(symbol, symbol) if symbol else None
        rows.append({"index": index, "stream_offset": offset, "element_size": element_size,
                     "count": byte_count // element_size, "byte_length": byte_count,
                     "source_expression": expression, "symbol": symbol,
                     "interior_offset": interior_offset,
                     "global_id": target if target in data_ids else None,
                     "reference_status": "resolved" if target in data_ids else "missing_global"})
    return {"schema": "simant-semantic-export-save-records-v1", "terminator_count": 0,
            "active_record_count": len(rows), "stream_bytes": rows[-1]["stream_offset"] + rows[-1]["byte_length"],
            "source": "src/ui/save_load.c via dos.acceptance.save_schema, reconciled with docs/formats.md via tools.formats.save_layout",
            "records": rows}


def resources_topic():
    text = (ROOT / "docs/formats.md").read_text(encoding="utf-8")
    table = {}
    in_table = False
    for line in text.splitlines():
        if line.strip() == "| Kind | DOS label | Shipped IDs / payload |":
            in_table = True
            continue
        if in_table and not line.startswith("|"):
            break
        if not in_table or not line.startswith("|") or line.lstrip().startswith("| ---"):
            continue
        cells = [part.strip() for part in line.strip().strip("|").split("|")]
        if len(cells) < 3 or not re.fullmatch(r"[0-9/]+", cells[0]):
            continue
        ids = [int(value) for value in cells[0].split("/")]
        names = cells[1].split("/")
        for ident, name in zip(ids, names):
            table[ident] = {"name": name.strip(), "description": cells[2]}
    kinds = []
    for ident, name in enumerate(formats.KINDS):
        documented = table.get(ident)
        if documented and documented["name"] != name:
            raise ValueError(f"resource kind mismatch at {ident}: {name} != {documented['name']}")
        description = documented["description"] if documented else None
        kinds.append({"id": ident, "name": name, "description": description,
                      "documentation_status": "documented" if description else "missing",
                      "source": "tools/formats.py KINDS and docs/formats.md kind table"})
    return {"schema": "simant-semantic-export-resources-v1", "resource_kinds": kinds}


def audio_topic():
    topic = {**read_json(audio.MODEL), "compiled": audio.compiled(), "songs": audio.songs()}
    # Invert the registry once so a mixer can start with either resource kind.
    for song, rows in ((True, topic["songs"]), (False, topic["compiled"]["effects"])):
        prefix = "SONG_" if song else "SND_"
        symbols = {v: k for k, v in audio.ids().items() if k.startswith(prefix)}
        for row in rows:
            row["symbol"] = symbols.get(row["id"])
            row["request_sites"] = [
                i for i, site in enumerate(topic["requests"])
                if (site["api"] == "myBeginSong") == song and row["id"] in site.get("ids", ())
            ]
    return topic


EDGE_REGISTRIES = (
    "evidence/semantic/execution-model/rng.json",
    "evidence/semantic/presentation/effects.json",
    "evidence/semantic/adjacency/classification.json",
    "evidence/semantic/yard-model/state-machines.json",
    "evidence/semantic/world-model/state-machines.json",
    "evidence/semantic/game-model/state-machines.json",
    "evidence/semantic/logical-ops/operations.json",
)


def edge_byte_ranges(window, globals_by_id):
    """Intersect a signed byte window with declared extents, retaining overlaps and gaps."""
    origin = globals_by_id[window["base"]]["address"]
    frame = origin["segment"] * 16
    low, high = window["first"], window["last"]
    spans = []
    for item in globals_by_id.values():
        address = item["address"]
        length = item["size_bytes"]["bytes"]
        if not length or not address or address["segment"] is None:
            continue
        start = address["segment"]*16 + address["offset"] - frame
        # The effective offset wraps within the original base segment.
        for wrap in (-65536, 0, 65536):
            delta = wrap - origin["offset"]
            first = max(low, max(start, 0) + delta)
            last = min(high, min(start + length, 65536) - 1 + delta)
            if first <= last:
                spans.append(dict(first=first, last=last, global_id=item["id"],
                                  byte_index=first - delta - start))
    result = []
    cursor = low
    for span in sorted(spans, key=lambda x: (x["first"], x["global_id"])):
        if cursor < span["first"]:
            result.append(dict(first=cursor, last=span["first"]-1, global_id=None, byte_index=None))
        result.append(span)
        cursor = max(cursor, span["last"]+1)
    if cursor <= high:
        result.append(dict(first=cursor, last=high, global_id=None, byte_index=None))
    return result


def comparison_topic():
    """Include the evidence itself so consumers can work from the export alone."""
    root = ROOT / "evidence/semantic"
    adjacency = read_json(root / "adjacency/classification.json")
    return {
        "windows": read_json(root / "windows/differences.json"),
        "mac": read_json(root / "mac/differences.json"),
        "adjacency": {"scope": adjacency["cross_edition_scope"],
                      "cases": [{"id": row["id"], "dos": row["effect"],
                                 "reached_in_play": row["reached_in_play"], **row["cross_edition"]}
                                for row in adjacency["findings"]]},
        "unknowns": read_json(root / "unknowns/findings.json")["cross_edition"],
        "world_model": read_json(root / "world-model/state-machines.json")["cross_edition"],
    }


def contracts_topic(data):
    artifacts = []

    def add(kind, path, details=None):
        file = ROOT / path
        if not file.exists():
            artifacts.append({"kind": kind, "path": path, "status": "missing", "details": details or {}})
            return
        row = {"kind": kind, "path": path, "status": "present",
               "sha256": hashlib.sha256(file.read_bytes()).hexdigest()}
        if details:
            row["details"] = details
        if path.startswith("oracle/schema/") and path.endswith(".json"):
            schema = read_json(file)
            row["title"] = schema.get("title")
            row["schema_id"] = schema.get("$id")
        artifacts.append(row)

    for path in sorted((ROOT / "oracle/schema").glob("*.json")):
        add("oracle_schema", path.relative_to(ROOT).as_posix())
    add("conditional_cases", "oracle/schema/conditional-cases-v1.json",
        {"reference_results": "evidence/semantic/verification/conditional-v1.json"})
    add("conditional_reference", "evidence/semantic/verification/conditional-v1.json")
    add("statistics_schema", "oracle/schema/statistical-sample-v1.json")
    for file in sorted((ROOT / "evidence/semantic/verification").glob("statistics*.json")):
        add("statistics_reference", file.relative_to(ROOT).as_posix())
    add("verification_results", "evidence/semantic/verification/results-v1.json")
    add("invariants_implementation", "oracle/invariants.py",
        {"snapshot_schema": "oracle/schema/snapshot-v1.json"})
    add("invariants_test", "tests/test_semantic_verification.py")
    add("cross_version_comparison", "evidence/semantic/windows/differences.json")
    add("mac_comparison", "evidence/semantic/mac/differences.json")
    add("unknowns", "evidence/semantic/unknowns/findings.json")
    add("death-continuation", portable_state.REGISTRY.relative_to(ROOT).as_posix(),
        next(row for row in read_json(portable_state.REGISTRY)["objects"]
             if row["id"] == "death-continuation"))
    add("adjacency_classification", "evidence/semantic/adjacency/classification.json")
    add("declaration_behaviour", "evidence/semantic/declarations/behaviour.json")
    edges = [{"registry": path, **row} for path in EDGE_REGISTRIES
             for row in read_json(ROOT / path).get("edge_cases", [])]
    globals_by_id = {row["id"]: row for row in data["globals"]}
    for edge in edges:
        for window in edge.get("byte_windows", []):
            window["ranges"] = edge_byte_ranges(window, globals_by_id)
    return {"schema": "simant-semantic-export-contracts-v1", "artifacts": artifacts,
            "edge_cases": edges, "cross_edition": comparison_topic()}


def commands_topic(program):
    path = ROOT / "evidence/semantic/commands/verify.py"
    spec = importlib.util.spec_from_file_location("semantic_commands", path)
    verifier = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(verifier)
    return verifier.export_topic(program)


def input_paths():
    import coverage as behavioural_coverage
    paths = {
        "src/program.json", "layout/manifest.json", "layout/symbols.json", "layout/oracle.lock.json",
        "evidence/semantic/classification-overrides.json",
        "evidence/semantic/content/catalogue.json",
        "evidence/semantic/content/derive.py",
        "evidence/semantic/content/artwork.py",
        "assets/FONT1", "assets/FONT2", "assets/FONT3", "assets/FONT4",
        "evidence/semantic/content/cross-edition.json",
        "evidence/semantic/mac/differences.json",
        "evidence/semantic/scheduling/clocks.json",
        "evidence/semantic/unknowns/findings.json",
        "evidence/semantic/declarations/inventory.json",
        "evidence/semantic/declarations/conflicts.json",
        "evidence/semantic/declarations/behaviour.json",
        "tools/declaration_behaviour.py", "tools/declaration_cases.py", "tools/declaration_extents.py",
        "evidence/semantic/state/portable-state.json", "oracle/portable_state.py", "oracle/checkpoint.py",
        declaration_behaviour.WINDOW_REVIEW,
        "evidence/semantic/declarations/abi-probe.json",
        "evidence/semantic/declarations/extents.json",
        "evidence/canonical/storage.json",
        "evidence/semantic/ant-model/fields.json",
        "evidence/semantic/ant-model/state-machines.json",
        "evidence/semantic/ant-model/lifecycle.json",
        "evidence/semantic/world-model/fields.json",
        "evidence/semantic/world-model/state-machines.json",
        "evidence/semantic/yard-model/fields.json",
        "evidence/semantic/yard-model/state-machines.json",
        "evidence/semantic/game-model/fields.json",
        "evidence/semantic/game-model/state-machines.json",
        "evidence/semantic/commands/catalogue.json",
        "evidence/semantic/commands/verify.py",
        "evidence/semantic/yard-model/verify.py",
        "evidence/canonical/audio-track-owner/shipped_domain.py",
        "evidence/semantic/execution-model/schedule.json",
        "evidence/semantic/execution-model/rng.json",
        "evidence/semantic/execution-model/presentation-effects.json",
        "evidence/semantic/presentation/effects.json",
        "evidence/semantic/audio/model.json", "tools/audio.py", "assets/SOUND.NDX", "assets/SOUND.DAT",
        "evidence/semantic/windows/differences.json",
        "evidence/semantic/adjacency/classification.json",
        "evidence/semantic/verification/conditional-v1.json",
        "evidence/semantic/verification/results-v1.json",
        "docs/formats.md", "tools/semantic.py", "tools/declarations.py", "tools/formats.py",
        "tools/csrc.py", "tools/resource_domains.py",
        "tools/export.py", "dos/acceptance.py", "oracle/invariants.py",
        "tests/test_semantic_verification.py", "evidence/semantic/export-schema.json",
    }
    paths.update(EDGE_REGISTRIES)
    paths.update(("evidence/semantic/presentation/yard_stamp.py",
                  "evidence/semantic/game-model/selectors.py",
                  "evidence/semantic/world-model/queen_edge.py"))
    paths.update(behavioural_coverage.input_paths())
    paths.update(behavioural_coverage.logical_inputs())
    paths.update(p for p in ("tools/coverage_runs.py", "build/current/semantic/coverage/measurements.json",
                             behavioural_coverage.VECTOR_PATH) if (ROOT / p).is_file())
    paths.update(p.relative_to(ROOT).as_posix() for p in (ROOT / "src").rglob("*")
                 if p.is_file() and p.suffix.lower() in {".c", ".h", ".asm"})
    paths.update(p.relative_to(ROOT).as_posix() for p in (ROOT / "include").rglob("*_ids.h") if p.is_file())
    paths.update(p.relative_to(ROOT).as_posix() for p in (ROOT / "oracle/schema").glob("*.json") if p.is_file())
    paths.update(p.relative_to(ROOT).as_posix() for p in (ROOT / "evidence/semantic/verification").glob("statistics*.json") if p.is_file())
    if (ROOT / "assets/SIMANT.EXE").exists():
        paths.add("assets/SIMANT.EXE")
    for stem in ("SHARED", "HCEGANT"):
        for suffix in ("DAT", "NDX"):
            paths.add(f"assets/{stem}.{suffix}")
    return sorted(paths)


def source_revision():
    try:
        run = subprocess.run(["git", "rev-parse", "HEAD"], cwd=ROOT, text=True,
                             capture_output=True, check=True)
        return run.stdout.strip()
    except (OSError, subprocess.CalledProcessError):
        return None


def declaration_topics(program, declarations, symbol_registry):
    """Build the two inputs to the view review, including the verified logical types."""
    storage = read_json(ROOT / "evidence/canonical/storage.json")
    manifest = read_json(ROOT / "layout/manifest.json")
    functions = function_topic(program, declarations, symbol_registry, manifest)
    data = global_topic(program, declarations, symbol_registry, storage)
    logical = declaration_behaviour.check(declarations, functions["functions"], data["globals"])
    for row in data["globals"]:
        row["logical_type"] = logical.get(row["id"])
    return functions, data


def portable_classes(program, data):
    """Keep the live checkpoint census separate from additional export views."""
    registry = read_json(portable_state.REGISTRY)
    if any(r["registry"] == "file_definition" for r in program["data"]):
        for kind, names in registry["file_definition_override"].items():
            registry["override"].setdefault(kind, []).extend(names)
    sizes = {row["id"]: row["size_bytes"]["bytes"] for row in data["globals"]}
    inventory = []
    for row in program["data"]:
        group = checkpoint.group(row)
        if row["registry"] == "file_definition" and group == "unresolved":
            # The portable registry keeps opaque storage and pointers on the machine side.
            group = "historical_machine"
        inventory.append(dict(id=row["id"], category=row["category"], length=sizes[row["id"]], group=group))
    classes = portable_state.classify(inventory, [], registry)
    for row in data["globals"]:
        row["portable_state_class"] = classes[row["id"]]


def write_export(program, output=OUT):
    output.mkdir(parents=True, exist_ok=True)
    declarations = read_json(ROOT / "evidence/semantic/declarations/inventory.json")
    execution_effects = read_json(ROOT / "evidence/semantic/execution-model/presentation-effects.json")
    rng = read_json(ROOT / "evidence/semantic/execution-model/rng.json")
    symbol_registry = symbols.load()
    functions, data = declaration_topics(program, declarations, symbol_registry)
    portable_classes(program, data)
    topics = {
        "functions": functions,
        "globals": data,
        "types": None,
        "constants": constant_topic(),
        "state-machines": state_machines_topic(),
        "rng-consumers": rng_topic(rng, program, symbol_registry),
        "presentation-effects": presentation_topic(execution_effects),
        "audio": audio_topic(),
        "save-records": save_records_topic(program),
        "resources": resources_topic(),
        "content": {**read_json(ROOT / "evidence/semantic/content/catalogue.json"),
                    "cross_edition": read_json(ROOT / "evidence/semantic/content/cross-edition.json")},
        "contracts": contracts_topic(data),
        "commands": commands_topic(program),
    }
    topics["types"] = types_topic(declarations, topics["functions"], topics["globals"])
    import coverage as behavioural_coverage
    topics["coverage"] = behavioural_coverage.build(topics["functions"]["functions"],
                                                   topics["save-records"]["records"])
    files = {name: f"{name}.json" for name in topics}
    missing = []

    def note(topic, ident, field, reason):
        missing.append({"topic": topic, "id": ident, "field": field, "reason": reason})

    for row in topics["functions"]["functions"]:
        if row["name_kind"] == "unrecorded":
            note("functions", row["id"], "name_kind", "No symbol name-kind annotation is present.")
        if row["signature"]["status"] in {"missing", "conflicting_declarations"}:
            note("functions", row["id"], "signature", row["signature"].get("reason", row["signature"]["status"]))
        if row["source"]["status"] == "missing":
            note("functions", row["id"], "source", row["source"]["reason"])
        if row["purpose"]["status"] == "missing":
            note("functions", row["id"], "purpose", row["purpose"]["reason"])
    for row in topics["globals"]["globals"]:
        if row["name_kind"] == "unrecorded":
            note("globals", row["id"], "name_kind", "No symbol name-kind annotation is present.")
        for field in ("type", "size_bytes", "owner", "meaning"):
            value = row[field]
            if value["status"] in {"missing", "declaration_only", "conflicting_declarations"}:
                note("globals", row["id"], field, value.get("reason", value["status"]))
    for row in topics["rng-consumers"]["consumers"]:
        if row["reference_status"] not in {"resolved", "resolved_runtime_public"}:
            note("rng-consumers", f"{row['caller_name']}->{row['callee_name']}", "function_reference",
                 "The RNG registry name did not resolve uniquely in the function inventory.")
    for row in topics["save-records"]["records"]:
        if row["reference_status"] != "resolved":
            note("save-records", row["index"], "global_id", "The SaveRec expression did not resolve to a primary global.")
    for row in topics["constants"]["constants"]:
        if row["evidence_comment"] is None:
            note("constants", row["name"], "evidence_comment", "No immediately preceding comment was found.")
    for row in topics["contracts"]["artifacts"]:
        if row["status"] != "present":
            note("contracts", row["path"], "artifact", "Referenced contract file is absent.")
    for gap in topics["coverage"]["gaps"]:
        note("coverage", gap["id"], gap["reason"], gap["detail"])
    for row in topics["commands"]["commands"]:
        for question in row["unknowns"]:
            note("commands", row["id"], "contract", question)
    for row in topics["commands"]["unknowns"]:
        note("commands", "catalogue", "coverage_scope", row["question"])

    hashes, missing_inputs = {}, []
    for relative in input_paths():
        path = ROOT / relative
        if not path.is_file():
            missing_inputs.append(relative)
        else:
            hashes[relative] = hashlib.sha256(path.read_bytes()).hexdigest()

    counts = {
        "functions": len(topics["functions"]["functions"]),
        "globals": len(topics["globals"]["globals"]) + len(topics["globals"]["aliases"]),
        "types": sum(len(topics["types"][key]) for key in
                     ("typedefs", "records", "record_groups", "unresolved_records")),
        "constants": len(topics["constants"]["constants"]),
        "state-machines": len(topics["state-machines"]["machines"]),
        "rng-consumers": len(topics["rng-consumers"]["consumers"]),
        "presentation-effects": (len(topics["presentation-effects"]["execution_model"]["effects"])
                                 + len(topics["presentation-effects"]["cross_version_registry"]["effects"])),
        "save-records": len(topics["save-records"]["records"]),
        "resources": len(topics["resources"]["resource_kinds"]),
        "content": len(topics["content"]["items"]),
        "audio": len(topics["audio"]["requests"]),
        "contracts": len(topics["contracts"]["artifacts"]) + len(topics["contracts"]["edge_cases"]),
        "coverage": len(topics["coverage"]["rows"]),
        "commands": len(topics["commands"]["commands"]),
    }
    for name, document in topics.items():
        atomic_write_text(output / files[name], json.dumps(document, indent=2) + "\n")
    missing_counts = Counter(f"{row['topic']}.{row['field']}" for row in missing)
    index = {
        "schema": "simant-semantic-export-index-v1",
        "source_revision": {"git_head": source_revision(),
                            "basis": "Input hashes identify the exact working-tree bytes used."},
        "generator": "tools/export.py",
        "semantic_graph": {"verified_object_fixups": program.get("verified_object_fixups", False),
                           "function_count": len(program["functions"]),
                           "global_count": len(program["data"]),
                           "edge_count": len(program["edges"]),
                           "scope": program.get("scope", {})},
        "topics": [{"name": name, "file": files[name], "row_count": counts[name]} for name in topics],
        "input_hashes": hashes,
        "missing_inputs": missing_inputs,
        "missing": {"counts": dict(sorted(missing_counts.items())), "items": missing},
    }
    atomic_write_text(output / "index.json", json.dumps(index, indent=2) + "\n")
    return index


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--no-verify-fixups", action="store_true",
                        help="build the static semantic graph without rebuilding OMF object fixups")
    parser.add_argument("--jobs", type=int, default=4, help="parallel pinned tool invocations when verifying fixups")
    parser.add_argument("--output", type=Path, default=OUT, help="export directory (must be below build/)")
    args = parser.parse_args()
    try:
        destination = args.output.resolve()
        if not destination.is_relative_to((ROOT / "build").resolve()):
            parser.error("--output must be below build/")
        program, _ = semantic.build(verify_fixups=not args.no_verify_fixups, jobs=args.jobs, file_objects=True)
        index = write_export(program, destination)
    except (OSError, ValueError, semantic.csrc.ParseError) as error:
        print(f"semantic export: {error}", file=sys.stderr)
        return 1
    print(f"Wrote {len(index['topics'])} topics for {index['semantic_graph']['function_count']} functions and "
          f"{index['semantic_graph']['global_count']} globals; {len(index['missing']['items'])} missing facts")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
