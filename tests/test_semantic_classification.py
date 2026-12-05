"""Semantic inventory coverage and DOS-backed boundary observations."""
from pathlib import Path
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
import semantic


class ClassificationValidation(unittest.TestCase):
    def test_module_evidence_and_dependency_inference_are_not_reviews(self):
        rows = {basis: dict(semantic.classification('core_simulation', 'observed state', 'review'),
                            classification_basis=basis)
                for basis in ('module_summary', 'storage_contract_summary', 'function_dependencies',
                              'reviewed_override', 'runtime_member', 'function_behaviour')}
        rows['unknown'] = dict(semantic.classification('unknown', 'no consumer', 'review'),
                               classification_basis='reviewed_override')
        semantic.record_review_status(rows)
        self.assertEqual(semantic.review_counts(list(rows.values())),
                         {'unknown': 1, 'provisional': 3, 'reviewed': 3})
        for basis in ('module_summary', 'storage_contract_summary', 'function_dependencies'):
            self.assertEqual(rows[basis]['category_status'], 'provisional')

    def test_stale_review_rejected_and_resolved_question_removed(self):
        row = dict(unknown_resolution='old question')
        override = dict(category='dos_platform', reason='observed exit hook', evidence=['review'])
        semantic.apply_overrides({'hook': row}, {'hook': override})
        self.assertNotIn('unknown_resolution', row)
        override['review_source'] = {'path': 'tools/semantic.py', 'sha256': '0' * 64}
        with self.assertRaisesRegex(ValueError, 'stale classification review'):
            semantic.apply_overrides({'hook': row}, {'hook': override})

    def test_callback_initializer_and_nested_parameter_forwarding(self):
        raw = '''
void target(int a, int kind) { }
void other(int a, int kind) { }
void (*slot)(int a, int kind) = other;
void (*table[])(int a, int kind) = { target, other };
void install(void (*hook)(int a, int kind)) { slot = hook; }
void setup(void) { install(&target); }
void dispatch(void) { slot(1, 2); table[1](1, 2); }
void shadow(void) { void (*slot)(int a, int kind); slot(1, 2); }
'''
        src = semantic.csrc.Source(raw)
        names = {name: name for name in ('target', 'other', 'install', 'setup', 'dispatch', 'shadow')}
        bodies = {key: src.function(key) for key in names}
        graph = semantic.Graph()
        semantic.scan_callbacks(graph, [('fixture.c', src, bodies)], {}, {}, names,
                                {'slot': 'slot', 'table': 'table'},
                                {'gfx_set_attributes_hook': {'seg': 1, 'off': 0}})
        self.assertIn(('dispatch', 'target', 'callback'), graph.edges)
        self.assertIn(('dispatch', 'other', 'callback'), graph.edges)
        self.assertFalse(any(a in {'setup', 'shadow'} for a, _, _ in graph.edges))
        self.assertTrue(all('callback_binding' in proof and 'callback_invocation' in proof
                            for proof in graph.edges.values()))

    def test_rejects_missing_classification_and_stale_review(self):
        with self.assertRaisesRegex(ValueError, "unclassified function root:0000:0000"):
            semantic.validate_classifications({"root:0000:0000": {"category": "pure_presentation"}})
        with self.assertRaisesRegex(ValueError, "unclassified data object missing"):
            semantic.validate_classifications({"missing": {}}, data=True)
        with self.assertRaisesRegex(ValueError, "override names an absent entry"):
            semantic.apply_overrides({}, {"stale": {"category": "unknown"}})

    def test_explicit_unknown_needs_a_resolution_question(self):
        row = semantic.classification("unknown", "roles disagree", "review")
        with self.assertRaisesRegex(ValueError, "unknown entry lacks a way to resolve it"):
            semantic.validate_classifications({"unresolved": row})
        row["unknown_resolution"] = "Find a caller that consumes the return value."
        semantic.validate_classifications({"unresolved": row})


