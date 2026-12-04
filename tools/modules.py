"""Module (translation-unit) sources and their strict verification.

Canonical game source is one C file per original code segment:
``src/<unit>/m<SEG>.c``.  A module file holds recovered functions in original
order; recovered functions are *claimed* in layout/manifest.json.

An explicitly delimited scaffold block may follow the recovered code:

    /* SCAFFOLD BEGIN: context only, not reconstruction */
    void far f_00DF_00E8(int a, int b, int c) { }
    /* SCAFFOLD END */

Scaffold functions exist only so MSC sees same-module callees as defined in the
TU (``push cs; call near``); they are never claimed and are reported as debt.
Claims inside the scaffold block are refused.

Module keys: ``UNIT:SEG`` is the (first) object of code frame SEG.  When LINK
combined several objects into one frame, every later object is its own module
``UNIT:SEG@OFF`` (OFF = the object's first byte as an offset in the frame, hex),
with source ``src/<unit>/m<SEG>_<OFF>.<ext>`` and ``"origin": OFF`` in the
manifest.  Its code must be linked at exactly that offset.

Code-segment data: a claim of kind ``DATA_IN_CODE`` covers bytes of the module's
code segment that are not a procedure (a buffer or table assembled into the code
segment).  Its bytes come from the candidate object at the module's placement
delta, its fixups are bound like code, and it is compared with the oracle; it
never lies inside a public's range and lets a complete TU tile such segments.

Data-only translation units: a file that defines far data and no code (e.g. the far
tables of frame 3D57) is the module ``data:FRAME`` (FRAME = its first far frame; a file
that MSC split at 64K into two segments stays one module), source ``src/data/dFRAME.c``.
It has placements and zero claims: every segment with bytes must be placed, it may not
contain code, every public must lie at its registered address, and ``link_after`` names
the module whose far data precedes it in the link ("" = the first far data of the
program).  A module with zero claims is reported as data only, never as recovered code.
A data-only file with DGROUP data only (no far segment) has no far frame: it is keyed
``data:55B3@OFF`` (OFF = DGROUP offset of its first contribution, source
``src/data/d55B3_OFF.c``), and its ``link_after`` names the module whose contribution of the
same DGROUP segment (``_DATA``) precedes it (DGROUP link order: "" = the first ``_DATA``
after the DOSSEG ``BEGDATA`` class); the gap may only be alignment fill of its segment.

Code addresses in data (rule DATAPTR-1, docs/exe-format.md): a far pointer or a near
offset (offset16) into the module's own code segment binds to the module frame at the
object's located origin (dispatch tables of S01-S03, near-proc tables of 16B5, 28BC,
S21); a far pointer to
a procedure of the same overlay section (or of the root) binds to its address, like a
same-section far call; into another overlay section it follows RTLink's vector when one
exists (the code binder's rule).  Several far segments of one module (FAR_DATA class) are
laid out in SEGDEF order and are contiguous up to paragraph link fill.
"""
from __future__ import annotations

import hashlib
import json
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import compiler  # noqa: E402
import exe as exemod  # noqa: E402
import match  # noqa: E402
from omf import OmfReader  # noqa: E402

ROOT = exemod.ROOT
MANIFEST = ROOT / "layout" / "manifest.json"
SCAFFOLD_RE = re.compile(r"/\*\s*SCAFFOLD BEGIN.*?\*/(.*?)/\*\s*SCAFFOLD END\s*\*/", re.S)
FUNC_DEF_RE = re.compile(r"(?<![\w.])(?!(?:if|while|for|switch|return|sizeof)\b)([A-Za-z_]\w*)\s*\([^;{}()]*(?:\([^;{}()]*\)[^;{}()]*)*\)\s*\{", re.S)


KEY_RE = re.compile(r"^(\w+)[:;]([0-9A-Fa-f]{1,4})(?:@([0-9A-Fa-f]{1,4}))?$")
DATA_KIND = "DATA_IN_CODE"
DATA_UNIT = "data"          # data-only translation units: key data:FRAME
DEBUG_CLASSES = {"DEBSYM", "DEBTYP"}


def parse_key(s: str) -> tuple[str, int, int | None]:
    """``UNIT:SEG`` or ``UNIT:SEG@OFF`` -> (unit, seg, origin or None).  Git Bash may turn the
    colon into ';' (path-list conversion); that is undone here."""
    m = KEY_RE.match(s.strip())
    if not m:
        raise SystemExit(f"bad module key {s!r} (expected UNIT:SEG or UNIT:SEG@OFF)")
    origin = int(m.group(3), 16) if m.group(3) else None
    if m.group(1) == DATA_UNIT and (int(m.group(2), 16) == match.DGROUP_SEG) != bool(m.group(3)):
        raise SystemExit(f"module key {s!r}: a data-only module is keyed data:FRAME (its first far frame), "
                         f"or data:{match.DGROUP_SEG:04X}@OFF when it has DGROUP data only")
    if origin == 0:
        raise SystemExit(f"module key {s!r}: the first object of a frame is keyed UNIT:SEG")
    return m.group(1), int(m.group(2), 16), origin


def module_key(unit: str, seg: int, origin: int | None = None) -> str:
    return f"{unit}:{seg:04X}" + (f"@{origin:04X}" if origin else "")


def module_source(unit: str, seg: int, origin: int | None, lang: str, *, man: dict | None = None) -> str:
    """Recorded source is authoritative; address paths are defaults for new units.

    This names a host source file, never the compiler's DOS-visible basename.
    Historical verification continues to compile UNIT.C / UNIT.ASM.
    """
    recorded = (load_manifest() if man is None else man).get('modules', {}).get(module_key(unit, seg, origin), {}).get('source')
    if recorded:
        path = Path(recorded)
        if (path.is_absolute() or '..' in path.parts or not path.parts or path.parts[0] != 'src'
                or path.suffix != ('.asm' if lang == 'asm' else '.c')):
            raise ValueError('invalid recorded canonical source: ' + recorded)
        return path.as_posix()
    if unit == DATA_UNIT:
        return f"src/data/d{seg:04X}" + (f"_{origin:04X}" if origin else "") + (".asm" if lang == "asm" else ".c")
    return f"src/{unit}/m{seg:04X}" + (f"_{origin:04X}" if origin else "") + (".asm" if lang == "asm" else ".c")


def object_range(man: dict, unit: str, seg: int, origin: int | None) -> tuple[int, int]:
    """[lo, hi) frame offsets owned by the object ``unit:seg[@origin]``: from its origin to the
    origin of the next object of the same frame in the manifest."""
    lo = origin or 0
    later = [m.get("origin") or 0 for m in man["modules"].values()
             if m["unit"] == unit and m["seg"] == seg and (m.get("origin") or 0) > lo]
    return lo, min(later, default=0x10000)


def is_data_claim(c: dict) -> bool:
    return c.get("kind") == DATA_KIND


def is_data_module(m: dict) -> bool:
    """A data-only translation unit (key ``data:FRAME``)."""
    return m.get("unit") == DATA_UNIT


def segdef_length(sdef: dict) -> int:
    """SEGDEF length; a segment of exactly 64K has the B (big) bit and length field 0."""
    n = sdef.get("length") or 0
    return 0x10000 if sdef.get("big") and n == 0 else n


def segment_def(obj, segname: str) -> dict | None:
    return next((s for s in reversed(obj.segment_defs) if s["name"] == segname), None)


def segment_length(obj, segname: str) -> int:
    """True length of an object segment: its SEGDEF length (64K for big), at least its data."""
    sdef = segment_def(obj, segname)
    return max(len(obj.segments.get(segname, b"")), segdef_length(sdef) if sdef else 0)


def load_manifest() -> dict:
    if not MANIFEST.exists():
        return {"schema": "simant-manifest-v1", "oracle_sha256": exemod.EXPECTED_SHA256, "modules": {}}
    return json.loads(MANIFEST.read_text())


