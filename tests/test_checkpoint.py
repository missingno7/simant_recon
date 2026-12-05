"""Checkpoint safety/coverage controls, independent of the live DOS experiment."""
import json
from pathlib import Path
import struct
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from oracle import checkpoint


def document():
    fields = [dict(id=f"save:{i}", address=100 + i, bytes=1, hex="01",
                   group="historical_save", basis="synthetic control",
                   save_coverage=[dict(record=str(i), offset=0, bytes=1)]) for i in range(307)]
    fields += [dict(id=name, address=500, bytes=2, hex="abcd", group="simulation",
                    basis="synthetic alias", save_coverage=[]) for name in ("state", "alias")]
    return dict(schema=checkpoint.SCHEMA, boundary="DoAntSim:before-retf", step=4,
                completeness=dict(status="incomplete", resumable=False, blockers=["synthetic"]),
                identity=dict(oracle_sha256="0" * 64, load_base=0, clock_contract="ideal-v1"),
                provenance={**{key: "0" * 64 for key in (
                    "capture_receipt_sha256", "memory_sha256", "graph_sha256", "declarations_sha256",
                    "program_sha256", "command_stream_sha256")}, "verified_object_fixups": False},
                fields=fields, inventory=[], machine=dict(boundary_registers=None, main_stack=None))


def payload_bytes(raw):
    assert raw[:4] == b"SCP1"
    count, = struct.unpack_from("<I", raw, 4)
    offset = 8
    result = {}
    for _ in range(count):
        address, size = struct.unpack_from("<II", raw, offset)
        offset += 8
        result.update(enumerate(raw[offset:offset + size], address))
        offset += size
    assert offset == len(raw)
    return result


