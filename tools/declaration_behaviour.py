"""Join the class-c assessments to direct users and check their DOS interpretations.

The unit of review is the physical declaration. Scope is deliberately wider:
keep *every* view of a symbol with any retained user (including the callee).
Lexical sites complement graph edges, e.g. LifeA escaping through &LifeA[0][0].
The graph also sees assembly, save records and calls without a literal C name.
"""
from collections import Counter, defaultdict
from functools import lru_cache
from hashlib import sha256
from pathlib import Path
import re

import csrc
import semantic

ROOT = Path(__file__).resolve().parents[1]
HERE = ROOT / "evidence/semantic/declarations"
TYPES = {"i8", "u8", "i16", "u16", "i32", "u32"}
EXCLUDED = {"replace_modern", "omit"}
SCALAR = r"[iu](?:8|16|32)"
SIGNATURE = re.compile(rf"(?:void|{SCALAR})\((?:{SCALAR}(?:,{SCALAR})*(?:,\.\.\.)?)?\)")
WINDOW_REVIEW = "evidence/canonical/native-window-boundary/review.md"


def source_sites(inventory, symbols):
    """Literal body uses by function, plus address constants in global initializers."""
    definitions = {(r["path"], r["line"]): r["name"] for r in inventory["declarations"]
                   if r["kind"] == "function" and r["role"] == "definition"}
    sites = defaultdict(lambda: defaultdict(list))
    for path, digest in inventory["files"].items():
        raw = (ROOT / path).read_bytes()
        if sha256(raw).hexdigest() != digest:
            raise ValueError(f"stale declaration source: {path}")
        if not path.endswith(".c"):
            continue
        line, depth, name = 1, 0, None
        for token in csrc.tokenize(raw.decode("latin1")):
            if not depth and (path, line) in definitions:
                name = definitions[path, line]
            if token.text == "{":
                depth += 1
            elif token.text == "}":
                depth -= 1
                if not depth:
                    name = None
            elif depth and token.kind == "id" and token.text in symbols:
                lines = sites[token.text][path, name or "@initializer"]
                if not lines or lines[-1] != line:
                    lines.append(line)
            line += token.text.count("\n")
    return sites


def scope(inventory, conflicts, functions, globals_):
    decl = {r["id"]: r for r in inventory["declarations"]}
    groups = {a["declaration"]: group for group in conflicts["conflicts"]
              for a in group["assessments"] if a["classification"] == "c"}
    if len(groups) != conflicts["counts"]["c"]:
        raise ValueError("inconsistent class-c declaration count")
    sites = source_sites(inventory, {group["symbol"] for group in groups.values()})
    by_id = {r["id"]: r for r in functions}
    by_name = {r["name"]: r for r in functions}
    data = {r["id"]: r for r in globals_}

    def linear(row):
        return 16 * row["address"]["segment"] + row["address"]["offset"]

    # A SaveRec can start in a different object, e.g. OptionStates also
    # transfers the music, effects and silly-sounds words.
    transfers = [(linear(obj) + s["offset"], s["bytes"], s["index"])
                 for obj in globals_ for s in obj["save_records"]]
    # C spellings of library publics (hmemcpy.asm exports _memcpy).
    runtime = {"_fmemcpy": "_memcpy", "read": "_read", "sprintf": "_sprintf"}
    result = {}
    for key, group in groups.items():
        name = group["symbol"]
        row = decl[key]
        if name != row["symbol"] or name != decl[group["reference"]]["symbol"]:
            raise ValueError(f"stale declaration binding: {key}")
        users = {by_name[n]["id"] for _, n in sites[name] if n != "@initializer"}
        if row["kind"] == "object":
            obj = data[name]
            edges = obj["readers"] + obj["writers"]
            saves = {s["index"] for s in obj["save_records"]}
            saves.update(i for start, size, i in transfers if start <= linear(obj) < start + size)
            if saves:
                users.update(by_name[n]["id"] for n in ("LoadGame", "SaveGame"))
        else:
            callee = by_name[runtime.get(name, name)]
            users.add(callee["id"])
            edges = callee["callers"]
        users.update(edge["function_id"] for edge in edges)
        if users and all(by_id[u]["disposition"] in EXCLUDED for u in users):
            continue
        citations = {n: lines for (path, n), lines in sites[name].items()
                     if path in row["translation_units"]}
        if row["kind"] == "object" and saves:
            citations["@save"] = sorted(saves)
        result[key] = (name, row["kind"], citations)
    return result