def scaffold_names(text: str) -> set[str]:
    names = set()
    for block in SCAFFOLD_RE.findall(text):
        names.update(FUNC_DEF_RE.findall(block))
    return names


def sha(b: bytes) -> str:
    return hashlib.sha256(b).hexdigest()


def contribution_sha256(obj) -> str:
    """Pin every live object contribution while excluding CodeView metadata.

    Full segment bytes/extents, publics, imports, groups, COMDEFs and linker
    fixups remain part of the identity. Debug record paths/timestamps are not
    runtime contributions. No code, initialized data or fixup is masked.
    """
    segments = [s for s in obj.segment_defs if s.get('class') not in DEBUG_CLASSES]
    names = {s['name'] for s in segments}
    record = {
        'segments': segments,
        'bytes': {n: bytes(obj.segments[n]).hex() for n in sorted(names) if n in obj.segments},
        'publics': [p for p in obj.publics if p['segment'] in names],
        'local_publics': [p for p in getattr(obj, 'local_publics', []) if p['segment'] in names],
        'fixups': [f for f in obj.linker_fixups if f['segment'] in names],
        'communals': getattr(obj, 'communals', []),
        'imports': obj.externals,
        'groups': obj.groups,
    }
    return sha(json.dumps(record, sort_keys=True).encode('utf8'))


# ---- source-content lint (rule SRC-1; audit F-3) ------------------------------------------
# Refused: opcode bytes instead of instructions (C `_emit`, asm db/dw/dd inside a proc), asm
# `org` and `include`, numeric (non-symbolic) call/jump targets, `#include` names that leave the
# include directories.  Flagged, not refused: data initialisers of >= OPAQUE_MIN bytes of numeric
# literals without an ``OPAQUE-DATA:`` comment (tables transcribed as bytes instead of recovered
# as structured data); validate.py counts their bytes as data_bytes_opaque_unmarked.
OPAQUE_MIN = 64
OPAQUE_MARK = "OPAQUE-DATA:"
_C_NUM_RE = re.compile(r"(?<![\w.])(?:0[xX][0-9A-Fa-f]+|\d+)[uUlL]*(?![\w.])")
_C_ESC_RE = re.compile(r"\\(?:x[0-9A-Fa-f]+|[0-7]{1,3})")
_ASM_NUM_RE = re.compile(r"^[-+]?(?:[0-9][0-9A-Fa-f]*[hH]|\d+[dD]?|[01]+[bB]|[0-7]+[oOqQ])$")
_ASM_DATA = {"db": 1, "dw": 2, "dd": 4, "df": 6, "dq": 8, "dt": 10}
_ASM_NONCODE = {"assume", "public", "extrn", "label", "even", "align", "comment", "title", "subttl", "page"}
_ASM_BRANCH_RE = re.compile(r"^(?:call|jmp|j[a-z]{1,4}|loop[a-z]*)$", re.I)


def _strip_c(text: str) -> tuple[str, list[tuple[int, int]]]:
    """(text with comments blanked and string/char literal contents replaced by 'x', comment
    spans).  Newlines and offsets are preserved."""
    out, comments, i, n = list(text), [], 0, len(text)
    while i < n:
        ch = text[i]
        if text.startswith("/*", i):
            j = text.find("*/", i + 2)
            j = n if j < 0 else j + 2
            comments.append((i, j))
            for k in range(i, j):
                if out[k] != "\n":
                    out[k] = " "
            i = j
        elif text.startswith("//", i):
            j = text.find("\n", i)
            j = n if j < 0 else j
            comments.append((i, j))
            for k in range(i, j):
                out[k] = " "
            i = j
        elif ch in "\"'":
            j = i + 1
            while j < n and text[j] != ch and text[j] != "\n":
                j += 2 if text[j] == "\\" else 1
            for k in range(i + 1, min(j, n)):
                out[k] = "x"
            i = j + 1
        else:
            i += 1
    return "".join(out), comments


def _string_spans(text: str, stripped: str, a: int, b: int):
    """(start, end) of the string literals that begin in [a, b) (found in the stripped text,
    whose literal delimiters are kept)."""
    i = a
    while i < b:
        if stripped[i] == '"':
            j = stripped.find('"', i + 1)
            j = b if j < 0 else j
            yield i, j
            i = j + 1
        else:
            i += 1


def _c_opaque(text: str, stripped: str, comments) -> list[dict]:
    """Brace initialisers (and escaped string initialisers) with >= OPAQUE_MIN bytes of
    numeric literals; ``marked`` when a comment between the previous declaration and the
    initialiser end carries OPAQUE-DATA:."""
    found = []

    def marked(k: int, j: int) -> bool:
        return any(OPAQUE_MARK in text[a:b] for a, b in comments if k < a < j)

    def escapes(a: int, b: int) -> int:
        return sum(len(_C_ESC_RE.findall(text[s:e])) for s, e in _string_spans(text, stripped, a, b))

    for m in re.finditer(r"=\s*\{", stripped):
        depth, j = 0, m.end() - 1
        while j < len(stripped):
            if stripped[j] == "{":
                depth += 1
            elif stripped[j] == "}":
                depth -= 1
                if depth == 0:
                    break
            j += 1
        k = max(stripped.rfind(";", 0, m.start()), stripped.rfind("}", 0, m.start()),
                stripped.rfind("{", 0, m.start()))
        decl = stripped[k + 1:m.start()]
        width = 4 if re.search(r"\blong\b", decl) else 1 if re.search(r"\bchar\b", decl) and "*" not in decl else 2
        nbytes = len(_C_NUM_RE.findall(stripped[m.end():j])) * width + escapes(m.end(), j)
        if nbytes >= OPAQUE_MIN:
            found.append({"line": text.count("\n", 0, m.start()) + 1, "bytes": nbytes, "marked": marked(k, j),
                          "what": " ".join(decl.split())[-60:]})
    for m in re.finditer(r"=\s*\"", stripped):          # char s[] = "\x12\x34..." byte dumps
        end = stripped.find(";", m.end())
        end = len(stripped) if end < 0 else end
        nbytes = escapes(m.end() - 1, end)
        if nbytes >= OPAQUE_MIN:
            k = max(stripped.rfind(";", 0, m.start()), stripped.rfind("}", 0, m.start()))
            found.append({"line": text.count("\n", 0, m.start()) + 1, "bytes": nbytes, "marked": marked(k, end),
                          "what": " ".join(stripped[k + 1:m.start()].split())[-60:]})
    return found


def _asm_code(line: str) -> tuple[str, str]:
    """(code, comment) of one MASM line (';' outside quotes starts the comment)."""
    q = None
    for i, ch in enumerate(line):
        if q:
            if ch == q:
                q = None
        elif ch in "'\"":
            q = ch
        elif ch == ";":
            return line[:i], line[i:]
    return line, ""


def _split_operands(s: str) -> list[str]:
    out, cur, q = [], "", None
    for ch in s:
        if q:
            cur += ch
            if ch == q:
                q = None
        elif ch in "'\"":
            q = ch
            cur += ch
        elif ch == ",":
            out.append(cur.strip())
            cur = ""
        else:
            cur += ch
    if cur.strip():
        out.append(cur.strip())
    return out