class SemanticProgram(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        if not (ROOT / "assets/SIMANT.EXE").exists():
            raise unittest.SkipTest("requires the pinned DOS oracle")
        cls.program, cls.boundaries = semantic.build()
        cls.functions = {row["name"]: row for row in cls.program["functions"]}
        cls.data = {row["id"]: row for row in cls.program["data"]}
        cls.edges = {(edge["source"], edge["target"], edge["kind"]): edge
                     for edge in cls.program["edges"]}

    def test_inventories_and_boundary_projection_cover_the_registries(self):
        function_ids = {row["id"] for row in self.program["functions"]}
        expected = {semantic.address(row) for row in semantic.functions.table()["functions"]}
        self.assertEqual(function_ids, expected)
        self.assertEqual(len(function_ids), len(self.program["functions"]))
        aliases = self.program["data_aliases"]
        self.assertEqual(set(self.data) | set(aliases), set(semantic.symbols.load()["data"]))
        self.assertTrue(set(aliases.values()) <= set(self.data))
        self.assertTrue(set(self.data).isdisjoint(aliases))
        for (start, end, kind) in self.edges:
            self.assertIn(start, function_ids)
            self.assertIn(end, function_ids if kind in semantic.CODE_EDGES else self.data)
        for boundary in self.boundaries["edges"]:
            self.assertNotEqual(boundary["source_category"], boundary["target_category"])
            self.assertEqual(boundary["count"], len(boundary["dependencies"]))
            self.assertEqual(boundary["functions"], sorted({a for a, _ in boundary["dependencies"]}))
            for start, end in boundary["dependencies"]:
                self.assertIn((start, end, boundary["kind"]), self.edges)

    def test_rain_advances_rng_and_swarm_writes_are_serialized(self):
        rain = self.functions["DrawRain"]
        rand = self.functions["SRand1"]
        self.assertEqual(rain["category"], "presentation_with_sim_effects")
        call = self.edges[rain["id"], rand["id"], "call"]
        self.assertIn("dos_relocation", call["evidence"])
        self.assertEqual(len(call["evidence"]["source"]), 2)
        self.assertEqual(rain["rng"]["streams"]["lfsr"], [rain["id"], rand["id"]])
        swarm = self.functions["DrawSwarm"]
        self.assertEqual(swarm["disposition"], "extract_side_effects")
        self.assertIn("SwarmXB", swarm["simulation_access"]["saved_writes"])
        self.assertIn("source", self.edges[swarm["id"], "SwarmXB", "write"]["evidence"])
        load, save = (self.functions[name]["id"] for name in ("LoadGame", "SaveGame"))
        record = self.data["SwarmXB"]["save_records"][0]["index"]
        self.assertIn(record, self.edges[load, "SwarmXB", "write"]["evidence"]["save_record"])
        self.assertIn(record, self.edges[save, "SwarmXB", "read"]["evidence"]["save_record"])

    def test_reads_commands_and_animation_are_classified_by_behaviour(self):
        tile = self.functions["DoCalcTile"]
        self.assertEqual(tile["category"], "pure_presentation")
        self.assertIn("MapA", tile["simulation_access"]["reads"])
        self.assertNotIn((tile["id"], "MapA", "write"), self.edges)
        self.assertNotIn("rng", self.functions["DrawBalloons"])
        self.assertEqual(self.functions["SubtractFood"]["category"], "player_control")
        self.assertEqual(self.functions["TryAntTheme"]["category"], "audio_logic")
        self.assertEqual(self.functions["AnimYellowInsane"]["category"], "presentation_with_sim_effects")

    def test_review_coverage_counts_and_mixed_module_boundaries(self):
        for group in ('functions', 'data'):
            rows = self.program[group]
            self.assertEqual(self.program['review_counts'][group], semantic.review_counts(rows))
            self.assertEqual(sum(self.program['review_counts'][group].values()), len(rows))
            for row in rows:
                self.assertIn(row['category_status'], {'unknown', 'provisional', 'reviewed'})
                self.assertEqual(row['category_status'] == 'unknown', row['category'] == 'unknown')
                self.assertNotIn(row['classification_basis'], {'module_summary', 'storage_contract_summary'})
        for name, category in [('DoAntSim', 'core_simulation'), ('PlaceDrop', 'core_simulation'),
                               ('InitTriVars', 'pure_presentation'), ('ProcCasteEvent', 'player_control'),
                               ('timer_start_countdown', 'dos_platform'), ('app_exit_hook_noop', 'game_orchestration')]:
            self.assertEqual(self.functions[name]['category'], category)
            self.assertEqual(self.functions[name]['category_status'], 'reviewed')
        self.assertEqual(self.data['TERRAINset']['category'], 'core_simulation')
        self.assertEqual(self.data['IdealCaste']['category'], 'colony_management')
        self.assertIn('049E', self.data['fd_3D57_049E']['unknown_resolution'])
        for name in ('ShowPercentCaste', 'ShowPercentMode', 'casteButtonState', 'modeButtonState'):
            self.assertEqual(self.data[name]['category'], 'persistence')
            readers = {self.functions['SaveGame']['id']}
            self.assertEqual({edge['source'] for edge in self.program['edges']
                              if edge['kind'] == 'read' and edge['target'] == name}, readers)

    def test_callbacks_have_registration_and_invocation_witnesses(self):
        for caller, target in [('win_DrawWindow', 'win_DrawEditWindow'),
                               ('win_Close', 'app_before_window_close'),
                               ('win_track_move', 'app_window_layout_changed'),
                               ('DBRecall', 'snd_expand_sample_resource'),
                               ('snd_initialize_device_channels', 'snd_init_midi_channels'),
                               ('snd_start_instrument_note', 'snd_start_sample_note'),
                               ('GRectFill', 'gfx_planar_gboxfill')]:
            edge = self.edges[self.functions[caller]['id'], self.functions[target]['id'], 'callback']
            self.assertTrue(edge['evidence']['callback_binding'])
            self.assertTrue(edge['evidence']['callback_invocation'])
        window = self.functions['win_DrawWindow']
        self.assertIn('callback_rng', window)
        self.assertTrue(any(gap['function'] == window['id'] and gap['reason'] == 'computed source call'
                            for gap in self.program['unresolved_dependencies']))
        # A union over draw slots is not a proven feasible RNG path for each
        # invocation/window id. Keep that uncertainty out of category review.
        self.assertEqual(window['category'], 'historical_ui_window')

    def test_data_roles_distinguish_rng_admission_commands_and_pixel_outputs(self):
        # Speech deadlines and retained candidates decide whether/when the
        # shared S stream is consumed; text/bitmap outputs are selected later.
        coupled = ('BFightBalloonTicks', 'RFightBalloonTicks', 'EggBalloonTicks',
                   'QueenBalloonTicks', 'RestBalloonTicks', 'SpidBalloonTicks',
                   'LastSMode', 'CurEggPlane', 'CurFightPnt', 'LastRestPnt',
                   'FightBalloonCnt', 'edit_view_columns_tiles', 'edit_view_rows_tiles',
                   'tileWidth', 'tileHeight', 'spider_redraw_tile_left')
        output = ('WantBFightBalloon', 'WantSpiderBalloon', 'BFightBalloonIndex',
                  'spider_message_variant', 'CurBalloonMsgs', 'BodX', 'PxT',
                  'spider_redraw_tile_top', 'yard_rain_anim_indices',
                  'yard_black_swarm_anim_indices', 'yard_red_swarm_anim_indices')
        for names, category in ((coupled, 'presentation_with_sim_effects'),
                                (output, 'pure_presentation')):
            for name in names:
                with self.subTest(name=name):
                    self.assertEqual(self.data[name]['category'], category)
                    self.assertEqual(self.data[name]['category_status'], 'reviewed')
                    self.assertNotIn('save_records', self.data[name])
        # These values participate in command interpretation despite being
        # written by geometry/drawing helpers. Writer category is insufficient.
        for name in ('mapXsize', 'mapYsize', 'multiplier', 'miniMapRect',
                     'minimap_x_scale', 'minimap_y_scale', 'map_viewport_rect',
                     'triHeight', 'triWidth', 'triWidthL', 'casteVerts', 'modeVerts'):
            with self.subTest(name=name):
                self.assertEqual(self.data[name]['category'], 'player_control')
        for name in ('gfx_draw_line_raw_hook', 'gfx_set_copy_hook',
                     'map_narrow_row_converter', 'edit_tile_renderer_kind',
                     'opl_operator_register_offsets', 'snd_sb_dsp_write_port'):
            with self.subTest(name=name):
                self.assertEqual(self.data[name]['category'], 'hardware_specific')
        self.assertEqual(self.data['midi_service_countdown']['category'], 'audio_logic')
        self.assertEqual(self.data['gfx_screen_clip_bottom']['category'], 'historical_ui_window')


if __name__ == "__main__":
    unittest.main()
