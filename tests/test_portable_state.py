"""Synthetic negative controls for the portable projection. No game bytes."""
import json
from pathlib import Path
import struct
import sys
import unittest

from jsonschema import Draft202012Validator

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from oracle import portable_state as state
from evidence.semantic.state import transfer, verify


class PortableState(unittest.TestCase):
    def test_save_omission_checks_overlapping_storage_under_other_names(self):
        registry = {"objects": [{"absent_from_save": ["tail"]}]}
        rows = [dict(id="tail", image_relative=32, length=160)]
        verify.check_absences(registry, rows, [("prefix", 0, 32)])
        with self.assertRaisesRegex(ValueError, "SaveRec overlaps tail"):
            verify.check_absences(registry, rows, [("prefix", 0, 33)])
        with self.assertRaisesRegex(ValueError, "Unknown unsaved global"):
            verify.check_absences(registry, [], [])

    def test_registry_rejects_duplicate_and_unknown_classes_and_stale_citations(self):
        registry = json.loads(state.REGISTRY.read_text())
        registry["objects"][0]["reads"][0][1] += 1
        with self.assertRaisesRegex(ValueError, "Stale"):
            verify.contracts(registry)
        with self.assertRaisesRegex(ValueError, "Duplicate"):
            state.by_class({"input": ["a"], "machine": ["a"]})
        registry["override"] = {}
        registry["objects"] = []
        with self.assertRaisesRegex(ValueError, "Unclassified"):
            state.classify([], [{"id": "future:storage"}], registry)

    def test_phase_preserves_transition_order_and_refuses_active_scopes(self):
        guard = ('ideal-phase-1 75 75 5 0.000075 9 0 42 0 0 0 0 0 0 0 0 '
                 '1 8 94 "held key" due 2 80 7 80 4 delivery 1 5 admitted 2 1 0 '
                 'occurrences 1 paused 0 1 windows 1 256 pause 1 load 0')
        clock, commands = state.phase(guard)
        self.assertEqual(clock, dict(elapsed_ns=75, quantum_ns=5, video_written=0, video_write_ns=42))
        self.assertEqual([x["transition"] for x in commands["due"]], [7, 4])
        self.assertEqual(commands["repeat"]["name"], "held key")
        self.assertEqual(commands["delivery"], [5])
        for bad in (None, guard[:-1], guard + " extra", guard[:-1] + "1",
                    guard.replace("75 75", "75 76"), guard.replace("42 0", "42 1")):
            with self.assertRaises(ValueError):
                state.phase(bad)

    def test_guest_keyboard_clock_is_separate_from_pending_keys(self):
        frame = object.__new__(state.Frame)
        frame.fields = {"timer_wait_countdown_units": {"address": 4}, "runtime:software_tick": {"address": 16}}
        frame.memory = bytearray(32)
        struct.pack_into("<HBB", frame.memory, 12, 28, 1, 0)
        frame.memory[24:26] = bytes([0x81, 2])
        keys, clock = frame.input_phase()
        self.assertEqual(keys, dict(enabled=1, shift=0x81, previous_shift=2))
        self.assertEqual(clock, dict(repeat_phase=28, counting=0))
        frame.memory[23] = 1
        with self.assertRaisesRegex(ValueError, "Active guest input"):
            frame.input_phase()

    def test_mixer_selection_survives_slow_service_and_relocation(self):
        def clock(base, active):
            frame = object.__new__(state.Frame)
            frame.base = base
            frame.manifest = {"root:1B73": dict(claims=[]), "root:28BC": dict(claims=[
                dict(name="snd_timer_mix_two_channels", seg=3, off=0),
                dict(name="snd_slow_timer_interrupt", seg=4, off=0)])}
            frame.memory = bytearray(64)
            struct.pack_into("<HH", frame.memory, 32, 0, base//16 + active)
            words = {0x74bc: (0, base//16 + 3), 0x6b3e: (7, 16), 0x74a5: (306, 19, 214, 3424)}
            frame.private = lambda key, offset, length: struct.pack(f"<{length//2}H", *words[offset])
            return frame.audio_phase()
        slow = clock(0, 4)
        self.assertEqual(slow, clock(48, 4))
        self.assertEqual((slow["active"], slow["mixer"]), ("sequencer", "mix2"))
        self.assertEqual(clock(48, 3)["active"], "mix2")
        with self.assertRaisesRegex(ValueError, "Unknown sound"):
            clock(48, 5)

    def test_transfer_requires_matching_phase_and_objects_before_writing(self):
        frame = dict(machine=dict(external_guard="same"), step=1, identity={})
        with self.assertRaisesRegex(ValueError, "phase differs"):
            transfer.intervention((frame, {}), (dict(frame, machine=dict(external_guard="other")), {}), None)
        first = dict(input={}, presentation=dict(windows=[1, 2]))
        second = dict(input={}, presentation=dict(windows=[2, 1]))
        with self.assertRaisesRegex(ValueError, "presentation.windows"):
            transfer.intervention((frame, first), (frame, second), None)

    def test_ring_wrap_ignores_padding_and_segment(self):
        def event(code):
            return struct.pack("<8H", 0xfedc, 1, 65535, 2, 4, 5, code, 0xabcd)
        values = dict(input_event_ring_state=struct.pack("<3H", 2, 1, 2),
                      input_event_ring_modulus=b"\x03\x00", input_queue=event(9)+event(1)+event(8))
        rows = state.queue(values)
        self.assertEqual([x["code"] for x in rows], [8, 9])
        self.assertEqual(set(rows[0]), {"code", "modifiers", "shift", "tick_low", "x", "y"})
        values["input_event_ring_state"] = struct.pack("<3H", 2, 2, 2)
        with self.assertRaises(ValueError):
            state.queue(values)
        keyboard = bytearray(39)
        struct.pack_into("<HH", keyboard, 3, 60, 32)
        struct.pack_into("<H", keyboard, 37, 17)
        struct.pack_into("<H", keyboard, 7, 21)
        self.assertEqual(state.keyboard(keyboard)["keys"], [17, 21])

    def test_packed_control_and_encoded_reference(self):
        frame = object.__new__(state.Frame)
        frame.table, frame.limit = 16, 20
        frame.memory = bytearray(128)
        frame.memory[16:20] = struct.pack("<HH", 0, 4)
        frame.blocks = {64: dict(requested_bytes=5, paragraphs=3)}
        frame.memory[64:69] = b"read\0"
        text = bytearray(51)
        text[33] = 18
        text[46:49] = b"%s\0"
        self.assertIsNone(frame.control(text)["text"])
        text[42:46] = struct.pack("<HH", 0, 0xf0f)
        control = frame.control(text)
        self.assertEqual((control["format"], control["text"]), ("%s", "read"))
        text[42:46] = struct.pack("<HH", 0, 1)
        self.assertEqual(frame.control(text), control)
        text[42:46] = struct.pack("<HH", 1, 0xf0f)
        with self.assertRaises(ValueError):
            frame.control(text)
        text[33] = 13
        text[40:44] = struct.pack("<HH", 23, 24)
        bitmap = frame.control(text[:44])
        self.assertEqual((bitmap["parameter"], bitmap["alternate"]), (23, 24))
        self.assertNotIn("text", bitmap)

    def test_equal_message_text_preserves_identity(self):
        frame = object.__new__(state.Frame)
        frame.memory = bytearray(96)
        frame.blocks = {32: dict(requested_bytes=12)}
        frame.values = dict(WindPromptStrs=bytes(4), AdviceStrs=struct.pack("<HH", 0, 2))
        first, second = struct.pack("<HH", 0, 4), struct.pack("<HH", 0, 5)
        frame.memory[32:40] = first + second
        frame.memory[64:69] = frame.memory[80:85] = b"same\0"
        self.assertIsNone(frame.message(bytes(4)))
        self.assertEqual(frame.message(first), dict(source="AdviceStrs", index=0))
        self.assertEqual(frame.message(second), dict(source="AdviceStrs", index=1))
        frame.memory[40] = 1
        with self.assertRaisesRegex(ValueError, "Unterminated"):
            frame.message(second)

    def test_sprite_roles_do_not_depend_on_dos_ids_or_bitmap_slots(self):
        def projection(key):
            frame = object.__new__(state.Frame)
            frame.values = dict(yardAnimHandle=b"set", casteAnimHandle=None, modeAnimHandle=None,
                                yard_rain_anim_indices=b"\xff"*30, yard_red_swarm_anim_indices=b"\xff"*34,
                                yard_black_swarm_anim_indices=b"\xff"*34)
            frame.values["logical:yard_animation_ids"] = struct.pack("<h", key) + b"\xff"*10 + bytes([key])*8 + b"\xff"*4
            row = bytearray(46)
            struct.pack_into("<h", row, 32, key)
            struct.pack_into("<H", row, 40, 1000)
            frame.block = {b"set": struct.pack("<H4sHH", 1, b"rows", 4, key+1), b"rows": row}.get
            return frame.animations()
        first = projection(1)
        self.assertEqual(first["yard"][0]["roles"], ["human"])
        self.assertEqual(first, projection(42))

    def test_schema_refuses_storage_and_unbounded_resume(self):
        schema = json.loads(state.SCHEMA.read_text())
        validator = Draft202012Validator(schema["$defs"]["values"])
        for name in ("address", "win_handles", "machine:ralloc_arena", "heap", "data_segment"):
            self.assertFalse(validator.is_valid({name: "0000"}), name)
        self.assertTrue(validator.is_valid({"DdPtr": "0001"}))
        self.assertFalse(schema["properties"]["resumable"]["const"])


if __name__ == "__main__":
    unittest.main()
