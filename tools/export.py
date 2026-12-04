"""Build a generated semantic export for a separate SimAnt reimplementation.

    python tools/export.py [--no-verify-fixups]

The export is a projection of the current registries and a fresh tools.semantic
graph. Unknown fields stay explicit. Files are written only below build/.
"""
from __future__ import annotations

import argparse
from collections import Counter, defaultdict
import hashlib
import json
from pathlib import Path
import re
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "tools"))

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
    if path and isinstance(line, int):
        return {"status": "present", "path": path, "line": line}
    return {"status": "missing", "path": None, "line": None,
            "reason": "No canonical C declaration location is recorded."}


def function_signatures(program, inventory):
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
                                "source_line": declaration.get("source_line")},
                "other_declarations": [
                    {"path": row["path"], "line": row["line"], "source_line": row.get("source_line")}
                    for row in candidates if row is not declaration
                ],
            }
        elif len(signatures) > 1:
            result[fn["id"]] = {
                "status": "conflicting_declarations", "type": None,
                "candidates": [
                    {"type": row["type"], "path": row["path"], "line": row["line"],
                     "source_line": row.get("source_line")}
                    for row in chosen
                ],
            }
        else:
            result[fn["id"]] = {
                "status": "missing", "type": None,
                "reason": "No function declaration is present in the declaration census.",
            }
    return result


def reference(function_id, name, kind, evidence):
    return {"function_id": function_id, "name": name, "kind": kind, "evidence": evidence}


