import argparse
from collections import Counter
import json
from pathlib import Path
import re
import runpy
import struct


HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
DEFAULT_ASSETS = Path("D:/Prog/simant_recon/build/current/portable/runtime-assets")
EXPECTED = {0x0000: (23, 0x050E), 0x0100: (31, 0x0406), 0x1900: (22, 0x0406)}


def decode_objects(records):
    objects = {}
    for owner, (expected_count, expected_flags) in EXPECTED.items():
        data = records[0, owner >> 8]
        count = struct.unpack_from("<H", data, 0x0C)[0]
        flags = struct.unpack_from("<H", data, 0x1C)[0]
        assert (count, flags) == (expected_count, expected_flags)
        offset = 0x2C + 4 * count
        for index in range(count):
            rect = struct.unpack_from("<4h", data, offset)
            group, kind, size, flags, palette, alternate = struct.unpack_from(
                "<BBHHBB", data, offset + 0x20
            )
            assert 0x28 <= size <= len(data) - offset
            payload = data[offset + 0x28:offset + size]
            picture = struct.unpack_from("<H", payload)[0] if kind == 6 else None
            objects[owner + index] = {
                "rect": rect,
                "flags": flags,
                "kind": kind,
                "group": group,
                "palette": palette,
                "alternate": alternate,
                "picture": picture,
                "payload": payload,
            }
            offset += size
        assert offset == len(data), hex(owner)
    return objects


def verify_resource_details(records, objects, lzss):
    picture_sizes = {
        0x0002: (15001, 174, 238),
        0x0003: (15000, 48, 252),
        0x0103: (14001, 512, 133),
        0x0104: (14000, 512, 46),
        0x1904: (7010, 512, 46),
        0x1906: (7011, 512, 47),
    }
    for obj, (pic, width, height) in picture_sizes.items():
        assert objects[obj]["picture"] == pic, hex(obj)
        data = records[2, pic]
        if data[:2] == b"\xff\xff":
            data = lzss(data[4:], struct.unpack_from("<H", data, 2)[0])
        assert struct.unpack_from("<2H", data, 8) == (width, height), pic

    assert [code for code, obj in objects.items() if obj["flags"] & 4] == [0x190D]
    assert [objects[code]["flags"] for code in (5, 6, 8, 15, 16, 0x106, 0x109, 0x1908, 0x190E)] == [
        0x0803, 0x0003, 0x0C2B, 0x000B, 0x0803, 0x0C23, 0x0823, 0x0C23, 0x0C2B
    ]
    assert [objects[code]["flags"] for code in (0x0002, 0x0103, 0x1906, 0x1902)] == [
        0x0800, 0x0800, 0x0800, 0x0202
    ]
    pal = records[0, 0x81]
    expected_colors = {3: (15, 0, 0), 4: (1, 12, 12), 9: (15, 12, 12), 10: (3, 12, 12), 14: (3, 0, 1)}
    for row, colors in expected_colors.items():
        assert tuple(pal[row * 6 + index] for index in (0, 2, 3)) == colors
    assert [objects[code]["palette"] for code in (17, 18, 19, 0x119, 0x11A, 0x11B, 0x11C, 0x11D, 0x11E)] == [
        4, 9, 10, 3, 14, 3, 14, 3, 14
    ]
    left, top, right, bottom = objects[0x118]["rect"]
    for code in range(0x119, 0x11F):
        obj = objects[code]
        l, t, r, b = obj["rect"]
        assert left <= l < r <= right and top <= t < b <= bottom
        assert not obj["flags"] & 2
    for code in (0x190C, 0x1912, 0x1913):
        obj = objects[code]
        assert (obj["kind"], obj["palette"]) == (16, 3)
        assert obj["payload"][0] == 3 and obj["payload"][6:9] == b"%d\0"


