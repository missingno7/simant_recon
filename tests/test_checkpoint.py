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

    @unittest.skipUnless((ROOT / "build/current/semantic/program.json").exists(), "Generate semantic graph first")
    def test_inventory_covers_graph_and_retains_allocation_views_and_unknowns(self):
        graph, rows = checkpoint.inventory()
        self.assertEqual({row["id"] for row in rows}, {row["name"] for row in graph["data"]})
        by_name = {row["id"]: row for row in rows}
        # The inclusive load reconstruction reads these extra unsaved slots.
        self.assertEqual(by_name["AlistX"]["length"], 1001)
        self.assertEqual(by_name["BlistT"]["length"], 501)
        self.assertEqual(by_name["LifeA"]["length"], 8192)
        self.assertTrue(any(row["length"] is None for row in rows))
        self.assertTrue(all("classification_status" in row for row in rows))


if __name__ == "__main__":
    unittest.main()