def function_topic(program, declarations, symbol_registry):
    rows = program["functions"]
    by_id = {row["id"]: row for row in rows}
    name_to_ids = defaultdict(list)
    for row in rows:
        name_to_ids[row["name"]].append(row["id"])

    def resolve(name):
        values = name_to_ids.get(name, [])
        return values[0] if len(values) == 1 else None

    signatures = function_signatures(program, declarations)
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
            item = {"global_id": target, "name": target, "kind": kind, "evidence": edge["evidence"]}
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
        result.append({
            "id": fn["id"],
            "name": fn["name"],
            "name_kind": name_kind,
            "name_kind_status": name_kind_status,
            "category": fn["category"],
            "category_status": fn["category_status"],
            "disposition": fn["disposition"],
            "signature": signatures[fn["id"]],
            "callers": sorted(callers[fn["id"]], key=lambda x: (x["function_id"], x["kind"])),
            "callees": sorted(callees[fn["id"]], key=lambda x: (x["function_id"], x["kind"])),
            "address_references": sorted(code_addresses[fn["id"]], key=lambda x: (x["function_id"], x["kind"])),
            "reads": sorted(reads[fn["id"]], key=lambda x: x["global_id"]),
            "writes": sorted(writes[fn["id"]], key=lambda x: x["global_id"]),
            "rng_use": rng_use,
            "source": source_anchor(fn.get("source"), fn.get("source_line")),
            "source_proof": fn["source_proof"],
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
        return 2 if "near" in qualifiers else 4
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


def global_topic(program, declarations, symbol_registry, storage):
    data_rows = program["data"]
    primary = {row["id"]: row for row in data_rows}
    data_decls = [row for row in declarations["declarations"] if row["kind"] == "object"]
    decls_by_name = unique_by(data_decls, lambda row: row["name"])
    meanings = model_meanings()
    ownership = model_ownership_evidence()
    owners = storage_owners(storage)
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
        candidates = [d for d in decls_by_name.get(name, []) if d.get("scope") == "file"]
        definitions = [d for d in candidates if d.get("role") == "definition"]
        definition = definitions[0] if len(definitions) == 1 else None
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
        if definition:
            type_info = {"status": "from_canonical_definition", "c_type": definition["type"],
                         "declaration": {"path": definition["path"], "line": definition["line"],
                                         "source_line": definition.get("source_line")},
                         "other_views": [view for view in type_views
                                         if view["path"] != definition["path"] or view["line"] != definition["line"]]}
            byte_count = scalar_size(definition["type"])
            size_info = ({"status": "derived_from_declaration_census", "bytes": byte_count,
                          "basis": "MSC /AL scalar widths in the census; array dimensions from the canonical definition."}
                         if byte_count is not None else
                         {"status": "missing", "bytes": None,
                          "reason": "The declared type requires record layout or a nonliteral extent not computed by this export."})
        elif candidates:
            type_info = {"status": "declaration_only", "c_type": None,
                         "declaration": None, "other_views": type_views,
                         "reason": "No unique file-scope definition was found in the census."}
            size_info = {"status": "missing", "bytes": None,
                         "reason": "No unique canonical definition gives an authoritative declared extent."}
        else:
            type_info = {"status": "missing", "c_type": None,
                         "declaration": None, "other_views": [],
                         "reason": "No file-scope object declaration is present in the census."}
            size_info = {"status": "missing", "bytes": None,
                         "reason": "No file-scope object declaration is present in the census."}

        owner_evidence = owners.get(name, [])
        extents = [item["DOS_extent_bytes"] for item in owner_evidence
                   if isinstance(item.get("DOS_extent_bytes"), int)]
        if size_info["bytes"] is None and extents and len(set(extents)) == 1:
            size_info = {"status": "canonical_storage_contract_extent", "bytes": extents[0],
                         "basis": "Current canonical source storage view; historical allocation extent is not implied."}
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
        elif owner_evidence:
            owner_info = {"status": "storage_contract", "canonical_source": owner_evidence[0]["canonical_source"],
                          "line": None, "historical_owner": ownership.get(name, []),
                          "storage_contracts": owner_evidence}
        else:
            owner_info = {"status": "missing", "canonical_source": None, "line": None,
                          "historical_owner": ownership.get(name, []), "storage_contracts": [],
                          "reason": "No canonical file-scope definition or storage-owner contract is recorded."}

        model = meanings.get(name, [])
        meaning_info = ({"status": "recorded", "evidence": model} if model else
                        {"status": "missing", "evidence": [],
                         "reason": "No ant/world/yard/game field registry assigns a meaning to this symbol."})
        save_records = row.get("save_records", [])
        result.append({
            "id": name,
            "name": name,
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


def preceding_comment(lines, index):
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
            return "\n".join(lines[i:end + 1]).strip()
    if lines[i].lstrip().startswith("//"):
        end = i
        while i >= 0 and lines[i].lstrip().startswith("//"):
            i -= 1
        return "\n".join(lines[i + 1:end + 1]).strip()
    return None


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
                result.append({"name": match[1], "parameters": match[2],
                               "value_expression": match[3].strip() or None,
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
            "execution_schedule": {"registry": schedule_path,
                                  "startup": schedule.get("startup", []),
                                  "new_game": schedule.get("new_game", []),
                                  "outer_loop": schedule.get("outer_loop", []),
                                  "simulation_step": schedule.get("simulation_step", []),
                                  "transitions": schedule.get("transitions", []),
                                  "timers": schedule.get("timers", []),
                                  "uncertainties": schedule.get("uncertainties", [])}}


def rng_topic(rng, program):
    name_to_ids = defaultdict(list)
    for row in program["functions"]:
        name_to_ids[row["name"]].append(row["id"])

    def resolve(name):
        values = name_to_ids.get(name, [])
        return values[0] if len(values) == 1 else None

    consumers = []
    for row in rng.get("consumers", []):
        caller_id, callee_id = resolve(row.get("caller")), resolve(row.get("callee"))
        consumers.append({
            "caller_id": caller_id, "caller_name": row.get("caller"),
            "callee_id": callee_id, "callee_name": row.get("callee"),
            "subsystem": row.get("subsystem"), "condition": row.get("condition"),
            "citation": row.get("citation"),
            "reference_status": "resolved" if caller_id and callee_id else "missing_symbol_reference",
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
                                       "effects": cross_version.get("effects", [])}}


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


def contracts_topic():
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
    add("adjacency_classification", "evidence/semantic/adjacency/classification.json")
    return {"schema": "simant-semantic-export-contracts-v1", "artifacts": artifacts}


def input_paths():
    paths = {
        "src/program.json", "layout/manifest.json", "layout/symbols.json", "layout/oracle.lock.json",
        "evidence/semantic/classification-overrides.json",
        "evidence/semantic/declarations/inventory.json",
        "evidence/semantic/declarations/abi-probe.json",
        "evidence/canonical/storage.json",
        "evidence/semantic/ant-model/fields.json",
        "evidence/semantic/ant-model/state-machines.json",
        "evidence/semantic/world-model/fields.json",
        "evidence/semantic/world-model/state-machines.json",
        "evidence/semantic/yard-model/fields.json",
        "evidence/semantic/yard-model/state-machines.json",
        "evidence/semantic/game-model/fields.json",
        "evidence/semantic/game-model/state-machines.json",
        "evidence/semantic/execution-model/schedule.json",
        "evidence/semantic/execution-model/rng.json",
        "evidence/semantic/execution-model/presentation-effects.json",
        "evidence/semantic/presentation/effects.json",
        "evidence/semantic/windows/differences.json",
        "evidence/semantic/adjacency/classification.json",
        "evidence/semantic/verification/conditional-v1.json",
        "evidence/semantic/verification/results-v1.json",
        "docs/formats.md", "tools/semantic.py", "tools/declarations.py", "tools/formats.py",
        "tools/export.py", "dos/acceptance.py", "oracle/invariants.py",
        "tests/test_semantic_verification.py", "evidence/semantic/export-schema.json",
    }
    paths.update(p.relative_to(ROOT).as_posix() for p in (ROOT / "src").rglob("*")
                 if p.is_file() and p.suffix.lower() in {".c", ".h", ".asm"})
    paths.update(p.relative_to(ROOT).as_posix() for p in (ROOT / "include").rglob("*_ids.h") if p.is_file())
    paths.update(p.relative_to(ROOT).as_posix() for p in (ROOT / "oracle/schema").glob("*.json") if p.is_file())
    paths.update(p.relative_to(ROOT).as_posix() for p in (ROOT / "evidence/semantic/verification").glob("statistics*.json") if p.is_file())
    if (ROOT / "assets/SIMANT.EXE").exists():
        paths.add("assets/SIMANT.EXE")
    return sorted(paths)


def source_revision():
    try:
        run = subprocess.run(["git", "rev-parse", "HEAD"], cwd=ROOT, text=True,
                             capture_output=True, check=True)
        return run.stdout.strip()
    except (OSError, subprocess.CalledProcessError):
        return None


def write_export(program, output=OUT):
    output.mkdir(parents=True, exist_ok=True)
    declarations = read_json(ROOT / "evidence/semantic/declarations/inventory.json")
    storage = read_json(ROOT / "evidence/canonical/storage.json")
    execution_effects = read_json(ROOT / "evidence/semantic/execution-model/presentation-effects.json")
    rng = read_json(ROOT / "evidence/semantic/execution-model/rng.json")
    symbol_registry = symbols.load()
    topics = {
        "functions": function_topic(program, declarations, symbol_registry),
        "globals": global_topic(program, declarations, symbol_registry, storage),
        "types": None,
        "constants": constant_topic(),
        "state-machines": state_machines_topic(),
        "rng-consumers": rng_topic(rng, program),
        "presentation-effects": presentation_topic(execution_effects),
        "save-records": save_records_topic(program),
        "resources": resources_topic(),
        "contracts": contracts_topic(),
    }
    topics["types"] = types_topic(declarations, topics["functions"], topics["globals"])
    files = {name: f"{name}.json" for name in topics}
    missing = []

    def note(topic, ident, field, reason):
        missing.append({"topic": topic, "id": ident, "field": field, "reason": reason})

    for row in topics["functions"]["functions"]:
        if row["name_kind"] == "unrecorded":
            note("functions", row["id"], "name_kind", "No symbol name-kind annotation is present.")
        if row["signature"]["status"] != "from_declaration_census":
            note("functions", row["id"], "signature", row["signature"].get("reason", row["signature"]["status"]))
        if row["source"]["status"] == "missing":
            note("functions", row["id"], "source", row["source"]["reason"])
    for row in topics["globals"]["globals"]:
        for field in ("type", "size_bytes", "owner", "meaning"):
            value = row[field]
            if value["status"] in {"missing", "declaration_only"}:
                note("globals", row["id"], field, value.get("reason", value["status"]))
    for row in topics["rng-consumers"]["consumers"]:
        if row["reference_status"] != "resolved":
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
        "contracts": len(topics["contracts"]["artifacts"]),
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
        program, _ = semantic.build(verify_fixups=not args.no_verify_fixups, jobs=args.jobs)
        index = write_export(program, destination)
    except (OSError, ValueError, semantic.csrc.ParseError) as error:
        print(f"semantic export: {error}", file=sys.stderr)
        return 1
    print(f"Wrote {len(index['topics'])} topics for {index['semantic_graph']['function_count']} functions and "
          f"{index['semantic_graph']['global_count']} globals; {len(index['missing']['items'])} missing facts")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