def _lint_asm(text: str) -> tuple[list[str], list[dict]]:
    refused, opaque = [], []
    in_proc, comment_delim, body = None, None, 0
    run = None                      # current data run outside procs: {line, bytes, marked, what}
    pending_mark = False            # OPAQUE-DATA: in the comment block right above

    def close():
        nonlocal run
        if run and run["bytes"] >= OPAQUE_MIN:
            opaque.append(run)
        run = None

    for no, raw in enumerate(text.split("\n"), 1):
        if comment_delim:
            if comment_delim in raw:
                comment_delim = None
            continue
        code, com = _asm_code(raw)
        toks = code.split()
        if toks and toks[0].lower() == "comment" and len(toks) > 1:
            comment_delim = toks[1][0]
            if code.count(comment_delim) >= 2:
                comment_delim = None
            continue
        if not toks:                # comment-only or blank line
            if OPAQUE_MARK in com:
                pending_mark = True
                if run:
                    run["marked"] = True
            continue
        low = [t.lower() for t in toks]
        if len(low) > 1 and low[1] == "proc":
            in_proc, body = toks[0], 0
        elif len(low) > 1 and low[1] == "endp":
            if in_proc and not body:
                # an empty proc followed by data would give its public the data bytes (a capsule)
                refused.append(f"line {no}: proc {in_proc} has no instructions")
            in_proc = None
        elif in_proc and not (len(toks) == 1 and toks[0].endswith(":")) and low[0] not in _ASM_NONCODE:
            body += 1
        if low[0] == "org" or (len(low) > 1 and low[1] == "org"):
            refused.append(f"line {no}: 'org' is not admitted in module sources")
        if low[0] in ("include", "includelib"):
            refused.append(f"line {no}: asm '{low[0]}' is not admitted (sources are self-contained)")
        di = 0 if low[0] in _ASM_DATA else 1 if len(low) > 1 and low[1] in _ASM_DATA else None
        if di is not None:
            if in_proc:
                refused.append(f"line {no}: '{low[di]}' inside proc {in_proc} (opcode bytes instead of instructions)")
            rest = code.split(None, di + 1)
            items = _split_operands(rest[di + 1]) if len(rest) > di + 1 else []
            nbytes = sum(_ASM_DATA[low[di]] for it in items if _ASM_NUM_RE.match(it))
            if run is None or di == 1:
                close()
                run = {"line": no, "bytes": 0, "marked": pending_mark, "what": toks[0] if di == 1 else "(data)"}
            run["bytes"] += nbytes
            run["marked"] |= OPAQUE_MARK in com
            pending_mark = False
            continue
        close()
        pending_mark = OPAQUE_MARK in com
        mi = 1 if toks[0].endswith(":") and len(toks) > 1 else 0
        if _ASM_BRANCH_RE.match(toks[mi]) and len(toks) > mi + 1:
            tgt = " ".join(toks[mi + 1:])
            tgt = re.sub(r"(?i)^(?:short|near\s+ptr|far\s+ptr|near|far)\s+", "", tgt).strip()
            if all(_ASM_NUM_RE.match(p.strip()) for p in tgt.split(":")):
                refused.append(f"line {no}: numeric branch target '{tgt}' (targets must be symbolic)")
    close()
    return refused, opaque


def source_lint(text: str, lang: str) -> dict:
    """Source-content rules for every module file (promote.py and validate.py): see above.
    ``$``-relative branch targets (``jmp short $+2`` I/O delays) are symbolic and admitted."""
    text = text.replace("\r\n", "\n")
    if lang == "asm":
        refused, opaque = _lint_asm(text)
    else:
        refused = []
        stripped, comments = _strip_c(text)
        for m in re.finditer(r"(?<![\w$])_?_emit\b", stripped):
            refused.append(f"line {text.count(chr(10), 0, m.start()) + 1}: '_emit' (opcode bytes instead of instructions)")
        for m in re.finditer(r'(?m)^[ \t]*#[ \t]*include[ \t]*([<"])([^>"\n]*)', stripped):
            name = text[m.start(2):m.end(2)].strip()
            if not compiler._include_name_ok(name):
                refused.append(f"#include {m.group(1)}{name}: path traversal or absolute include")
        for m in re.finditer(r'_?_segname\s*\(\s*"', stripped):
            seg = text[m.end():text.find('"', m.end())]
            if seg.upper() == "_CODE" or seg.upper().endswith("_TEXT"):
                refused.append(f"line {text.count(chr(10), 0, m.start()) + 1}: data based in the code segment "
                               f"(_segname(\"{seg}\")) could stand in for a function's bytes")
        opaque = _c_opaque(text, stripped, comments)
    return {"refused": refused, "opaque": opaque,
            "opaque_unmarked_bytes": sum(o["bytes"] for o in opaque if not o["marked"])}


# ---- provenance of module sources (audit F-4) ----------------------------------------------
SOURCE_ORIGIN_RE = re.compile(r"^(?:hand-written (?:C|asm)(?:: .+)?|asm-transcribed: manual - .+|asm-transcribed: (\S+)@([0-9a-f]{64})(?: .+)?"
                              r"|generated: (\S+)@([0-9a-f]{64})(?: .+)?)$")
EVIDENCE_PATH_RE = re.compile(r"(?<![\w/.-])((?:build|evidence|docs|src|tools|tests|layout)/[\w./-]*[\w])")


def source_origin_reasons(origin: str | None, lang: str) -> list[str]:
    """``source_origin`` of a module: "hand-written C", "hand-written asm", or
    "asm-transcribed: <generator path>@<sha256>" / "generated: <path>@<sha256>" for sources
    produced by a tool from the original (e.g. a disassembly-to-MASM transcriber)."""
    if origin is None:
        return ["an .asm module records its source_origin (hand-written asm, or "
                "asm-transcribed: <generator path>@<sha256>)"] if lang == "asm" else []
    if not SOURCE_ORIGIN_RE.match(origin):
        return [f"source_origin {origin!r} is not 'hand-written C|asm' or 'asm-transcribed: PATH@SHA256'"]
    return []


def evidence_paths(text: str | None) -> list[str]:
    """Repository paths (build/, evidence/, docs/ ...) named in a free-text evidence note."""
    return sorted(set(EVIDENCE_PATH_RE.findall(text or "")))


def evidence_path_reasons(text: str | None) -> list[str]:
    """Every repository path named in asm_evidence must exist (the probe or draft it cites)."""
    return [f"asm_evidence names {p}, which does not exist" for p in evidence_paths(text)
            if not (ROOT / p).exists()]