class CheckpointTests(unittest.TestCase):
    def test_omission_removes_all_alias_writes_and_leaves_recipient_unchanged(self):
        full = payload_bytes(checkpoint.restore_payload(document()))
        omitted = payload_bytes(checkpoint.restore_payload(document(), omit=["state"]))
        self.assertEqual(full[500], 0xab)
        self.assertEqual(full[501], 0xcd)
        self.assertNotIn(500, omitted)
        self.assertNotIn(501, omitted)
        self.assertEqual({at: value for at, value in full.items() if at < 500}, omitted)
        recipient = bytearray(b"\xff" * 600)
        for at, value in omitted.items():
            recipient[at] = value
        self.assertEqual(recipient[500:502], b"\xff\xff")

    def test_rejects_conflicting_aliases_lengths_unknown_omissions_and_saved_fields(self):
        bad = document()
        bad["fields"][-1]["hex"] = "ffff"
        with self.assertRaisesRegex(ValueError, "disagree"):
            checkpoint.restore_payload(bad)
        bad = document()
        bad["fields"][-1]["bytes"] = 3
        with self.assertRaisesRegex(ValueError, "extent"):
            checkpoint.restore_payload(bad)
        with self.assertRaisesRegex(ValueError, "unknown omission"):
            checkpoint.restore_payload(document(), omit=["absent"])
        with self.assertRaisesRegex(ValueError, "non-SaveRec"):
            checkpoint.restore_payload(document(), omit=["save:0"])

    def test_schema_refuses_a_resumption_claim(self):
        from jsonschema import Draft202012Validator, ValidationError
        schema = json.loads((ROOT / "oracle/schema/checkpoint-v1.json").read_text())
        Draft202012Validator.check_schema(schema)
        validator = Draft202012Validator(schema)
        validator.validate(document())
        bad = document()
        bad["completeness"]["resumable"] = True
        with self.assertRaises(ValidationError):
            validator.validate(bad)

    def test_far_master_pointer_subtraction_wraps_before_linearization(self):
        # Actual Full Game table encoding: 5E23:0000, 300 four-byte slots.
        pointer = struct.pack("<HH", 0, 0x5e23)
        self.assertEqual(checkpoint.far_subtract(pointer, 1200), 0x6dd80)
        self.assertEqual(checkpoint.far_address(pointer) - 1200, 0x5dd80)

    def test_heap_rejects_zero_extents_overlapping_free_lists_and_missing_entries(self):
        memory = bytearray(0x1000)
        # Three paragraph-aligned blocks; free/allocated/free.
        def header(at, paras, kind, next_seg=0, previous_seg=0):
            struct.pack_into("<H", memory, at+6, paras)
            memory[at+8] = kind
            struct.pack_into("<HH", memory, at+14, next_seg, previous_seg)
        header(0x100, 4, 0x80, 0x18)
        header(0x140, 4, 1)
        header(0x180, 4, 0x80, 0, 0x10)
        self.assertEqual(len(checkpoint.walk_heap(memory, 0x100, 0x1c0, 0x100)), 3)
        header(0x140, 0, 1)
        with self.assertRaisesRegex(ValueError, "physical block"):
            checkpoint.walk_heap(memory, 0x100, 0x1c0, 0x100)
        header(0x140, 4, 1)
        header(0x100, 4, 0x80, 0x12)
        with self.assertRaisesRegex(ValueError, "free list"):
            checkpoint.walk_heap(memory, 0x100, 0x1c0, 0x100)
        header(0x100, 4, 0x80)
        with self.assertRaisesRegex(ValueError, "every physical free block"):
            checkpoint.walk_heap(memory, 0x100, 0x1c0, 0x100)

    def test_phase_guard_is_serialized_separately_from_guest_writes(self):
        doc = document()
        doc['machine']['external_guard'] = 'ideal-phase-1 1000000 1000000 due 0'
        raw = checkpoint.restore_payload(doc)
        self.assertEqual(raw[:4], b'SCP2')
        self.assertTrue(raw.endswith(doc['machine']['external_guard'].encode('ascii')))
        doc['machine']['external_guard'] = None
        self.assertEqual(checkpoint.restore_payload(doc)[:4], b'SCP1')

    def test_device_bytes_require_a_phase_and_their_own_digest(self):
        doc = document()
        data = b'synthetic component control'
        doc['machine']['devices'] = dict(schema='dosbox-x-ideal-components-v1',
                                        hex=data.hex(),sha256=checkpoint.sha(data),observer_sha256='0'*64)
        with self.assertRaisesRegex(ValueError, 'phase contract'):
            checkpoint.restore_payload(doc)
        doc['machine']['external_guard'] = 'ideal-phase-1 synthetic'
        payload = checkpoint.restore_payload(doc)
        self.assertEqual(payload[:4], b'SCP3')
        self.assertTrue(payload.endswith(data))
        doc['machine']['devices']['sha256'] = '0'*64
        with self.assertRaisesRegex(ValueError, 'digest'):
            checkpoint.restore_payload(doc)

    def test_coverage_is_physical_and_preserves_partial_cross_owner_save_spans(self):
        spans = [("options", 104, 12), ("other", 130, 4)]
        self.assertEqual(checkpoint.save_coverage(100, 8, spans),
                         [dict(record="options", offset=4, bytes=4)])
        self.assertEqual(checkpoint.save_coverage(106, 2, spans),
                         [dict(record="options", offset=0, bytes=2)])
        self.assertEqual(checkpoint.save_coverage(116, 10, spans), [])
        partial = dict(id="array", address=100, bytes=3, hex="aabbcc", group="simulation",
                       basis="synthetic", save_coverage=[dict(record="array", offset=0, bytes=2)])
        self.assertEqual(list(checkpoint.unsaved_fragments([partial])), [dict(
            id="unsaved:array:2+1", address=102, bytes=1, hex="cc", group="simulation",
            basis="physical non-SaveRec portion of array", save_coverage=[])])

    @unittest.skipUnless((ROOT / "assets/SIMANT.EXE").exists(), "requires the pinned DOS oracle")
    def test_inventory_covers_graph_and_retains_allocation_views_and_unknowns(self):
        # Build the graph from the current registries; a cached build/current copy can be stale.
        import importlib, json, sys, tempfile
        sys.path.insert(0, str(ROOT / "tools"))
        semantic = importlib.import_module("semantic")
        program, _ = semantic.build()
        with tempfile.TemporaryDirectory() as tmp:
            graph_path = Path(tmp) / "program.json"
            graph_path.write_text(json.dumps(program), encoding="utf-8")
            graph, rows = checkpoint.inventory(graph_path=graph_path)
        self.assertEqual({row["id"] for row in rows}, {row["name"] for row in graph["data"]})
        by_name = {row["id"]: row for row in rows}
        # The inclusive load reconstruction reads these extra unsaved slots.
        self.assertEqual(by_name["AlistX"]["length"], 1001)
        self.assertEqual(by_name["BlistT"]["length"], 501)
        self.assertEqual(by_name["LifeA"]["length"], 8192)
        # These were unbound despite an existing compiler receipt or an
        # address-checked storage view. Never expand them to a neighbour gap.
        for name, length in (('AltHistGraphs', 40), ('game_speed_delay_table', 12),
                             ('input_event_buffer_offset', 2), ('gfx_set_and_hook', 4),
                             ('simulation_lfsr_state', 2), ('midi_track_offsets', 36),
                             ('snd_effect_note_table', 448), ('snd_driver_init_table', 36)):
            self.assertEqual(by_name[name]['length'], length, name)
        # The Slot access stride is twenty, but the alias begins at owner+2.
        # Four full Slots would include the following output-vector word.
        self.assertEqual(by_name['snd_sample_channel_records']['length'], 80)
        self.assertEqual(by_name['snd_sample_voice_status_views']['length'], 78)
        self.assertEqual(by_name['snd_opl_volume_curve']['length'], 255)
        self.assertEqual(by_name['glyph_edge_masks']['length'], 8)
        self.assertEqual(by_name['gfx_planar_fill_patterns']['length'], 247)
        self.assertEqual(by_name['_ctype']['length'], 257)
        self.assertEqual(by_name['_psp']['length'], 2)
        self.assertEqual(by_name['sys_errlist']['length'], 152)
        self.assertFalse(any(row["length"] is None for row in rows))
        self.assertTrue(any(row['group'] == 'unresolved' for row in rows))
        self.assertTrue(all("classification_status" in row for row in rows))
        from jsonschema import Draft202012Validator
        schema = json.loads((ROOT / 'oracle/schema/checkpoint-v1.json').read_text())
        candidate = document()
        candidate['inventory'] = rows
        Draft202012Validator(schema).validate(candidate)


if __name__ == "__main__":
    unittest.main()
