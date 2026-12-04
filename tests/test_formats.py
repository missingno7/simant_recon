"""Exhaustive shipped-file specification checks plus current canonical C controls.

python -m unittest discover -s tests -p test_formats.py -v
No asset content is committed; generated decoder observations stay under build/.
"""
import hashlib
import importlib.util
import json
import os
from pathlib import Path
import shutil
import struct
import subprocess
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "tools"))
import formats as f


def load(name, path):
    spec = importlib.util.spec_from_file_location(name, ROOT / path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


@unittest.skipUnless((ROOT / "assets/HCEGANT.DAT").is_file(), "ignored shipped assets unavailable")
class ShippedFormats(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.records = {}
        lock = json.loads((ROOT / "layout/oracle.lock.json").read_text())
        for name, pin in lock["inputs"].items():
            raw = (ROOT / "assets" / name).read_bytes()
            if len(raw) != pin["size"] or hashlib.sha256(raw).hexdigest() != pin["sha256"]:
                raise ValueError("shipped identity mismatch: " + name)
        for stem in ("HCEGANT", "SHARED", "SOUND"):
            cls.records[stem] = f.database((ROOT / f"assets/{stem}.NDX").read_bytes(),
                                          (ROOT / f"assets/{stem}.DAT").read_bytes(), stem)

    def test_every_indexed_record_and_every_payload(self):
        old = load("formats_prior_evidence", "evidence/canonical/audio-track-owner/shipped_domain.py")
        total, compressed, deferred, unresolved = 0, 0, 0, []
        for stem, rows in self.records.items():
            count, expected = old.parse_records(stem)
            self.assertEqual(len(rows), count)
            raw = (ROOT / f"assets/{stem}.DAT").read_bytes()
            cursor = 14
            for r in sorted(rows, key=lambda x: x.offset):
                self.assertEqual(14 + r.offset, cursor)
                self.assertEqual(r.header[:6], b"\x78\x56\x34\x12\0\0")
                self.assertEqual(r.header[8:], b"\0\0")
                cursor += 10 + len(r.stored)
            self.assertEqual(len(raw) - cursor, 256)
            for r, e in zip(rows, expected):
                with self.subTest(database=stem, id=r.id, kind=r.kind):
                    self.assertEqual((r.id, r.kind, r.flags, r.offset),
                                     (e["id"], e["kind"], e["flags"], e["offset"]))
                    self.assertEqual(r.payload, e["payload"])
                    value = f.payload(r)
                    if "unresolved" in value:
                        unresolved.append((stem, r.id, r.kind))
                    if r.flags & 1:
                        if r.flags & 4:
                            deferred += 1
                        else:
                            compressed += 1
                    total += 1
        self.assertEqual((total, compressed, deferred), (840, 205, 36))
        self.assertEqual(unresolved, [("SHARED", 1001, 9)] + [("SHARED", i, 11) for i in range(2)])

    def test_poisoned_lzss_tail_is_irrelevant_to_shipped_streams(self):
        for rows in self.records.values():
            for r in rows:
                if not r.flags & 1 or not r.stored:
                    continue
                packed = r.stored
                wanted = int.from_bytes(packed[:2], "little")
                dec = f.LZSS()
                dec.ring[4078:] = b"\xa5" * 18
                dec.start(packed[2:])
                expected = f.lzss(packed[2:], wanted)
                self.assertEqual(dec.read(wanted), expected, (r.database, r.id, r.kind))

    def test_existing_structural_controls(self):
        domains = load("formats_prior_domains", "tools/resource_domains.py")
        for rows in self.records.values():
            for r in rows:
                if r.kind == 0 and r.id < 128:
                    old = domains.window_domain(r.payload)
                    new = f.window(r.payload)
                    self.assertEqual(len(new["objects"]), old["object_count"])
                    for a, b in zip(new["objects"], old["objects"]):
                        for k in ("index", "offset", "size", "group", "type", "flags", "modes"):
                            self.assertEqual(a[k], b[k])
                if r.kind == 6:
                    old = domains.menu_domain(r.payload)
                    new = f.menu(r.payload)
                    self.assertEqual(len(new[0]), old["title_count"])
                    self.assertEqual([len(x) for x in new[1:]], old["item_counts"])
                if r.kind == 20:
                    old = load("formats_smf_evidence", "evidence/canonical/audio-track-owner/shipped_domain.py").parse_smf(r.payload)
                    new = f.midi(r.payload)
                    self.assertEqual((new["format"], new["division"], len(new["tracks"])),
                                     (old["format"], old["division"], old["parsed_chunk_count"]))
                    self.assertEqual([len(t) for t in new["tracks"]], [t["events"] for t in old["tracks"]])

    def test_links_fonts_and_style_extents(self):
        records = {(r.database, r.id, r.kind): r for rows in self.records.values() for r in rows}
        keys = {(r.id, r.kind) for rows in self.records.values() for r in rows}
        missing_pictures, missing_card_targets = set(), set()
        for rows in self.records.values():
            for r in rows:
                if r.kind == 18:
                    self.assertIn((f.payload(r)["midi_id"], 20), keys)
                if r.kind == 20:
                    decoded = f.midi(r.payload)
                    self.assertEqual(decoded["format"], 1)
                    self.assertIn(decoded["division"], (240, 480))
                if r.kind == 21:
                    text = records[("SHARED", r.id, 10)].payload
                    positions = [run["position"] for run in f.style(r.payload)]
                    self.assertEqual(positions, sorted(positions))
                    self.assertTrue(all(p <= len(text) for p in positions))
                if r.kind == 17:
                    for chunk in f.card(r.payload)["chunks"]:
                        if "picture" in chunk:
                            if (chunk["picture"], 2) not in keys:
                                missing_pictures.add(chunk["picture"])
                            for link in chunk["links"]:
                                target = link[-1]
                                if target <= 0:
                                    self.assertIn((-target, 10), keys)
                                elif target != 1 and (target, 17) not in keys:
                                    missing_card_targets.add(target)
                        else:
                            for ident in chunk["frames"]:
                                self.assertIn((ident, 10), keys)
        # Preserve these genuine shipped missing references instead of treating
        # every positive number as evidence of an available resource.
        self.assertEqual(missing_card_targets, {2})
        self.assertEqual(missing_pictures, {151, 162, 430, 169, 211, 212, 163, 570, 165, 171,
                                           166, 161, 164, 860, 167, 168, 875, 877})
        for ident, external in ((2, "FONT1"), (3, "FONT2")):
            embedded = f.font(records[("SHARED", ident, 11)].payload)
            standalone = f.font((ROOT / "assets" / external).read_bytes())
            for key in ("header", "image", "locations", "offset_widths"):
                self.assertEqual(embedded[key], standalone[key])
            self.assertEqual(len(embedded["tail"]), 516)

    def test_fonts_config_and_save_schema(self):
        for i in range(1, 5):
            decoded = f.font((ROOT / f"assets/FONT{i}").read_bytes())
            self.assertEqual(len(decoded["locations"]), 219 if i == 3 else 258)
        self.assertEqual(f.config((ROOT / "assets/SIMANT.CFG").read_bytes())["mode"], 8)
        dumps = f.heap_dump((ROOT / "assets/RALLOC.DMP").read_bytes())
        self.assertTrue(dumps)
        for dump in dumps:
            self.assertTrue(dump["handles"])
            self.assertTrue(dump["locations"])
        # Compare all 307 entries to the existing independently DOS-checked schema.
        from dos.acceptance import save_schema
        self.assertEqual([(i, o, s * c, s, n) for i, o, s, c, n in f.save_layout()], save_schema())
        data = bytes((i * 13 + 19) & 255 for i in range(48386))
        from oracle.decode import save_records
        self.assertEqual({k: v["raw"] for k, v in f.save(data).items()}, save_records(data))

    def test_current_canonical_decoders(self):
        """Byte-for-byte comparison, not hashes of a second Python decoder."""
        cc = os.environ.get("SIMANT_FORMATS_CC", "C:/msys64/mingw64/bin/gcc.exe")
        if not Path(cc).is_file() and not shutil.which(cc):
            self.skipTest("GCC unavailable for current canonical C decoder control")
        sys.path.insert(0, str(ROOT / "portable"))
        from canonical_native_abi import scalar
        from canonical_native_abi.lexical import expand_shared_headers
        out = ROOT / "build/workers/formats/canonical"
        out.mkdir(parents=True, exist_ok=True)
        sources = []
        for path in ("src/resources/database_records.c", "src/sound/sample_voices.c", "src/graphics/font_resources.c"):
            source = (ROOT / path).read_text()
            dest = out / Path(path).name
            dest.write_text("#include <stdint.h>\n" + scalar.convert(expand_shared_headers(source)), encoding="utf-8")
            sources.append(dest)
        exe = out / "canonical-decoders.exe"
        temporary = out / "tmp"
        temporary.mkdir(exist_ok=True)
        environment = dict(os.environ, TMP=str(temporary), TEMP=str(temporary), TMPDIR=str(temporary))
        cmd = [cc, "-std=c11", "-O0", "-fno-builtin", "-ffunction-sections", "-fdata-sections",
               "-Wno-incompatible-pointer-types", "-Wno-int-conversion", "-I", str(ROOT),
               *map(str, sources), str(ROOT / "portable/whole_program/algorithms/lzss.c"),
               str(ROOT / "tests/formats_canonical.c"), "-Wl,--gc-sections", "-o", str(exe)]
        compiled = subprocess.run(cmd, capture_output=True, text=True, timeout=60, env=environment)
        (out / "compile.log").write_text(compiled.stdout + compiled.stderr)
        self.assertEqual(compiled.returncode, 0, compiled.stderr)
        observed = out / "observed.bin"
        ran = subprocess.run([str(exe), str(ROOT / "assets"), str(observed)], capture_output=True, timeout=60)
        self.assertEqual(ran.returncode, 0, ran.stderr)
        wire = observed.read_bytes()
        at = 0
        def take(n):
            nonlocal at
            data = wire[at:at + n]
            at += n
            self.assertEqual(len(data), n)
            return data
        def u16():
            return int.from_bytes(take(2), "little")
        counts = dict(records=0, samples=0, deferred_pictures=0, fonts=0)
        for rows in self.records.values():
            self.assertEqual(u16(), len(rows))
            for r in rows:
                ident = int.from_bytes(take(2), "little", signed=True)
                kind = take(1)[0]
                self.assertEqual((ident, kind), (r.id, r.kind))
                self.assertEqual(take(u16()), r.payload, (r.database, r.id, r.kind))
                counts["records"] += 1
                if kind == 5:
                    self.assertEqual(take(u16()), f.delta_samples(r.payload))
                    counts["samples"] += 1
                if kind == 2 and r.payload[:2] == b"\xff\xff":
                    self.assertEqual(take(u16()), f.lzss(r.payload[4:], int.from_bytes(r.payload[2:4], "little")))
                    counts["deferred_pictures"] += 1
        for i in range(1, 5):
            decoded = f.font((ROOT / f"assets/FONT{i}").read_bytes())
            self.assertEqual(list(struct.unpack("<13h", take(26))), list(decoded["header"].values()))
            self.assertEqual(take(len(decoded["image"])), decoded["image"])
            for key in ("locations", "offset_widths"):
                self.assertEqual(f.words(take(2 * len(decoded[key]))), decoded[key])
            counts["fonts"] += 1
        self.assertEqual(at, len(wire))
        (out / "receipt.json").write_text(json.dumps(dict(passed=True, **counts,
            sources={p: hashlib.sha256((ROOT / p).read_bytes()).hexdigest() for p in
                     ("src/resources/database_records.c", "src/sound/sample_voices.c", "src/graphics/font_resources.c",
                      "portable/whole_program/algorithms/lzss.c", "tests/formats_canonical.c")}), indent=2) + "\n")


class FormatControls(unittest.TestCase):
    def test_tile_plane_and_mask_byte_order(self):
        row = bytes([0x80, 0, 0, 0x80, 0x80, 0, 0, 0x80, 0, 0, 0, 0])
        value = f.tile(row * 16)
        self.assertEqual(value["pixels"][0], 1)
        self.assertEqual(value["pixels"][8], 2)
        self.assertTrue(value["replace"][0])
        self.assertFalse(value["replace"][8])
        self.assertFalse(value["prefix"][0])
        self.assertTrue(value["prefix"][8])

    def test_absent_pattern_consumer_prefix(self):
        self.assertEqual(f.patterns(b"\0\3" + bytes(range(24)), 10000)["inverted"],
                         bytes(range(255, 231, -1)))
        self.assertEqual(f.patterns(b"\0\x80", 10010)["count"], 0)

    def test_tandy_color_key(self):
        raw = struct.pack("<hB5xHH", 3, 4, 3, 1) + bytes([0x2d, 0x4d])
        self.assertEqual(f.picture(raw, display="tandy")["pixels"], [2, None, 4])

    def test_lzss_overlap_and_split_output(self):
        dec = f.LZSS()
        dec.start(bytes([1, 65, 0xee, 0xf1]))  # A, then backref to new A, length four
        self.assertEqual(dec.read(2) + dec.read(3), b"AAAAA")

    def test_malformed_extents_fail(self):
        for call in (lambda: f.lzss(b"", 1), lambda: f.string_list(b"\0\x01\x03a"),
                     lambda: f.card(b"\0\0\0\0PICT"), lambda: f.window(b"\0" * 43),
                     lambda: f.font(b"\0" * 26), lambda: f.style(b"\0\1"),
                     lambda: f.save(b"\0" * 48385), lambda: f.config(b"Display Mode:  V\r\nSound Mode: 6")):
            with self.assertRaises(ValueError):
                call()


if __name__ == "__main__":
    unittest.main()