def verify_module(text: str, module: dict, claims: list[dict], collect: dict | None = None,
                  man: dict | None = None, code_references: dict | None = None,
                  data_frame_references: dict | None = None) -> dict:
    """Compile ``text`` under the module profile and verify every claim strictly.

    ``collect`` (compiler diagnostics): when a dict is given, the bound bytes and
    relocation sites of every claim and data placement, the unbound code segment of a complete TU
    and the object bytes are recorded in it.  It never changes a verdict.  ``man`` is the
    manifest the module belongs to (other objects of its frame; default: layout/manifest.json)."""
    prof = module["profile"]
    flags = module["flags"]
    lint = source_lint(text, module.get("lang", "c"))
    try:
        if module.get("lang") == "asm":
            r = compiler.assemble(text, prof, flags)
        else:
            r = compiler.compile_c(text, prof, flags)
    except compiler.CompileError as e:          # include policy, non-ASCII source, flags
        r = compiler.Result(False, None, f"CompileError: {e}", compiler.WORK, [])
    out = {"compile_ok": r.ok, "log": r.log[-600:] if not r.ok else "", "claims": {}, "exact": False,
           "opaque_data": lint["opaque"], "opaque_unmarked_bytes": lint["opaque_unmarked_bytes"]}
    if lint["refused"]:
        out["module_reasons"] = list(lint["refused"])
    if not r.ok:
        return out
    obj = OmfReader(communals=True).read(r.obj)
    out["object_sha256"] = sha(r.obj)
    out['contribution_sha256'] = contribution_sha256(obj)
    if collect is not None:
        collect["object"] = r.obj
    scaff = scaffold_names(text)
    placements = {k: {"seg": v["seg"], "off": v["off"]} for k, v in module.get("placements", {}).items()}
    all_ok = True
    x = exemod.load()
    site_key, site_index = {}, {}
    if is_data_module(module) and claims:
        # a data-only translation unit owns placements, never code or claims
        for c in claims:
            out["claims"][c["name"]] = {"exact": False, "reasons": ["a data-only module has no claims"]}
        all_ok = False
        claims = []
    # where the object lies in its frame: frame offset - object offset of each code claim
    located = {}
    for c in claims:
        if not is_data_claim(c) and c["name"] not in scaff:
            pub, prec = match.public_in(obj, c["name"])
            if prec is not None:
                located[c["name"]] = (pub, prec["segment"], c["off"] - prec["offset"])
    deltas = {(s, d) for _, s, d in located.values()}
    data_claims = [c for c in claims if is_data_claim(c)]
    stops, data_spans = {}, {}
    if data_claims:
        # code-segment data is located through the module placement: the origin of a later
        # object of a frame, otherwise the single (segment, delta) shared by the code claims
        segs_d = {s for s, _ in deltas}
        dset = {d for _, d in deltas} | ({module["origin"]} if module.get("origin") else set())
        if len(segs_d) != 1 or len(dset) != 1:
            for c in data_claims:
                out["claims"][c["name"]] = {"exact": False, "reasons": [
                    f"code-segment data needs one code segment and placement delta, have {sorted(deltas)}"]}
            all_ok = False
            data_claims = []
        else:
            dseg, delta = segs_d.pop(), dset.pop()
            for c in data_claims:
                data_spans[c["name"]] = (c["off"] - delta, c["off"] - delta + c["size"])
                stops.setdefault(dseg, []).append(c["off"] - delta)
    for c in claims:
        name = c["name"]
        if is_data_claim(c):
            continue
        if name in scaff:
            out["claims"][name] = {"exact": False, "reasons": ["claimed function is inside SCAFFOLD block"]}
            all_ok = False
            continue
        pub, prec = match.public_in(obj, name)
        seg = prec["segment"] if prec else None
        if seg is None:
            out["claims"][name] = {"exact": False, "reasons": [f"no public {pub}"]}
            all_ok = False
            continue
        if module.get("origin") is not None and located[name][2] != module["origin"]:
            out["claims"][name] = {"exact": False, "reasons": [
                f"object linked at frame offset {located[name][2]:04X}, module origin is {module['origin']:04X}"]}
            all_ok = False
            continue
        t = match.Target(c["unit"], c["seg"], c["off"], c["size"])
        res = match.Binder(t, obj, seg, pub, placements, stops=stops.get(seg)).bind()
        site_key.update(res.reloc_key)
        site_index.update(res.reloc_index)
        orig = x.read(c["unit"], t.linear, t.size)
        if (not res.exact and not module.get("extent") and res.reasons
                and all(r.startswith("relocation order inside a target group") for r in res.reasons)):
            # Partial module: record boundaries (hence within-group order) depend on the size of
            # earlier, not yet exact code.  Accept as a lower proof level; a complete-TU claim
            # (--extent) requires the exact within-group order.
            res.exact = True
            res.reloc_order = "WITHIN_GROUP_PENDING"
            res.reasons = []
        ok = res.exact and sha(orig) == c["target_sha256"]
        out["claims"][name] = {"exact": ok, "reasons": res.reasons, "fixups": len(res.fixups),
                               "relocations": len(res.relocs_expected), "reloc_order": res.reloc_order}
        if collect is not None:
            collect.setdefault("code", []).append(_collected(c, t, res, ok))
        all_ok &= ok
    for c in data_claims:
        # code-segment data (buffers, tables): the object's own bytes at the module placement,
        # fixups bound like code, compared with the oracle; never inside a public's range
        dseg = next(iter(stops))
        s0, s1 = data_spans[c["name"]]
        reasons = []
        data_publics = module.get('code_data_publics', {})
        inside = [p["name"] for p in obj.publics + getattr(obj, "local_publics", [])
                  if p["segment"] == dseg and s0 <= p["offset"] < s1
                  and data_publics.get(match.c_name(p['name'])) != p['offset'] + delta]
        for pname, poff in data_publics.items():
            if not c['off'] <= poff < c['off'] + c['size']:
                continue
            anchor = match.obj_name_lookup('_' + pname)
            public = next((p for p in obj.publics if match.c_name(p['name']) == pname), None)
            if (not anchor or anchor.get('kind') != 'data' or anchor.get('seg') != module['seg']
                    or anchor.get('off') != poff or public is None
                    or public['segment'] != dseg or public['offset'] + delta != poff):
                reasons.append('code-data public lacks its reviewed symbolic anchor: ' + pname)
        if inside:
            reasons.append(f"code-segment data covers publics {inside[:4]}")
        if s0 < 0 or s1 > len(obj.segments.get(dseg, b"")):
            reasons.append(f"code-segment data {s0:#x}-{s1:#x} outside the object segment")
        rows = row_overlaps(c["unit"], c["seg"] * 16 + c["off"], c["size"])
        if rows:
            reasons.append(f"code-segment data overlaps function-table rows {rows[:4]}")
        t = match.Target(c["unit"], c["seg"], c["off"], c["size"])
        res = match.Binder(t, obj, dseg, None, placements, span=(s0, s1)).bind() if not reasons else None
        if res is not None:
            site_key.update(res.reloc_key)
            site_index.update(res.reloc_index)
            if (not res.exact and not module.get("extent") and res.reasons
                    and all(r.startswith("relocation order inside a target group") for r in res.reasons)):
                res.exact, res.reloc_order, res.reasons = True, "WITHIN_GROUP_PENDING", []
            reasons += res.reasons
        orig = x.read(c["unit"], t.linear, t.size)
        if sha(orig) != c["target_sha256"]:
            reasons.append("oracle bytes differ from the claim's target hash")
        ok = not reasons and res.exact
        if collect is not None and res is not None:
            collect.setdefault("code", []).append(_collected(c, t, res, ok))
        out["claims"][c["name"]] = {"exact": ok, "reasons": reasons, "kind": DATA_KIND,
                                    "fixups": len(res.fixups) if res else 0,
                                    "relocations": len(res.relocs_expected) if res else 0,
                                    "reloc_order": res.reloc_order if res else "?"}
        all_ok &= ok
    # the module's own code segments: a far pointer or near offset in its data to one of them
    # binds to the module frame at the located object origin (dispatch tables of the display
    # drivers, near-proc tables of 16B5/28BC/S21)
    own_code = {}
    for sname in {s for s, _ in deltas}:
        ds = {d for s, d in deltas if s == sname}
        if len(ds) == 1:
            own_code[sname] = {"seg": module["seg"], "off": ds.pop()}
    # private data placements must reproduce the oracle bytes they claim
    for segname, p in module.get("placements", {}).items():
        body = obj.segments.get(segname)
        sdef = segment_def(obj, segname)
        if body is None and sdef is not None and str(sdef.get("class", "")).upper() == "BSS":
            dres = verify_bss_placement(sdef, p)
            out.setdefault("data", {})[segname] = dres
            all_ok &= dres["exact"]
            continue
        if body is None and (sdef is None or not segdef_length(sdef)):
            out.setdefault("data", {})[segname] = {"exact": False, "reasons": ["segment absent"]}
            all_ok = False
            continue
        dres = verify_data_segment(obj, segname, p, placements, own_code=own_code, unit=module.get("unit"),
                                   collect=collect)
        if (not dres["exact"] and not module.get("extent") and dres["reasons"]
                and all(r.startswith("data relocation order inside target group") for r in dres["reasons"])):
            dres.update(exact=True, reasons=[], reloc_order="WITHIN_GROUP_PENDING")
        seglen = segment_length(obj, segname)
        if p.get("size", seglen) != seglen:
            dres["exact"] = False
            dres.setdefault("reasons", []).append(
                f"placement size {p.get('size')} != segment length {seglen} (claimed code could use unverified data)")
        out.setdefault("data", {})[segname] = dres
        all_ok &= dres["exact"]
    # module-level data rules: far segment order/contiguity, public addresses, data-only TUs
    mreasons = list(lint["refused"])
    if module.get("origin") is not None and not module.get("extent"):
        # a later object of a frame (UNIT:SEG@OFF) starts its code segment at the origin
        # (CODEALIGN-1; a complete TU is checked at its extent start in verify_extent)
        for sname in sorted({s for _, s, _ in located.values()}):
            mreasons += code_alignment_reasons(segment_def(obj, sname), module["seg"] * 16 + module["origin"])
    mreasons += placement_order_reasons(obj, module.get("placements", {}))
    mreasons += public_address_reasons(obj, module.get("placements", {}), strict=is_data_module(module))
    if is_data_module(module):
        mreasons += data_module_reasons(obj, module, claims)
    elif not claims and not module.get("placements"):
        mreasons.append("a module without claims must have placements")
    out["data_only"] = not claims
    if code_references is not None:
        import canonical
        try:
            out['owned_code_reference_count'] = canonical.check_owned_code_references(code_references, obj)
        except (ValueError, KeyError, TypeError) as error:
            mreasons.append('canonical owned code references: ' + str(error))
    if data_frame_references is not None:
        import canonical
        try:
            out['data_frame_reference_count'] = canonical.check_data_frame_references(data_frame_references, obj)
        except (ValueError, KeyError, TypeError) as error:
            mreasons.append('canonical data frame references: ' + str(error))
    out["communals"] = [{"name": c["name"], "kind": c["kind"], "length": c["length"]}
                        for c in getattr(obj, "communals", [])]
    if mreasons:
        out["module_reasons"] = mreasons
        all_ok = False
    ext = module.get("extent")
    if ext:
        tres = verify_extent(obj, ext, claims, scaff, site_key, site_index, placements=placements,
                             data_spans=data_spans, module=module, man=man)
        out["extent"] = tres
        all_ok &= tres["exact"]
        if collect is not None:
            names = {c["name"] for c in claims if not is_data_claim(c)}
            segs = {p["segment"] for p in obj.publics if match.c_name(p["name"]) in names}
            if len(segs) == 1:
                collect["code_segment"] = {"start": ext["start"], "end": ext["end"],
                                           "bytes": bytes(obj.segments.get(segs.pop(), b""))}
    out["exact"] = all_ok
    out["scaffold"] = sorted(scaff)
    # functions compiled into the module that are neither claimed nor in a SCAFFOLD block
    # (e.g. drafts kept in place for data order): unverified code, reported as debt
    claimed = {c["name"] for c in claims}
    undecorated = match.c_name
    code_segs = {p["segment"] for p in obj.publics if undecorated(p["name"]) in claimed}
    out["inplace_drafts"] = sorted(undecorated(p["name"]) for p in obj.publics
                                   if p["segment"] in code_segs and undecorated(p["name"]) not in claimed
                                   and undecorated(p["name"]) not in scaff
                                   and undecorated(p['name']) not in module.get('code_data_publics', {}))
    return out