def verify_bindings(objects):
    rows = json.loads((HERE / "bindings.json").read_text(encoding="utf-8"))
    by_code = {int(row["code"], 16): row for row in rows}
    assert len(rows) == len(by_code) and set(by_code) == set(objects)
    keys = {"window", "code", "role", "static_only", "state", "action", "tooltip", "evidence", "confidence"}
    state_keys = {"visual", "rule", "source_vars", "snapshot_field"}
    action_keys = {"event", "gesture", "route", "notes"}
    counts = Counter()
    line_counts = {}
    for code, row in by_code.items():
        assert set(row) == keys, row["code"]
        assert int(row["window"], 16) == code & 0xFF00
        assert row["static_only"] == (not row["state"])
        assert row["tooltip"] and row["role"] and row["confidence"]
        assert set(row["action"]) == action_keys and row["action"]["route"]
        if row["action"]["event"] is not None:
            assert int(row["action"]["event"], 16) == code and objects[code]["flags"] & 2
        for state in row["state"]:
            assert set(state) == state_keys and state["source_vars"] and state["rule"]
            assert state["snapshot_field"] is None or isinstance(state["snapshot_field"], str)
        assert row["evidence"]
        for loc in row["evidence"]:
            filename, number = loc.rsplit(":", 1)
            if filename not in line_counts:
                line_counts[filename] = len((ROOT / filename).read_bytes().splitlines())
            assert 1 <= int(number) <= line_counts[filename], loc
        counts[row["window"]] += 1
    assert list(counts.values()) == [23, 31, 22], counts

    adapter = (ROOT / "portable/whole_program/enhanced/actions.c").read_text()
    button_source = (ROOT / "portable/whole_program/platform/sdl3/native_workspace.c").read_text(encoding="utf-8")
    binding_ids = {int(literal, 0) for literal in re.findall(
        r'^\s*(0x[0-9a-f]+|[0-9]+),\s*"[A-Z][0-9]{2}",', adapter, flags=re.MULTILINE
    )}
    table_ids = {int(literal, 0) for literal in re.findall(
        r'\bWS_(?:ANT|YARD_CONTROL),\s*(0x[0-9a-f]+|[0-9]+),', button_source
    )}
    expected_adapter = {*range(5, 19), *range(0x105, 0x119),
                        *range(0x1907, 0x190C), 0x190D, 0x190E, 0x1910, 0x1911}
    assert expected_adapter <= binding_ids and expected_adapter <= set(by_code)
    assert table_ids == expected_adapter - {17, 18} | {0xFD22}
    for code in expected_adapter:
        assert int(by_code[code]["action"]["event"], 16) == code
    for code in (0x0003, 0x0006, 0x0014, 0x0015, 0x0104, 0x0116, 0x0118, 0x1904, 0x1905):
        assert by_code[code]["static_only"], hex(code)

    report = (HERE / "RESULT.md").read_text(encoding="utf-8-sig")
    for href in re.findall(r"\]\((\.\./[^)#]+)#L([0-9]+)\)", report):
        path, line = href
        assert 1 <= int(line) <= len((HERE / path).read_bytes().splitlines()), href
    return counts, len(expected_adapter)


def main():
    parser = argparse.ArgumentParser(description=__doc__ or "Verify the DOS strip binding census.")
    parser.add_argument("--assets", type=Path, default=DEFAULT_ASSETS)
    args = parser.parse_args()
    tool = runpy.run_path(str(ROOT / "evidence/canonical/audio-track-owner/shipped_domain.py"))
    parse_records = tool["parse_records"]
    parse_records.__globals__["ASSETS"] = args.assets
    for filename, digest in {
        "HCEGANT.NDX": "077d8aecdad5e816f0828204f7ca500a68b3a4a3288740ac75e73e44eaa8efc4",
        "HCEGANT.DAT": "9c98c0f110e901a2c2db65944e4ebdf6b26392181e9415a34eb7b29617eaa899",
    }.items():
        assert tool["sha"](args.assets / filename) == digest, filename
    _, resources = parse_records("HCEGANT")
    records = {(r["kind"], r["id"]): r["payload"] for r in resources}
    objects = decode_objects(records)
    verify_resource_details(records, objects, tool["lzss"])
    counts, actions = verify_bindings(objects)
    print(f"Verified {sum(counts.values())} objects {dict(counts)}, {actions} active action bindings, resource hashes, object/picture/palette metadata and evidence links.")


if __name__ == "__main__":
    main()