@lru_cache(maxsize=None)
def instruction_offsets(name):
    """Resolve segment offsets against instruction starts in the locked EXE."""
    import context
    try:
        fn = context.fnmod.get(name)
    except SystemExit as exc:
        raise ValueError(f"unknown DOS citation: {name}") from exc
    base, data = context.exemod.load().unit_bytes(fn["unit"])
    start = fn["seg"] * 16 + fn["off"] - base
    return {f"{i.address:04X}" for i in
            context.md.disasm(data[start:start + fn["size"]], fn["off"])}


def verify(records, expected):
    missing = expected.keys() - records.keys()
    extra = records.keys() - expected.keys()
    if missing or extra:
        raise ValueError(f"behaviour coverage: missing {sorted(missing)}, extra {sorted(extra)}")
    logical = {}
    for key, (name, kind, citations) in expected.items():
        r = records[key]
        if not citations or r.get("citations") != citations:
            raise ValueError(f"{key} {name}: stale or missing consumer citation")
        audit = WINDOW_REVIEW if name in {"win_Open", "win_Swap"} else None
        if r.get("audit") != audit:
            raise ValueError(f"{key} {name}: missing or unknown observer audit")
        for fn, offsets in r.get("dos", {}).items():
            if not offsets or not set(offsets) <= instruction_offsets(fn):
                raise ValueError(f"{key} {name}: invalid DOS citation in {fn}")
        verdict = r.get("verdict")
        required = {"behaviour": ("value_class", "conversion", "case"),
                    "no_behaviour": ("reason",), "unresolved": ("finding", "missing")}
        if verdict not in required or not all(isinstance(r.get(k), str) and r[k].strip()
                                             for k in ("logical_type", *required[verdict])):
            raise ValueError(f"{key} {name}: incomplete verdict")
        if kind == "object" and r["logical_type"] not in TYPES:
            raise ValueError(f"{key} {name}: invalid element type")
        if kind == "function" and not SIGNATURE.fullmatch(r["logical_type"]):
            raise ValueError(f"{key} {name}: invalid logical signature")
        if verdict == "behaviour" and not r.get("dos"):
            raise ValueError(f"{key} {name}: missing DOS citation")
        if logical.setdefault(name, r["logical_type"]) != r["logical_type"]:
            raise ValueError(f"{key} {name}: inconsistent logical type")
    return {name: logical[name] for name, kind, _ in expected.values() if kind == "object"}


def check(inventory, functions, globals_):
    conflicts = semantic.read_json(HERE / "conflicts.json")
    doc = semantic.read_json(HERE / "behaviour.json")
    digest = sha256((HERE / "inventory.json").read_bytes()).hexdigest()
    if conflicts["inventory_sha256"] != digest or doc["inventory_sha256"] != digest:
        raise ValueError("stale declaration inventory pin")
    if doc["audits"] != {WINDOW_REVIEW: sha256((ROOT / WINDOW_REVIEW).read_bytes()).hexdigest()}:
        raise ValueError("stale window observer audit")
    expected = scope(inventory, conflicts, functions, globals_)
    records = doc["records"]
    logical = verify(records, expected)
    counts = Counter(r["verdict"] for r in records.values())
    counts["skipped"] = conflicts["counts"]["c"] - len(expected)
    if dict(counts) != doc["counts"]:
        raise ValueError(f"stale declaration verdict summary: {dict(counts)}")
    return logical


def verify_hits(records, hits):
    """A shared case has to reach a cited instruction in each reviewed TU."""
    for key, record in records.items():
        if record["verdict"] != "behaviour":
            continue
        local = {(fn, ip) for fn, ips in record["dos"].items()
                 if fn in record["citations"] for ip in ips}
        if not local.intersection(hits[record["case"]]):
            raise ValueError(f"{key}: case did not execute a cited consumer instruction")


def verify_originals():
    from declaration_cases import CASES, exercise
    doc = semantic.read_json(HERE / "behaviour.json")
    referenced = {r["case"] for r in doc["records"].values() if "case" in r}
    if referenced != set(CASES):
        raise ValueError(f"unresolved or unused DOS cases: {referenced ^ set(CASES)}")
    verify_hits(doc["records"], {name: exercise(case) for name, case in CASES.items()})
    return len(CASES)


def main():
    import export
    import symbols
    # Use the same fresh graph and coverage checks as the export. No dependency
    # on the presence, contents or age of build/current/semantic/export.
    program, _ = semantic.build(verify_fixups=False)
    export.declaration_topics(program, semantic.read_json(HERE / "inventory.json"), symbols.load())
    count = verify_originals()
    doc = semantic.read_json(HERE / "behaviour.json")
    print("Declaration views:", doc["counts"], f"({count} DOS cases passed)")
    return 0