def row_overlaps(unit: str, lin: int, size: int) -> list[str]:
    """Function-table rows of ``unit`` whose extent overlaps [lin, lin + size)."""
    import functions as fnmod
    return [f"{r['seg']:04X}:{r['off']:04X}+{r['size']}" for r in fnmod.table()["functions"]
            if r["unit"] == unit and r["seg"] * 16 + r["off"] < lin + size and lin < r["seg"] * 16 + r["off"] + r["size"]]


def _collected(c: dict, t, res, ok: bool) -> dict:
    """Bound claim observations for compiler diagnostics; never alter acceptance."""
    return {"name": c["name"], "kind": c.get("kind", "C"), "unit": c["unit"], "seg": c["seg"],
            "linear": t.linear, "bytes": res.candidate, "exact": ok, "reloc_order": res.reloc_order,
            "relocs": [(a, res.reloc_key.get(a), res.reloc_index.get(a)) for a in res.relocs_candidate],
            "fixups": res.fixups}


def verify_extent(obj, ext: dict, claims: list[dict], scaff: set, site_key: dict | None = None,
                  site_index: dict | None = None, placements: dict | None = None,
                  data_spans: dict | None = None, module: dict | None = None, man: dict | None = None) -> dict:
    """Complete translation unit: the claims tile the whole original code segment.

    The compiled code segment must have exactly ``end - start`` bytes, contain no
    scaffold, and every byte must be covered by a (separately verified) claim -- a
    procedure or explicit code-segment data (DATA_IN_CODE) -- except a trailing MSC
    word-alignment pad that must equal the oracle byte.

    One object placement (audit F-1): every claim lies at object offset (claim linear -
    extent start), and the whole code segment, bound as one span at the extent start, equals
    the oracle (bytes, fixups, relocation set).  A permutation of individually exact
    functions therefore fails.  Boundaries (F-2): every function-table row of the object's
    frame range lies inside the extent (``module``/``man`` given; extent_row_reasons).
    """
    reasons = []
    if scaff:
        reasons.append("scaffold present")
    start, end = ext["start"], ext["end"]
    names = {c["name"] for c in claims if not is_data_claim(c)}     # code-segment data has no public
    segs = {p["segment"] for p in obj.publics if match.c_name(p["name"]) in names}
    if len(segs) != 1:
        return {"exact": False, "reasons": reasons + [f"claims span segments {sorted(segs)}"]}
    seg = segs.pop()
    body = bytes(obj.segments.get(seg, b""))
    reasons += code_alignment_reasons(segment_def(obj, seg), start)
    if len(body) != end - start:
        reasons.append(f"segment length {len(body)} != extent {end - start}")
    names |= set((module or {}).get('code_data_publics', {}))
    if {match.c_name(p["name"]) for p in obj.publics if p["segment"] == seg} != names:
        reasons.append("segment publics differ from claims")
    misplaced = []
    for c in claims:
        want = c["seg"] * 16 + c["off"] - start
        if is_data_claim(c):
            got = (data_spans or {}).get(c["name"], (None,))[0]
        else:
            _, prec = match.public_in(obj, c["name"])
            got = prec["offset"] if prec is not None and prec["segment"] == seg else None
        if got != want:
            misplaced.append(f"{c['name']} at object offset " + ("?" if got is None else f"{got:04X}")
                             + f", extent needs {want:04X}")
    if misplaced:
        reasons.append("claims are not one object placement at the extent start: " + "; ".join(misplaced[:4]))
    if len(body) == end - start:
        cseg = claims[0]["seg"]
        whole = match.Binder(match.Target(claims[0]["unit"], cseg, start - cseg * 16, end - start), obj, seg, None,
                             placements or {}, span=(0, len(body))).bind()
        wr = [r for r in whole.reasons if not r.startswith("relocation order inside a target group")]
        if wr:
            reasons.append("whole object segment at the extent start: " + "; ".join(wr[:3]))
    if module is not None:
        reasons += extent_row_reasons(man if man is not None else load_manifest(), module, start, end)
    pos = start
    for a, b in sorted((c["seg"] * 16 + c["off"], c["seg"] * 16 + c["off"] + c["size"]) for c in claims):
        if a != pos:
            reasons.append(f"gap/overlap at {pos:05X}")
            break
        pos = b
    if pos != end:
        tail = exemod.load().read(claims[0]["unit"], pos, end - pos)
        if not (end - pos == 1 and body[-1:] == tail == bytes([0x90])):
            reasons.append(f"uncovered tail {pos:05X}-{end:05X}")
    # Cross-function relocation order is a separate proof level: bytes and per-function order are
    # already gated per claim; a complete TU whose record breaks between functions differ from the
    # original (e.g. a wrong /Zd-/Zi choice or source line layout) is reported, not hidden.
    hi_lin = None
    if module is not None:
        _, hi = object_range(man if man is not None else load_manifest(), module["unit"], module["seg"],
                             module.get("origin"))
        hi_lin = module["seg"] * 16 + hi
    reasons += extent_tail_reasons(claims[0]["unit"], end, claims[0]["seg"], hi_lin)
    order = extent_reloc_order(claims[0]["unit"], start, end, site_key or {}, site_index or {})
    if order["order"] == "SET_MISMATCH":
        reasons += order["reasons"]
    elif order["reasons"]:
        order["order"] = "CROSS_FUNCTION_PENDING"
    return {"exact": not reasons, "reasons": reasons, "reloc_order": order["order"],
            "order_reasons": order["reasons"]}


