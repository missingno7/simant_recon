"""Independent, standard-library reader for docs/formats.md (no game imports).

The SaveRec table is read from the specification so it has one published wire
description. Bytes returned by this module are for inspection, never build input.
CLI output is metadata only; unknown fields remain explicitly labelled.
"""
from __future__ import annotations

import argparse
from dataclasses import dataclass
import hashlib
import json
from pathlib import Path
import re
import struct

ROOT = Path(__file__).resolve().parents[1]
KINDS = ("WIN WINLABEL BITMAP STR STRS PCM MENU CSRMASK CSRPIC HEXA TEXT "
         "FONT ANIM ANIMDLT SCREEN PALETTE INST CARD SONG CARDTITLE MIDI STYLE PATS").split()


def require(condition, message):
    if not condition:
        raise ValueError(message)


def words(data, endian="<", signed=False):
    require(len(data) % 2 == 0, "odd word extent")
    return list(struct.unpack(endian + ("h" if signed else "H") * (len(data) // 2), data))


class LZSS:
    """DOS reset: spaces at 0..4077; last 18 bytes retain previous state.

    A fresh process has zero-filled storage there. Calls preserve partial matches.
    For a standalone record requiring prior tail contents, callers must supply
    the same instance and decode in runtime order. The shipped streams never
    depend on that tail (the test checks poison-tail contrasts).
    """
    def __init__(self):
        self.ring = bytearray(4096)

    def start(self, packed):
        self.ring[:4078] = b" " * 4078
        self.input = packed
        self.at = 0
        self.write = 4078
        self.bits = 0
        self.flags = 0
        self.match = self.left = 0

    def byte(self):
        require(self.at < len(self.input), "truncated LZSS input")
        value = self.input[self.at]
        self.at += 1
        return value

    def read(self, length):
        require(length >= 0, "negative LZSS extent")
        result = bytearray()
        while len(result) < length:
            if self.left:
                value = self.ring[self.match]
                self.match = (self.match + 1) & 4095
                self.left -= 1
            else:
                if not self.bits:
                    self.flags = self.byte()
                    self.bits = 8
                literal = self.flags & 1
                self.flags >>= 1
                self.bits -= 1
                if not literal:
                    low, high = self.byte(), self.byte()
                    self.match = low | ((high & 240) << 4)
                    self.left = (high & 15) + 3
                    continue
                value = self.byte()
            result.append(value)
            self.ring[self.write] = value
            self.write = (self.write + 1) & 4095
        return bytes(result)


def lzss(packed, length):
    decoder = LZSS()
    decoder.start(packed)
    return decoder.read(length)


@dataclass(frozen=True)
class Record:
    database: str
    index: int
    offset: int
    id: int
    kind: int
    flags: int
    header: bytes
    stored: bytes
    payload: bytes  # DBRecall output before its application callback


def database(ndx: bytes, dat: bytes, name=""):
    require(len(ndx) >= 20 and len(dat) >= 14, "short database header")
    count = struct.unpack_from("<H", ndx)[0]
    require(len(ndx) >= 20 + 8 * count, "short active index")
    require((len(ndx) - 20) % 8 == 0, "partial index row")
    entries = [struct.unpack_from("<IhBB", ndx, 20 + 8 * i) for i in range(count)]
    require([(r[2], r[1]) for r in entries] == sorted((r[2], r[1]) for r in entries),
            "index keys out of order")
    result = []
    for i, (offset, ident, kind, flags) in enumerate(entries):
        at = 14 + offset
        require(at + 10 <= len(dat), "record header outside DAT")
        header = dat[at:at + 10]
        size = struct.unpack_from("<H", header, 6)[0]
        require(at + 10 + size <= len(dat), "record payload outside DAT")
        stored = dat[at + 10:at + 10 + size]
        if not size or not flags & 1:
            payload = stored
        elif flags & 4:
            payload = b"\xff\xff" + stored
        else:
            require(size >= 2, "missing LZSS size word")
            payload = lzss(stored[2:], int.from_bytes(stored[:2], "little"))
        result.append(Record(name, i, offset, ident, kind, flags, header, stored, payload))
    return result


def cstring(data, at=0):
    require(0 <= at < len(data), "string offset outside payload")
    end = data.find(b"\0", at)
    require(end >= 0, "unterminated byte string")
    return data[at:end], end + 1


def string_list(data):
    require(len(data) >= 2, "short STRS")
    count = int.from_bytes(data[:2], "big")
    at, result = 2, []
    for _ in range(count):
        require(at < len(data), "missing Pascal string length")
        size = data[at]
        require(at + 1 + size <= len(data), "short Pascal string")
        result.append(data[at + 1:at + 1 + size])
        at += 1 + size
    require(at == len(data), "unexplained STRS tail")
    return result


def menu(data):
    ranges = []
    def offsets(start):
        at, result = start, []
        while True:
            require(at + 4 <= len(data), "unterminated menu pointer table")
            off = int.from_bytes(data[at:at + 4], "little")
            at += 4
            if off == 0:
                ranges.append((start, at))
                return result
            require(off < len(data), "menu pointer outside record")
            result.append(off)
    outer = offsets(0)
    result = []
    for off in outer:
        items = []
        for pointer in offsets(off):
            value, stop = cstring(data, pointer)
            ranges.append((pointer, stop))
            items.append(value)
        result.append(items)
    at = 0
    for start, stop in sorted(ranges):
        require(start == at, "gap/overlap in menu topology")
        at = stop
    require(at == len(data), "unexplained menu tail")
    require(result and len(result) == len(result[0]) + 1, "menu title/list mismatch")
    return result


def picture(data, *, display="planar"):
    if data[:2] in (b"\xff\xff", b"\0\x80"):
        require(len(data) >= 4, "short packed picture")
        # +2 is passed as input bound by DOS; shipped records also make it
        # the complete decompressed extent. Validate that observation here.
        data = lzss(data[4:], int.from_bytes(data[2:4], "little"))
    require(len(data) >= 12, "short picture header")
    typ, depth, width, height = struct.unpack_from("<HB5xHH", data)
    require(typ in (0, 3) and width > 0 and height > 0, "unsupported picture type/size")
    bits = data[12:]
    stride = (width + 7) // 8
    if display == "planar":
        require(depth in (1, 4), "unsupported planar picture depth")
        row_size = stride * (depth + (typ == 3))
        require(len(bits) == row_size * height, "picture raster extent mismatch")
        pixels = []
        for y in range(height):
            row = bits[y * row_size:(y + 1) * row_size]
            for x in range(width):
                shift, byte = 7 - (x & 7), x // 8
                value = sum(((row[(p + (typ == 3)) * stride + byte] >> shift) & 1) << p
                            for p in range(depth))
                pixels.append(None if typ == 3 and not (row[byte] >> shift) & 1 else value)
    elif display == "vga8" and typ == 0:
        require(depth == 8 and len(bits) == width * height, "invalid VGA8 raster")
        pixels = list(bits)
    elif display == "tandy":
        require(len(bits) == ((width + 1) // 2) * height, "invalid Tandy raster")
        pixels = [((bits[y * ((width + 1) // 2) + x // 2] >> (4 if x % 2 == 0 else 0)) & 15)
                  for y in range(height) for x in range(width)]
        if typ == 3:
            pixels = [None if p == 13 else p for p in pixels]
    else:
        raise ValueError("unverified masked alternate-display picture layout")
    return dict(type=typ, depth=depth, width=width, height=height,
                prefix_unknown=data[3:8], raster=bits, pixels=pixels)


def window(data):
    require(len(data) >= 44, "short window header")
    count = struct.unpack_from("<H", data, 12)[0]
    at = 44 + count * 4
    require(at <= len(data), "short window pointer slots")
    result = []
    for index in range(count):
        require(at + 40 <= len(data), "short object header")
        size = struct.unpack_from("<H", data, at + 34)[0]
        require(size >= 40 and at + size <= len(data), "invalid object stride")
        obj = data[at:at + size]
        typ = obj[33]
        item = dict(index=index, offset=at, size=size, bounds=words(obj[:8], signed=True),
                    layout=words(obj[8:16], signed=True), operands=words(obj[16:24], signed=True),
                    modes=words(obj[24:32], signed=True), group=obj[32], type=typ,
                    flags=int.from_bytes(obj[36:38], "little"), colors=list(obj[38:40]),
                    payload=obj[40:])
        if typ in (5, 9, 12, 16, 17, 18):
            text_offset = 46 if typ >= 16 else 42
            item["text"], stop = cstring(obj, text_offset)
            item["uninterpreted_tail"] = obj[stop:]
        result.append(item)
        at += size
    require(at == len(data), "unexplained window tail")
    return dict(header=data[:44], pointer_slots=data[44:44 + 4 * count], objects=result)


def delta_samples(data):
    require(len(data) >= 16, "short PCM delta table")
    acc, output = 128, bytearray()
    for byte in data[16:]:
        for nibble in (byte >> 4, byte & 15):
            acc = (acc + data[nibble]) & 255
            output.append(acc)
    return bytes(output)


def patterns(data, ident):
    require(len(data) >= 2, "short PATS consumer prefix")
    if ident == 10000:
        require(data[:2] == b"\0\3", "unexpected PATS10000 header")
        count = 3
    elif ident == 10010:
        count = max(0, int.from_bytes(data[1:2], "little", signed=True))
    else:
        raise ValueError("unverified PATS id")
    end = 2 + count * 8
    require(end <= len(data), "short PATS bitmap body")
    return dict(count=count, patterns=[data[i:i + 8] for i in range(2, end, 8)],
                inverted=bytes(x ^ 255 for x in data[2:end]), unknown=data[end:])


def tile(data):
    """One 16x16 HCEGANT terrain/life record; masks are per-pixel booleans."""
    require(len(data) in (128, 160, 192), "unverified tile record extent")
    row_size = len(data) // 16
    colors_at = row_size - 8
    pixels, replace, prefix = [], [], []
    for y in range(16):
        row = data[y * row_size:(y + 1) * row_size]
        for x in range(16):
            byte, bit = x // 8, 7 - (x & 7)
            pixels.append(sum(((row[colors_at + 2 * p + byte] >> bit) & 1) << p for p in range(4)))
            if colors_at:
                replace.append(bool((row[byte] >> bit) & 1))
            if colors_at == 4:
                prefix.append(bool((row[2 + byte] >> bit) & 1))
    return dict(pixels=pixels, replace=replace or None, prefix=prefix or None)


FONT_FIELDS = ("fontType firstChar lastChar widMax kernMax nDescent fRectWidth "
               "fRectHeight owTLoc ascent descent leading rowWords").split()


def font(data):
    require(len(data) >= 26, "short font header")
    values = words(data[:26], ">", signed=True)
    fields = dict(zip(FONT_FIELDS, values))
    count = fields["lastChar"] - fields["firstChar"] + 3
    size = 2 * fields["rowWords"] * fields["fRectHeight"]
    require(count > 1 and size > 0, "invalid font dimensions")
    end = 26 + size + count * 4
    require(end <= len(data), "short font image/tables")
    loc = words(data[26 + size:26 + size + 2 * count], ">")
    ow = words(data[26 + size + 2 * count:end], ">")
    require(loc == sorted(loc), "nonmonotone font locations")
    require(max(loc) <= fields["rowWords"] * 16, "font location beyond row")
    return dict(header=fields, image=data[26:26 + size], locations=loc, offset_widths=ow,
                missing=count - 2, tail=data[end:])


def card(data):
    require(len(data) >= 4, "short CARD")
    at, chunks = 4, []
    while at < len(data):
        require(at + 4 <= len(data), "short card tag")
        tag = data[at:at + 4]
        at += 4
        if tag[:1] == b"P":
            require(at + 12 <= len(data), "short card picture")
            vals = words(data[at:at + 12], ">", signed=True)
            at += 12
            count = vals[-1]
            require(count >= 0 and at + count * 10 <= len(data), "invalid card links")
            links = [words(data[at + i * 10:at + (i + 1) * 10], ">", signed=True)
                     for i in range(count)]
            at += count * 10
            chunks.append(dict(tag=tag, picture=vals[0], rect=vals[1:5], links=links))
        elif tag[:1] == b"T":
            require(at + 10 <= len(data), "short card text")
            vals = words(data[at:at + 10], ">", signed=True)
            at += 10
            count = vals[-1]
            require(count >= 0 and at + count * 2 <= len(data), "invalid card frames")
            chunks.append(dict(tag=tag, rect=vals[:4], frames=words(data[at:at + count * 2], ">")))
            at += count * 2
        else:
            raise ValueError("unknown CARD tag")
    return dict(size=words(data[:4], ">"), chunks=chunks)


def style(data):
    require(len(data) >= 2, "short STYLE")
    count = int.from_bytes(data[:2], "big")
    require(len(data) == 2 + count * 20, "invalid STYLE extent")
    return [dict(zip(("position height ascent font face size red green blue").split(),
                     struct.unpack_from(">I8H", data, 2 + i * 20))) for i in range(count)]


def vlq(data, at):
    value = 0
    for _ in range(4):
        require(at < len(data), "truncated MIDI VLQ")
        byte = data[at]
        at += 1
        value = value * 128 + (byte & 127)
        if byte < 128:
            return value, at
    raise ValueError("MIDI VLQ longer than four bytes")


def midi(data):
    require(data[:4] == b"MThd" and len(data) >= 14, "missing SMF header")
    size, fmt, count, division = struct.unpack_from(">IHHH", data, 4)
    require(size == 6 and fmt in (0, 1, 2) and count > 0, "invalid SMF header")
    at, tracks = 14, []
    while at < len(data):
        require(data[at:at + 4] == b"MTrk" and at + 8 <= len(data), "missing MIDI track")
        size = int.from_bytes(data[at + 4:at + 8], "big")
        at += 8
        require(at + size <= len(data), "truncated MIDI track")
        track, pos, running, events = data[at:at + size], 0, None, []
        at += size
        ended = False
        while pos < len(track):
            delta, pos = vlq(track, pos)
            require(pos < len(track), "missing MIDI status")
            if track[pos] >= 128:
                status = track[pos]
                pos += 1
            else:
                require(running is not None, "MIDI data without running status")
                status = running
            meta = None
            if status < 0xf0:
                require(status >= 0x80, "invalid MIDI status")
                running = status
                length = 1 if status & 0xf0 in (0xc0, 0xd0) else 2
            elif status in (0xf0, 0xf7, 0xff):
                running = None
                if status == 0xff:
                    require(pos < len(track), "missing MIDI meta type")
                    meta = track[pos]
                    pos += 1
                length, pos = vlq(track, pos)
            else:
                raise ValueError("unverified MIDI system status")
            require(pos + length <= len(track), "truncated MIDI event")
            value = track[pos:pos + length]
            if status < 0xf0:
                require(all(x < 128 for x in value), "MIDI status in channel data")
            events.append(dict(delta=delta, status=status, meta=meta, data=value))
            pos += length
            if meta == 0x2f:
                require(length == 0 and pos == len(track), "invalid MIDI end-of-track")
                ended = True
        require(ended, "missing MIDI end-of-track")
        tracks.append(events)
    require(len(tracks) == count and (fmt != 0 or count == 1), "SMF track count mismatch")
    return dict(format=fmt, division=division, tracks=tracks)


def payload(record):
    """Decode each shipped kind. Unknown semantic fields are retained, never guessed."""
    data, ident, kind, stem = record.payload, record.id, record.kind, record.database
    if kind == 0:
        if ident < 128:
            return window(data)
        if ident == 128:
            return dict(counts=words(data[:6]), unknown=data[6:])
        if ident == 129:
            require(len(data) % 6 == 0, "invalid UI color rows")
            return dict(color_rows=[list(data[i:i + 6]) for i in range(0, len(data), 6)])
        if ident == 131:
            return dict(purge_flags=list(data))
    if kind == 2:
        return picture(data)
    if kind == 4:
        return dict(strings=string_list(data))
    if kind == 5:
        return dict(delta_table=list(data[:16]), samples=delta_samples(data))
    if kind == 6:
        return dict(lists=menu(data))
    if kind in (7, 8):
        require(len(data) >= 4, "short cursor raster")
        w, h = struct.unpack_from("<HH", data)
        n = ((w + 7) // 8) * h
        planes = 1 if kind == 7 else 4
        require(n > 0 and len(data) == 4 + planes * n, "cursor extent mismatch")
        raster = picture(struct.pack("<hB5xHH", 0, planes, w, h) + data[4:])
        return dict(width=w, height=h, planes=planes, raster=data[4:], pixels=raster["pixels"])
    if kind == 9:
        if stem == "SHARED" and ident == 1000:
            require(len(data) == 128, "invalid sine quadrant")
            return dict(sine_q15=words(data, ">", signed=True))
        if stem == "HCEGANT" and ident == 0:
            require(len(data) == 320, "invalid layout override extent")
            return dict(layouts=[words(data[i:i + 8], signed=True) for i in range(0, 320, 8)])
        strides = {9: (128, 256), 10: (128, 256), 13: (192, 128), 14: (192, 128),
                   **{i: (160, 128) for i in range(15, 21)}}
        if stem == "HCEGANT" and ident in strides:
            stride, count = strides[ident]
            require(len(data) == stride * count, "invalid tile bank extent")
            return dict(stride=stride, tiles=[tile(data[i:i + stride]) for i in range(0, len(data), stride)])
        return dict(unresolved="opaque HEXA table", data=data)
    if kind in (10, 19):
        if kind == 19:
            value, stop = cstring(data)
            require(stop == len(data), "CARDTITLE tail")
            return dict(text=value)
        return dict(text=data)  # TEXT can contain embedded NUL/control bytes
    if kind == 11:
        if stem == "SHARED" and ident in (2, 3):
            return font(data)
        return dict(unresolved="unused FONT encoding; no established DOS kind-11 consumer", data=data)
    if kind == 15:
        require(len(data) >= 2, "short palette")
        count, typ = data[:2]
        entries = (count or 256) if typ == 0 else 16
        used = 2 + (entries * 3 if typ == 0 else 17)
        require(typ in (0, 1) and len(data) >= used, "invalid palette")
        return dict(count=count, entries=entries, type=typ, values=data[2:used], unknown=data[used:])
    if kind == 17:
        return card(data)
    if kind == 18:
        require(len(data) == 18, "unexpected SONG extent")
        w = words(data, ">")
        return dict(midi_id=w[0], transpose=struct.unpack_from(">h", data, 6)[0],
                    uninterpreted_words=w[1:3] + w[4:])
    if kind == 20:
        return midi(data)
    if kind == 21:
        return dict(runs=style(data))
    if kind == 22:
        return patterns(data, ident)
    return dict(unresolved="unverified resource kind", data=data)


def save_layout(spec=None):
    text = (spec or ROOT / "docs/formats.md").read_text(encoding="utf-8")
    rows = []
    for match in re.finditer(r"^\| (\d+) \| (\d+) \| (\d+) \| (\d+) \| `([^`]+)` \|", text, re.M):
        index, offset, size, count = map(int, match.groups()[:4])
        require(index == len(rows) and offset == sum(r[2] * r[3] for r in rows),
                "noncontiguous SaveRec specification")
        rows.append((index, offset, size, count, match[5]))
    require(len(rows) == 307 and sum(r[2] * r[3] for r in rows) == 48386,
            "incomplete SaveRec specification")
    return rows


def save(data, spec=None, *, allow_tail=False):
    require(len(data) >= 48386 and (allow_tail or len(data) == 48386), "save requires 48386 bytes")
    result = {}
    for _, offset, size, count, name in save_layout(spec):
        raw = data[offset:offset + size * count]
        # Bit-preserving wire integers; signedness/packed semantics are in the
        # linked registry. In particular four-byte points are two i16, not i32.
        result[name] = dict(raw=raw, element_size=size, count=count,
                            values=[int.from_bytes(raw[i:i + size], "little")
                                    for i in range(0, len(raw), size)])
    return result


def config(data):
    # ReadWord consumes ONE delimiter after each token. read(mode,1) does not
    # skip further whitespace. Reproduce this instead of a friendly split().
    at = 0
    def skip_two():
        nonlocal at
        for _ in range(2):
            while at < len(data) and data[at] in b" \t\r\n\v\f":
                at += 1
            while at < len(data) and data[at] not in b" \t\r\n\v\f":
                at += 1
            require(at < len(data), "configuration token lacks delimiter")
            at += 1
    skip_two()
    require(at < len(data), "missing display byte")
    mode = chr(data[at])
    at += 1
    skip_two()
    require(at < len(data), "missing sound byte")
    sound = data[at]
    modes = {"?": -1, "E": 0, "T": 2, "H": 3, "e": 4, "M": 5, "m": 7, "V": 8}
    require(mode in modes, "invalid DOS configuration display byte")
    return dict(display=mode, mode=modes[mode], sound=sound - 48 if 48 <= sound <= 57 else -1,
                unread=data[at + 1:])


def heap_dump(data):
    """Diagnostic framing; preserve free-form header and allocation names.

    This is not game state. Unknown allocation rows fail rather than disappearing
    from a supposedly complete parse.
    """
    dumps, current, section = [], None, "header"
    row_pattern = re.compile(
        r"([0-9A-Fa-f]{4}:[0-9A-Fa-f]{4}|----:----)->([0-9A-Fa-f]{4}:[0-9A-Fa-f]{4}): *"
        r"size=([0-9a-fA-F]+)(?:, (\d+))?, type=([ *])([^ ]+) age= *(-?\d+) name=(.*)")
    for line in data.decode("ascii").splitlines():
        if line.startswith("Ralloc dump at "):
            current = dict(header=[], handles=[], locations=[])
            dumps.append(current)
            section = "header"
        if not line:
            continue
        require(current is not None, "heap dump without heading")
        if line.rstrip() == "By handles:":
            section = "handles"
        elif line.rstrip() == "By location:":
            section = "locations"
        elif section == "header":
            current["header"].append(line)
        else:
            match = row_pattern.fullmatch(line)
            require(match is not None, "unrecognized heap-dump allocation row")
            handle, pointer, size, decimal, lock, typ, age, name = match.groups()
            if section == "handles":
                require(decimal is None, "unexpected paragraphs in handle section")
                size_bytes, paras = int(size, 10), None
            else:
                require(decimal is not None, "missing byte size in location section")
                size_bytes, paras = int(decimal), int(size, 16)
                require(size_bytes == paras * 16, "heap size units disagree")
            current[section].append(dict(handle=handle, pointer=pointer, bytes=size_bytes,
                paragraphs=paras, locked=lock == "*", type=typ, age=int(age), name=name))
    require(dumps, "empty heap dump")
    return dumps


def census(assets):
    report = dict(databases={}, fonts={}, unresolved=[])
    for stem in ("HCEGANT", "SHARED", "SOUND"):
        ndx, dat = ((assets / (stem + ext)).read_bytes() for ext in (".NDX", ".DAT"))
        records = database(ndx, dat, stem)
        kinds, rows = {}, []
        for r in records:
            decoded = payload(r)
            kinds[str(r.kind)] = kinds.get(str(r.kind), 0) + 1
            row = dict(index=r.index, id=r.id, kind=r.kind, flags=r.flags,
                       stored_bytes=len(r.stored), recalled_bytes=len(r.payload),
                       recalled_sha256=hashlib.sha256(r.payload).hexdigest())
            if "unresolved" in decoded:
                row["unresolved"] = decoded["unresolved"]
                report["unresolved"].append(dict(database=stem, id=r.id, kind=r.kind,
                                                 reason=decoded["unresolved"]))
            rows.append(row)
        last = max(24 + r.offset + len(r.stored) for r in records)
        report["databases"][stem] = dict(count=len(records), kinds=kinds, records=rows,
            inactive_index_rows=(len(ndx) - 20) // 8 - len(records),
            unindexed_dat_tail_bytes=len(dat) - last,
            files={ext: dict(bytes=len(raw), sha256=hashlib.sha256(raw).hexdigest())
                   for ext, raw in (("NDX", ndx), ("DAT", dat))})
    for i in range(1, 5):
        name = f"FONT{i}"
        decoded = font((assets / name).read_bytes())
        report["fonts"][name] = dict(header=decoded["header"], glyph_slots=len(decoded["locations"]),
                                     unused_tail_bytes=len(decoded["tail"]))
    cfg = config((assets / "SIMANT.CFG").read_bytes())
    report["config"] = {k: v for k, v in cfg.items() if k != "unread"}
    diagnostic = assets / "RALLOC.DMP"
    if diagnostic.is_file():
        report["heap_dumps"] = [dict(handles=len(d["handles"]), locations=len(d["locations"]))
                                for d in heap_dump(diagnostic.read_bytes())]
    report["save"] = dict(records=len(save_layout()), bytes=48386)
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--assets", type=Path, default=ROOT / "assets")
    parser.add_argument("--save", type=Path)
    parser.add_argument("--out", type=Path, help="metadata JSON under build/ (no resource content)")
    args = parser.parse_args()
    report = census(args.assets)
    if args.save:
        report["decoded_save_records"] = len(save(args.save.read_bytes()))
    if args.out:
        require(args.out.resolve().is_relative_to((ROOT / "build").resolve()), "output must be under build/")
        args.out.parent.mkdir(parents=True, exist_ok=True)
        args.out.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(dict(records=sum(d["count"] for d in report["databases"].values()),
                         fonts=len(report["fonts"]), unresolved=report["unresolved"]), indent=2))


if __name__ == "__main__":
    main()