def extent_tail_reasons(unit: str, end: int, seg: int | None = None, hi_lin: int | None = None) -> list[str]:
    """The bytes between the extent end and the next known function must be link fill (00),
    so an extent cannot silently stop before a trailing function of the same frame (worker
    ovlB, S20).  When the next function belongs to another code frame, the gap is that
    module's leading bytes (e.g. 2650's mask table after 25E7) and is owned by its extent.
    A next function of the same frame that starts right at the extent end must belong to a
    later object of the frame (``hi_lin`` = linear start of the next object; audit F-2)."""
    import functions as fnmod
    rows = sorted((r["seg"] * 16 + r["off"], r["seg"]) for r in fnmod.table()["functions"] if r["unit"] == unit)
    nxt, nseg = next(((a, s) for a, s in rows if a >= end), (None, None))
    if nxt is None:
        return []
    if nxt == end:
        if seg is not None and nseg == seg and (hi_lin is None or nxt < hi_lin):
            return [f"the function at the extent end {end:05X} is in the same frame and owned by no later object "
                    f"(UNIT:SEG@OFF): the extent stops inside the module"]
        return []
    if seg is not None and nseg != seg:
        return []
    if nxt - end >= 16:
        return []          # a data/unknown gap, not module padding; the extent must be reviewed separately
    gap = exemod.load().read(unit, end, nxt - end)
    if any(gap):
        return [f"bytes after extent end {end:05X} up to next function {nxt:05X} are not fill: {gap.hex()}"]
    return []


def extent_row_reasons(man: dict, module: dict, start: int, end: int) -> list[str]:
    """Extent boundaries (audit F-2): the extent lies inside the object's frame range, starts at
    the object origin for a later object, and every function-table row of the frame whose
    offset lies in the object's range [origin, next object's origin) lies inside the extent.
    A row outside it must belong to another object of the frame (a manifest module
    ``UNIT:SEG@OFF``, whose key needs recorded origin evidence), so an extent cannot be
    trimmed at either end, and a frame cannot be split without an owner."""
    import functions as fnmod
    unit, seg, origin = module["unit"], module["seg"], module.get("origin")
    lo, hi = object_range(man, unit, seg, origin)
    reasons = []
    if not (seg * 16 + lo <= start < end <= seg * 16 + hi):
        reasons.append(f"extent {start:05X}-{end:05X} is outside the object's frame offsets {lo:04X}-{hi - 1:04X}")
    if origin is not None and start != seg * 16 + origin:
        reasons.append(f"extent start {start:05X} is not the object origin {seg * 16 + origin:05X}")
    outside = [f"{r['off']:04X}" for r in fnmod.table()["functions"]
               if r["unit"] == unit and r["seg"] == seg and lo <= r["off"] < hi
               and not start <= seg * 16 + r["off"] < end]
    if outside:
        reasons.append(f"function-table rows {seg:04X}:{','.join(outside[:6])} of this object's frame range lie "
                       f"outside the extent (trimmed extent, or another object needs its own UNIT:SEG@OFF module)")
    return reasons


def extent_reloc_order(unit: str, start: int, end: int, site_key: dict, site_index: dict) -> dict:
    """Relocation order of a complete TU across function boundaries.

    Per-claim checks see only the relocations inside one function.  RTLink groups relocations
    by target and keeps the object's FIXUPP order inside each group, so for a complete module
    the order inside every group must equal the object order over the whole segment (record
    breaks between functions, e.g. /Zd vs /Zi, show up only here)."""
    x = exemod.load()
    exp = [s * 16 + o for s, o in x.unit_relocs(unit) if start <= s * 16 + o < end]
    cand = sorted(site_index, key=lambda a: (site_index[a], a))
    if sorted(exp) != sorted(cand):
        return {"order": "SET_MISMATCH", "reasons": [f"extent relocation set differs ({len(cand)} vs {len(exp)})"]}
    if exp == cand:
        return {"order": "EXACT", "reasons": []}
    bad = [g for g in sorted(set(site_key.values()))
           if [a for a in exp if site_key.get(a) == g] != [a for a in cand if site_key.get(a) == g]]
    if bad:
        return {"order": "WITHIN_GROUP_MISMATCH",
                "reasons": [f"cross-function relocation order inside target group {g} differs" for g in bad[:4]]}
    return {"order": "GROUPED", "reasons": []}


def verify_bss_placement(sdef: dict, p: dict) -> dict:
    """A private _BSS placement has no file bytes to compare.  Require that it lies in
    DGROUP's uninitialised tail (beyond section 27's file data) and that its size is the
    SEGDEF length.  Its address is proven only by the code operands that bind to it; the
    placement within the BSS link order stays a hypothesis until the historical link."""
    x = exemod.load()
    s27 = x.sections[27]
    start = p["seg"] * 16 + p["off"]
    reasons = []
    if start < s27.load_linear + len(s27.data) - 3:
        reasons.append("BSS placement overlaps initialised data")
    if start + sdef["length"] > s27.load_linear + s27.mem_paras * 16:
        reasons.append("BSS placement beyond DGROUP memory")
    if p.get("size", sdef["length"]) != sdef["length"]:
        reasons.append(f"BSS size {sdef['length']} != placement {p.get('size')}")
    reasons += alignment_reasons(sdef, start)
    return {"exact": not reasons, "reasons": reasons, "size": sdef["length"], "kind": "BSS", "start": start,
            "align": sdef.get("alignment")}


ALIGN_BYTES = {"byte": 1, "word": 2, "dword": 4, "paragraph": 16, "page": 256}


def alignment_reasons(sdef: dict | None, start: int) -> list[str]:
    """A segment contribution starts at a multiple of its SEGDEF alignment (audit F-5): a
    word-aligned _DATA cannot be placed at an odd address."""
    a = ALIGN_BYTES.get(str((sdef or {}).get("alignment", "")), 1)
    if start % a:
        return [f"placement {start:05X} violates the segment's {sdef.get('alignment')} alignment"]
    return []


def code_alignment_reasons(sdef: dict | None, start: int) -> list[str]:
    """Rule CODEALIGN-1: an object's code segment starts at a multiple of its SEGDEF alignment.

    The linker places every code segment contribution at its own alignment: MSC 6.00 code
    segments are WORD aligned (every pinned MSC/QC profile and option set), so an object that
    follows an odd-length one starts after one ``00`` fill byte.  Evidence: all 94 code-frame
    transitions of the original (44 odd ends followed by 00 fill, 42 even ends contiguous, one
    exception that was a mis-framed boundary, root:1986/19A9), and MS LINK 5.10 and RTLink/Plus
    6.10 both insert the fill before a WORD segment and only omit it for a BYTE (MASM) segment
    (work/align/FINDINGS.json).  ``start`` is the object's first byte: a complete TU's
    extent start, or a later object's origin."""
    if sdef is None:
        return ["code segment has no SEGDEF"]
    return [f"CODEALIGN-1: code segment {sdef.get('name')} starts at {start:05X}, which violates its "
            f"{sdef.get('alignment')} SEGDEF alignment (the linker would place it at the next "
            f"{sdef.get('alignment')} boundary after link fill)" for _ in alignment_reasons(sdef, start)]


def _data_target(f: dict, placements: dict, unit: str | None = None):
    """(frame, offset-in-frame) of a data fixup target, or None.

    Segment targets: the module's placed segments and its own code segments (``placements``
    carries both).  Code externals (rules DATAPTR-1, VEC-1): a procedure with an RTLink
    vector is addressed through it, exactly like a far address in code (match.Binder); every
    other procedure is addressed directly (the S00-S03 dispatch tables in DGROUP point into
    their own overlay frames; no S27 pointer addresses the vector table)."""
    tk, tn = f["target_kind"], f["target"]
    if tk == "group" and tn == "DGROUP":
        return match.DGROUP_SEG, 0
    if tk == "segment":
        pl = placements.get(tn)
        if pl is None:
            return None
        return pl["seg"], pl["off"]
    s = match.obj_name_lookup(tn) if tk == "external" else None
    if s is None:
        return None
    if s["kind"] == "code":
        # rule VEC-1: a data pointer is never a call, so a vectored procedure is always
        # addressed through its vector (no instance among S27's 177 code pointers)
        v = match.vector_for(s.get("unit", "root"), s["seg"], s["off"])
        if v is not None:
            return exemod.MANAGER_SEG, v.offset
    return s["seg"], s["off"]


def verify_data_segment(obj, segname: str, p: dict, placements: dict | None = None,
                        own_code: dict | None = None, unit: str | None = None,
                        collect: dict | None = None) -> dict:
    """Bind a private data segment (CONST/_DATA/far data) at its placement and compare with
    S27 bytes.

    Supported fixups: base16 (segment words), offset16 (near/DGROUP or in-frame offsets) and
    pointer32 (far pointers: code, far data, this module's own placed segments and its own
    code segments ``own_code`` {segname: {"seg": frame, "off": origin}}).  The segment length
    is its SEGDEF length (a 64K segment has the big bit and length 0); bytes the object does
    not initialise are the linker's zero fill."""
    placements = {**(own_code or {}), **(placements or {})}
    placements.setdefault(segname, p)
    x = exemod.load()
    s27 = x.sections[27]
    seglen = segment_length(obj, segname)
    body = bytearray(obj.segments.get(segname, b""))
    body += bytes(seglen - len(body))
    start = p["seg"] * 16 + p["off"]
    size = p.get("size", seglen)
    body = body[:size]
    relocs_c = []
    rkey = {}
    reasons = []
    sdef = segment_def(obj, segname) or {}
    reasons += alignment_reasons(sdef, start)
    if not (s27.load_linear <= start and start + size <= s27.load_linear + len(s27.data)):
        return {"exact": False, "reasons": [f"placement {start:05X}+{size} outside section 27's file data"],
                "size": size, "start": start}
    for f in obj.linker_fixups:
        if f["segment"] != segname or f["offset"] >= size:
            continue
        tgt = _data_target(f, placements, unit)
        if tgt is None or f["self_relative"]:
            reasons.append(f"unsupported data fixup {f['loc']} {f['target_kind']}:{f['target']}")
            continue
        frame, off = tgt
        addend = int.from_bytes(bytes.fromhex(f["encoded_addend"]), "little")
        disp = f.get("displacement") or 0
        if f["frame_kind"] == "group" and f["frame"] == "DGROUP":
            value = frame * 16 + off - match.DGROUP_SEG * 16
            base = match.DGROUP_SEG
        else:
            value = off
            base = frame
        at = f["offset"]
        key = f"{f['target_kind']}:{f['target']}"
        if f["loc"] == "base16":
            struct_pack(body, at, frame)
            relocs_c.append(start + at)
            rkey[start + at] = key
        elif f["loc"] == "offset16":
            struct_pack(body, at, (value + addend + disp) & 0xFFFF)
        elif f["loc"] == "pointer32":
            struct_pack(body, at, (value + addend + disp) & 0xFFFF)
            if at + 2 < size:
                struct_pack(body, at + 2, base)
            relocs_c.append(start + at + 2)
            rkey[start + at + 2] = key
        else:
            reasons.append(f"unsupported data fixup {f['loc']} {key}")
    orig = s27.data[start - s27.load_linear:start - s27.load_linear + size]
    exp = [sg * 16 + o for sg, o in s27.relocs if start <= sg * 16 + o < start + size]
    if bytes(body) != orig:
        reasons.append("data bytes differ")
    order = "EXACT"
    if sorted(exp) != sorted(relocs_c):
        reasons.append(f"data relocation set differs {len(relocs_c)} vs {len(exp)}")
    elif exp != relocs_c:
        # same RTLink grouping as code relocations: object order inside each target group
        # is required, the between-group order is a linker property (docs/exe-format.md)
        for g in set(rkey.values()):
            if [a for a in exp if rkey.get(a) == g] != [a for a in relocs_c if rkey.get(a) == g]:
                reasons.append(f"data relocation order inside target group {g} differs")
        order = "GROUPED"
    if collect is not None:
        collect.setdefault("data", []).append({"segment": segname, "start": start, "seg": p["seg"],
                                               "bytes": bytes(body), "exact": not reasons,
                                               "relocs": [(a, rkey.get(a), i) for i, a in enumerate(relocs_c)]})
    return {"exact": not reasons, "reasons": reasons, "size": size, "reloc_order": order, "start": start,
            "class": str(sdef.get("class", "")), "align": sdef.get("alignment"), "far": p["seg"] != match.DGROUP_SEG}


def _far_class(sdef: dict | None) -> bool:
    return sdef is not None and str(sdef.get("class", "")).upper() == "FAR_DATA"


def placement_order_reasons(obj, placements: dict) -> list[str]:
    """Far segments of one object (class FAR_DATA, e.g. UNIT7_DATA and UNIT8_DATA of a file MSC
    split at 64K) are laid out by the linker in SEGDEF order, each paragraph aligned right after
    the previous one: the gap may only be paragraph fill (zero bytes, checked by validate)."""
    far = [(sd["index"], sd["name"]) for sd in obj.segment_defs
           if sd["name"] in placements and _far_class(sd)]
    reasons = []
    prev = None
    for _, name in sorted(far):
        p = placements[name]
        start = p["seg"] * 16 + p["off"]
        if prev is not None:
            pname, pend = prev
            want = (pend + 15) & ~15
            if start != want:
                reasons.append(f"far segment {name} at {start:05X}: after {pname} (SEGDEF order) it must "
                               f"start at {want:05X} (segment order / contiguity)")
            elif any(exemod.load().read("S27", pend, start - pend)):
                reasons.append(f"bytes between far segments {pname} and {name} are not link fill")
        prev = (name, start + p.get("size", segment_length(obj, name)))
    return reasons


def public_address_reasons(obj, placements: dict, strict: bool = False) -> list[str]:
    """Publics defined in placed data segments define the addresses other modules bind to:
    a registered name must sit at its registered address.  ``strict`` (data-only modules):
    every such public must also be registered."""
    reasons = []
    for pb in obj.publics:
        p = placements.get(pb["segment"])
        if p is None:
            continue
        lin = p["seg"] * 16 + p["off"] + pb["offset"]
        s = match.obj_name_lookup(pb["name"])
        if s is None:
            if strict:
                reasons.append(f"public {pb['name']} at {lin:05X} is not a registered data symbol")
            continue
        if s["kind"] != "data" or s["seg"] * 16 + s["off"] != lin:
            reasons.append(f"public {pb['name']} at {lin:05X}, registered at {s['seg']:04X}:{s['off']:04X}")
    return reasons


def data_module_reasons(obj, module: dict, claims: list) -> list[str]:
    """A data-only translation unit: no claims, no code, every segment with bytes placed."""
    reasons = []
    if claims:
        reasons.append("a data-only module has no claims")
    places = module.get("placements", {})
    if not places:
        reasons.append("a data-only module needs placements")
    for sd in obj.segment_defs:
        n, cls = sd["name"], str(sd.get("class", "")).upper()
        if cls in DEBUG_CLASSES:
            continue
        length = segment_length(obj, n)
        if cls.endswith("CODE") and length:
            reasons.append(f"data-only module has code ({n}, {length} bytes)")
        elif length and n not in places:
            reasons.append(f"segment {n} ({cls}, {length} bytes) is not placed")
    if "link_after" not in module:
        reasons.append("a data-only module records its link position (link_after)")
    far = far_placements(module)
    near = near_placements(module)
    if module.get("seg") == match.DGROUP_SEG:
        if far:
            reasons.append("a data-only module with far data is keyed by its first far frame, not data:55B3@OFF")
        elif near and near[0][0] != match.DGROUP_SEG * 16 + (module.get("origin") or 0):
            reasons.append(f"key origin {module.get('origin') or 0:04X} is not the DGROUP offset of the first "
                           f"contribution ({near[0][0] - match.DGROUP_SEG * 16:04X})")
    elif far and far[0][0] >> 4 != module.get("seg"):
        reasons.append(f"key frame {module.get('seg'):04X} is not the first far frame ({far[0][0] >> 4:04X})")
    return reasons


def far_placements(module: dict) -> list[tuple[int, int, str]]:
    """(linear start, size, segname) of a manifest module's far (non-DGROUP) placements."""
    return sorted((p["seg"] * 16 + p["off"], p.get("size", 0), n)
                  for n, p in module.get("placements", {}).items() if p["seg"] != match.DGROUP_SEG)


def near_placements(module: dict) -> list[tuple[int, int, str]]:
    """(linear start, size, segname) of a manifest module's DGROUP placements."""
    return sorted((p["seg"] * 16 + p["off"], p.get("size", 0), n)
                  for n, p in module.get("placements", {}).items() if p["seg"] == match.DGROUP_SEG)



def begdata_end(man: dict) -> int | None:
    """End of the DOSSEG BEGDATA class (the runtime NULL segment, placed at DGROUP:0 by rule
    DOSSEG_BEGDATA and accepted by tools/runtime.py): where the first _DATA may start."""
    rt = man.get("runtime", {})
    ends = [d["linear"] + d["size"] for m in rt.get("members", []) + rt.get("data_members", [])
            for d in m.get("data_segments", []) if d.get("rule") == "DOSSEG_BEGDATA"]
    return max(ends) if ends else None


def near_link_after_reasons(man: dict, module: dict, aligns: dict | None = None) -> list[str]:
    """``link_after`` of a DGROUP-only data module (``data:55B3@OFF``): the objects' contributions
    to one DGROUP segment (``_DATA``) follow link order, so the module named by ``link_after``
    must place the same segment and end where this one starts, up to alignment fill of this
    segment (SEGDEF alignment, ``aligns`` {segname: alignment}; word when unknown), which must
    be zero.  "" = the first contribution after the DOSSEG BEGDATA class (runtime NULL)."""
    la = module["link_after"]
    mine = near_placements(module)
    if not mine:
        return ["link_after is recorded but the module has no DGROUP placement"]
    start, _, seg = mine[0]
    al = ALIGN_BYTES.get((aligns or {}).get(seg) or "word", 2)
    if la == "":
        end, what = begdata_end(man), "the BEGDATA class (runtime NULL segment)"
        if end is None:
            return ["link_after FIRST (DGROUP): the runtime BEGDATA segment is not accepted (reviewed runtime publication belongs in tools/promote.py)"]
    else:
        prev = man["modules"].get(la)
        if prev is None:
            return [f"link_after {la}: no such module in the manifest"]
        theirs = [(a, n) for a, n, s in near_placements(prev) if s == seg]
        if not theirs:
            return [f"link_after {la}: that module has no {seg} placement"]
        end, what = theirs[0][0] + theirs[0][1], f"{la} {seg}"
    want = (end + al - 1) // al * al
    if start != want:
        return [f"link_after {la or 'FIRST'}: {what} ends at {end:05X}, so {seg} (align {al}) must start at "
                f"{want:05X}, not {start:05X}"]
    if any(exemod.load().read("S27", end, start - end)):
        return [f"link_after {la or 'FIRST'}: bytes between {end:05X} and {start:05X} are not link fill"]
    return []


def link_after_reasons(man: dict, key: str, module: dict, aligns: dict | None = None) -> list[str]:
    """``link_after``: the module whose far data immediately precedes this module's first far
    segment in the link ("" = the first far data of the program, section 27's start).  The gap
    may only be paragraph fill.  This is the link-order position of a module without code.
    DGROUP-only data modules (``data:55B3@OFF``): near_link_after_reasons."""
    if "link_after" not in module:
        return []
    if is_data_module(module) and module.get("seg") == match.DGROUP_SEG:
        return near_link_after_reasons(man, module, aligns)
    la = module["link_after"]
    mine = far_placements(module)
    if not mine:
        return ["link_after is recorded but the module has no far placement"]
    x = exemod.load()
    s27 = x.sections[27]
    start = mine[0][0]
    if la == "":
        return [] if start == s27.load_linear else [
            f"first far data of the program must start at {s27.load_linear:05X}, not {start:05X}"]
    prev = man["modules"].get(la)
    if prev is None:
        return [f"link_after {la}: no such module in the manifest"]
    theirs = far_placements(prev)
    if not theirs:
        return [f"link_after {la}: that module has no far placement"]
    end = max(a + n for a, n, _ in theirs)
    if start != (end + 15) & ~15 or start < end:
        return [f"link_after {la}: its far data ends at {end:05X}, this module starts at {start:05X}"]
    gap = x.read("S27", end, start - end)
    if any(gap):
        return [f"link_after {la}: bytes between {end:05X} and {start:05X} are not link fill"]
    return []


def placement_link_fill(placed: list[tuple]) -> tuple[int, int, list[str]]:
    """Link fill between the accepted file placements of section 27 (validate.py).
    ``placed`` = [(linear, size, owner, segname, far, alignment)].  A gap between two adjacent
    placements that the *next* segment's SEGDEF alignment explains (paragraph fill before a far
    segment, the single byte after an odd-length DGROUP segment before a word-aligned one) is
    linker fill and must be zero; overlaps fail.  Returns (fill bytes, of which in DGROUP,
    failures)."""
    x = exemod.load()
    fill = fill_dgroup = 0
    failures = []
    placed = sorted(placed, key=lambda p: p[:4])
    for (a0, n0, k0, s0, *_), (a1, n1, k1, s1, _f1, al1) in zip(placed, placed[1:]):
        al = ALIGN_BYTES.get(al1 or "", 0)
        if a0 + n0 > a1:
            failures.append(f"overlapping placements {k0} {s0} {a0:05X}+{n0} and {k1} {s1} {a1:05X}+{n1}")
        elif al and 0 < a1 - a0 - n0 < al and a1 % al == 0:
            gap = x.read("S27", a0 + n0, a1 - a0 - n0)
            if any(gap):
                failures.append(f"bytes between {k0} {s0} and {k1} {s1} ({al1} aligned) are not link fill")
            else:
                fill += len(gap)
                fill_dgroup += len(gap) if a0 >= match.DGROUP_SEG * 16 else 0
    return fill, fill_dgroup, failures


def placement_overlap_reasons(man: dict, key: str) -> list[str]:
    """No two modules place the same bytes (every placement has one owner)."""
    mine = [(p["seg"] * 16 + p["off"], p.get("size", 0), n)
            for n, p in man["modules"][key].get("placements", {}).items()]
    reasons = []
    for k, m in man["modules"].items():
        if k == key:
            continue
        for n2, p in m.get("placements", {}).items():
            a0, a1 = p["seg"] * 16 + p["off"], p["seg"] * 16 + p["off"] + p.get("size", 0)
            for b0, size, n in mine:
                if a0 < b0 + size and b0 < a1:
                    reasons.append(f"placement {n} {b0:05X}+{size} overlaps {k} {n2} {a0:05X}+{a1 - a0}")
    return reasons


def struct_pack(buf: bytearray, at: int, v: int) -> None:
    buf[at:at + 2] = (v & 0xFFFF).to_bytes(2, "little")


def write_manifest(man: dict) -> None:
    """Atomic replace, so concurrent readers never see a partial manifest."""
    from lockfile import atomic_write_text
    atomic_write_text(MANIFEST, json.dumps(man, indent=1) + "\n", newline="\n")
