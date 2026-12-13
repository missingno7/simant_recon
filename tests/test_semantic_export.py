"""Coverage and reference validation for the generated reimplementation export."""
import json
from pathlib import Path
import subprocess
import sys
import unittest
from copy import deepcopy

ROOT = Path(__file__).resolve().parents[1]
TOOLS = ROOT / "tools"
sys.path.insert(0, str(TOOLS))

import declaration_behaviour as views
import modules
import semantic
import symbols
import export
from jsonschema import Draft202012Validator


class AudioEvidence(unittest.TestCase):
    def test_audio_model(self):
        verifier = ROOT / "evidence/semantic/audio/verify.py"
        extra = ["--original"] if (ROOT / "assets/SIMANT.EXE").exists() else []
        result = subprocess.run([sys.executable, str(verifier), "--negative-controls", *extra],
                                cwd=ROOT, capture_output=True, text=True, timeout=600)
        self.assertEqual(result.returncode, 0, result.stdout[-3000:] + result.stderr[-3000:])


class SemanticExport(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        if not (ROOT / "assets/SIMANT.EXE").exists():
            raise unittest.SkipTest("requires the pinned DOS oracle to build the semantic graph")
        run = subprocess.run(
            [sys.executable, str(TOOLS / "export.py"), "--no-verify-fixups"],
            cwd=ROOT, text=True, capture_output=True,
        )
        if run.returncode:
            raise AssertionError(f"semantic export failed:\n{run.stdout}\n{run.stderr}")
        cls.output = ROOT / "build/current/semantic/export"
        cls.index = json.loads((cls.output / "index.json").read_text(encoding="utf-8"))
        cls.topics = {
            row["name"]: json.loads((cls.output / row["file"]).read_text(encoding="utf-8"))
            for row in cls.index["topics"]
        }
        cls.schema = json.loads((ROOT / "evidence/semantic/export-schema.json").read_text(encoding="utf-8"))
        program = semantic.read_json(ROOT / "src/program.json")
        manifest = modules.load_manifest()
        syms = symbols.load()
        rows, _, _, data, aliases, _ = semantic.registry(program, manifest, syms, file_objects=True)
        cls.expected_functions = set(rows)
        cls.expected_globals = set(data)
        cls.expected_aliases = set(aliases)

    def test_schema_validates_index_and_all_topic_files(self):
        Draft202012Validator.check_schema(self.schema)
        package = {"index": self.index, "topics": self.topics}
        errors = sorted(Draft202012Validator(self.schema).iter_errors(package),
                        key=lambda e: list(map(str, e.absolute_path)))
        self.assertEqual(errors, [], "\n".join(error.message for error in errors[:20]))
        for item in self.index["topics"]:
            document = self.topics[item["name"]]
            topic = item["name"]
            if topic == "presentation-effects":
                actual_rows = (len(document["execution_model"]["effects"])
                               + len(document["cross_version_registry"]["effects"]))
            elif topic == "types":
                actual_rows = sum(len(document[key]) for key in
                                  ("typedefs", "records", "record_groups", "unresolved_records"))
            elif topic == "globals":
                actual_rows = len(document["globals"]) + len(document["aliases"])
            elif topic == "rng-consumers":
                actual_rows = len(document["consumers"])
            elif topic == "state-machines":
                actual_rows = len(document["machines"])
            elif topic == "constants":
                actual_rows = len(document["constants"])
            elif topic == "functions":
                actual_rows = len(document["functions"])
            elif topic == "save-records":
                actual_rows = len(document["records"])
            elif topic == "resources":
                actual_rows = len(document["resource_kinds"])
            elif topic == "coverage":
                actual_rows = len(document["rows"])
            elif topic == "commands":
                actual_rows = len(document["commands"])
            elif topic == "content":
                actual_rows = len(document["items"])
            elif topic == "audio":
                actual_rows = len(document["requests"])
            else:
                actual_rows = len(document["artifacts"]) + len(document["edge_cases"])
            self.assertEqual(item["row_count"], actual_rows, item["name"])

    def test_edge_cases_are_cited_registry_projections(self):
        edges = self.topics["contracts"]["edge_cases"]
        self.assertEqual(len(edges), len({row["id"] for row in edges}))
        registry_rows = deepcopy(edges)
        for row in registry_rows:
            for window in row.get("byte_windows", []):
                window.pop("ranges")
        self.assertEqual(registry_rows, [
            {"registry": path, **row} for path in export.EDGE_REGISTRIES
            for row in export.read_json(ROOT / path).get("edge_cases", [])
        ])
        self.assertEqual(next(row["verdict"] for row in edges if row["id"] == "S.zero"), "reachable")
        for edge in edges:
            for ref in edge["citations"]:
                lines = (ROOT / ref["file"]).read_text(encoding="latin1").splitlines()
                self.assertIn(ref["anchor"], lines[ref["line"] - 1], ref)

    def test_live_surface_turns_on_original(self):
        run = subprocess.run([sys.executable, "evidence/semantic/world-model/queen_live.py"],
                             cwd=ROOT, capture_output=True, text=True, timeout=120)
        self.assertEqual(run.returncode, 0, run.stdout + run.stderr)

    def test_queen_spills_and_selector_verdicts(self):
        cases = {e["id"]: e for e in self.topics["contracts"]["edge_cases"]}
        live = cases["DoAntSimA.queen-live-slot"]
        self.assertEqual(live["verdict"], "reachable")
        self.assertEqual(cases["DoAntSimA.queen-machine-bytes"]["verdict"], "excluded")
        spills = {w["base"]: w["ranges"] for w in live["byte_windows"]}
        for base, offset, target, index in (
                ("MapA", 64*234+26, "MapR", 2714), ("LifeA", 64*226+29, "LifeR", 2205),
                ("LifeA", 64*22+226, "LifeA", 1634), ("LifeA", 64*256+27, "AlistX", 27),
                ("PherMapA", 3643, "PherMapF", 1595), ("PherMapBN", 3749, "PherMapBT", 1701),
                ("PherMapBT", 3757, "PherMapRN", 1709), ("PherMapRN", 2048, None, None),
                ("PherMapRN", 3630, "PherMapRT", 1581), ("PherMapRN", 3937, "YMapSeeds", 0),
                ("PherMapRT", 2610, None, None), ("PherMapRT", 2623, None, None),
                ("PherMapRT", 3623, "save_record_table", 999)):
            self.assertEqual([(r["global_id"], r["byte_index"] + offset - r["first"] if r["global_id"] else None)
                              for r in spills[base] if r["first"] <= offset <= r["last"]],
                             [(target, index)], (base, offset))
        self.assertEqual(cases["main.yard-stamp"]["verdict"], "reachable")
        self.assertEqual(cases["GetSM.invalid-scent"]["verdict"], "excluded")
        self.assertEqual(cases["MagnifyMenu.yard-plane"]["verdict"], "reachable")
        queen = cases["CheatKeys.queen-right-edge"]
        self.assertEqual(queen["verdict"], "reachable")
        windows = {w["base"]: w["ranges"] for w in queen["byte_windows"]}
        for targets in queen["targets"].values():
            for base, successor in targets.items():
                span = windows[base][0]
                self.assertEqual((span["first"], span["global_id"], span["byte_index"]),
                                 (4096, successor, 0))
                self.assertGreaterEqual(span["last"], 4223)
        walk = cases["processEdit.cross-plane-walk"]
        self.assertEqual(walk["verdict"], "reachable")
        for window in walk["byte_windows"]:
            base = window["base"]
            spans = window["ranges"]
            self.assertEqual((window["first"], window["last"]), (4096, 8191))
            for offset in range(4096, 8192):
                block, slot = divmod(offset - 4096, 1001)
                expected = ("LifeR", offset - 4096) if base == "LifeB" else ("Alist" + "XYMTS"[block], slot)
                for ranges in (spans, windows[base]):
                    self.assertEqual([(r["global_id"], r["byte_index"] + offset - r["first"])
                                      for r in ranges if r["first"] <= offset <= r["last"]], [expected])

    def test_file_definitions_are_complete_and_match_image(self):
        import runpy
        machine = runpy.run_path(str(ROOT / "evidence/semantic/events/verify.py"))["machine"]("main")
        census = export.read_json(ROOT / "evidence/semantic/declarations/inventory.json")
        rows = {r["id"]: r for r in self.topics["globals"]["globals"]}
        existing = symbols.load()["data"]
        definitions = {d["symbol"]: d for d in census["declarations"] if d["kind"] == "object"
                       and d["role"] == "definition" and d["scope"] == "file" and d["name"] not in existing}
        self.assertEqual(set(definitions), {key for key, r in rows.items() if "initial_bytes" in r})
        for key, decl in definitions.items():
            row = rows[key]
            self.assertEqual(row["name"], decl["name"])
            self.assertEqual(row["type"]["c_type"], decl["type"])
            self.assertEqual(row["owner"]["canonical_source"], decl["path"])
            size = row["size_bytes"]["bytes"]
            address = row["address"]
            start = address["segment"] * 16 + address["offset"]
            self.assertEqual(row["initial_bytes"]["hex"], machine.read(start, size).hex(), key)
            for off in row["initial_bytes"]["relocation_offsets"]:
                self.assertLess(off + 1, size)
        history = rows["src/ui/history_window.c::shownGraphs"]
        self.assertEqual(history["address"], dict(segment=0x55B3, offset=0x2EF0))
        self.assertEqual(history["portable_state_class"], "presentation")
        self.assertIn("ToggleHistButton", {w["name"] for w in history["writers"]})
        for name in ("combatLevel", "combatOdds"):
            combat = rows["src/simulation/surface_ants.c::" + name]
            self.assertEqual(combat["portable_state_class"], "gameplay")
            self.assertTrue(combat["readers"])
        self.assertEqual(rows["g_1B62"]["initial_bytes"]["hex"], "0100")
        self.assertEqual(rows["g_2E26"]["portable_state_class"], "presentation")

    def test_edge_producer_citations_cover_the_graph(self):
        # A new caller, assignment or load binding can invalidate the range
        # argument even if all its old citations still resolve.
        functions = {f["name"]: f for f in self.topics["functions"]["functions"]}
        data = {g["name"]: g for g in self.topics["globals"]["globals"]}
        saves = {s["index"]: s for s in self.topics["save-records"]["records"]}
        cases = {e["id"]: e for e in self.topics["contracts"]["edge_cases"]}

        def producers(case, field=None, calls=()):
            refs = cases[case]["citations"]
            cited = {(r["file"], r["line"]) for r in refs}
            edges = [e for name in calls for e in functions[name]["callers"]]
            if field:
                self.assertTrue(data[field]["writers"])
                edges.extend(data[field]["writers"])
            for edge in edges:
                source = functions[edge["name"]]["source"]["path"]
                evidence = edge["evidence"]
                if "save_record" in evidence:
                    self.assertEqual(edge["name"], "LoadGame")
                    for index in evidence["save_record"]:
                        self.assertEqual(saves[index]["symbol"], field)
                        self.assertTrue(any(r["file"] == source and "&" + field in r["anchor"]
                                            for r in refs), (case, field))
                else:
                    self.assertTrue(evidence.get("source"), (case, edge))
                    for line in evidence["source"]:
                        self.assertIn((source, line), cited, (case, edge))

        producers("S.zero", "YMapSeeds", ("RandYard", "RandWorld", "SeedRRand", "SeedSRand", "SetSRandSeed"))
        producers("IsItYellow.invalid-plane", "MePlane", ("IsItYellow",))
        producers("EatMyFood.invalid-kind", "MeFoodInType", ("EatMyFood",))
        producers("PillDir.invalid", "PillDir")
        producers("GetSM.invalid-scent", "ExpSubStates")
        self.assertFalse(data["ExpSubStates"]["save_records"])
        producers("MagnifyMenu.yard-plane", calls=("MagnifyMenu",))
        producers("SimKidInside.invalid-node", "NodeNum")
        producers("DigTileThem.row-zero", calls=("DigTileThemB", "DigTileThemR"))
        producers("FillMapLegs.negative-row", calls=("FillMapLegs",))
        self.assertFalse(functions["StartMigrate"]["callers"])
        self.assertFalse(any(edge["name"] == "StartMigrate" for fn in functions.values()
                             for edge in fn["address_references"]))

    def test_balloon_queue_stays_in_one_viewport(self):
        # The two producers are synchronous. Follow calls and registered
        # callbacks until the compositor can first encounter a hidden prefix.
        functions = {f["name"]: f for f in self.topics["functions"]["functions"]}
        data = {g["name"]: g for g in self.topics["globals"]["globals"]}
        for name, parents in {
            "AddMsgBalloon": {"DrawSpider", "DrawCurBalloons"},
            "DrawCurBalloons": {"PreDrawBalloons"},
            "PreDrawBalloons": {"edit_render_viewport"},
            "DrawSpider": {"edit_render_viewport"},
            "DrawBalloons": {"edit_render_viewport"},
        }.items():
            self.assertEqual({e["name"] for e in functions[name]["callers"]}, parents)
        queue = ["PreDrawBalloons", "DrawSpider", "font_SetFont", "edit_set_viewport_clip",
                 "BalloonIsVisible", "kbd_int09_hook", "timer_input_interrupt", "mouse_event_callback",
                 "snd_timer_mix_two_channels", "snd_timer_mix_four_channels", "snd_slow_timer_interrupt"]
        reached = set()
        while queue:
            name = queue.pop()
            # Stack checks on success return directly. Fatal exits cannot
            # resume the scan with a different viewport.
            if name in reached or name in {"__aFchkstk", "Punt"}:
                continue
            reached.add(name)
            fn = functions[name]
            queue.extend(e["name"] for e in fn["callees"] + fn["address_references"])
        self.assertNotIn("edit_render_viewport", reached)
        for key in ("MapPlane", "MapPnt", "tileWidth", "tileHeight",
                    "edit_view_columns_tiles", "edit_view_rows_tiles",
                    "message_balloon_count", "CurBalloonPnts", "CurBalloonPlane"):
            writers = {e["name"] for e in data[key]["writers"]}
            self.assertTrue(writers, key)
            self.assertFalse((writers & reached) - {"AddMsgBalloon"}, key)
        self.assertEqual({e["name"] for e in data["message_balloon_count"]["writers"]},
                         {"AddMsgBalloon", "DrawBalloons"})

    def test_original_world_index_witnesses(self):
        verifier = ROOT / "evidence/semantic/world-model/verify.py"
        run = subprocess.run([sys.executable, str(verifier), "--original"], cwd=ROOT,
                             text=True, capture_output=True, timeout=600)
        self.assertEqual(run.returncode, 0, run.stdout[-3000:] + run.stderr[-3000:])

    def test_edge_byte_windows(self):
        windows = {w["base"]: w for row in self.topics["contracts"]["edge_cases"]
                   for w in row.get("byte_windows", [])}
        data = {g["id"]: g for g in self.topics["globals"]["globals"]}
        def lookup(base, key):
            return [(r["global_id"], r["byte_index"] + key - r["first"] if r["global_id"] else None)
                    for r in windows[base]["ranges"] if r["first"] <= key <= r["last"]]
        for base, window in windows.items():
            origin = data[base]["address"]
            keys = set()
            for r in window["ranges"]:
                keys.update(range(r["first"], r["last"]+1))
                if r["global_id"] is None:
                    continue
                target = data[r["global_id"]]
                address = target["address"]
                for key in (r["first"], r["last"]):
                    index = r["byte_index"] + key - r["first"]
                    self.assertTrue(0 <= index < target["size_bytes"]["bytes"])
                    self.assertEqual(origin["segment"]*16 + (origin["offset"]+key) % 65536,
                                     address["segment"]*16 + address["offset"] + index)
            self.assertEqual(keys, set(range(window["first"], window["last"]+1)))
        self.assertEqual(lookup("UnCarryCaste", 4), [("UnCarryCaste", 4)])
        self.assertEqual(lookup("UnCarryCaste", -149), [("PherMapRN", 768)])
        self.assertEqual(lookup("MapA", 65535), [("YMapSeeds", 383)])
        self.assertEqual(lookup("MapA", 8192), [("MapB", 0)])
        self.assertEqual(lookup("TemBModePop", 452), [("SowY", 4)])
        self.assertEqual(lookup("TemBModePop", 468), [(None, None)])
        self.assertEqual(lookup("TemRModePop", 452), [("hScrollMax", 0)])

    def registry(self, name):
        relative = f"evidence/semantic/{name}.json"
        self.assertIn(relative, self.index["input_hashes"])
        return json.loads((ROOT / relative).read_text(encoding="utf-8"))

    def test_cross_edition_evidence_survives_export(self):
        compared = self.topics["contracts"]["cross_edition"]
        for edition in ("windows", "mac"):
            self.assertEqual(compared[edition], self.registry(edition + "/differences"))
        for key, name in (("world_model", "world-model/state-machines"), ("unknowns", "unknowns/findings")):
            self.assertEqual(compared[key], self.registry(name)["cross_edition"])
        adjacency = self.registry("adjacency/classification")
        self.assertEqual(compared["adjacency"]["scope"], adjacency["cross_edition_scope"])
        self.assertEqual(compared["adjacency"]["cases"], [
            dict(row["cross_edition"], id=row["id"], dos=row["effect"], reached_in_play=row["reached_in_play"])
            for row in adjacency["findings"]])
        ids = [row["id"] for group in ("adjacency", "world_model", "unknowns")
               for row in compared[group]["cases"]]
        self.assertEqual(len(ids), 157)
        self.assertEqual(len(set(ids)), len(ids))
        effects = self.registry("presentation/effects")
        presentation = self.topics["presentation-effects"]["cross_version_registry"]
        self.assertEqual(presentation["inferred_classes"], effects["inferred_classes"])
        self.assertEqual(presentation["effects"], effects["effects"] + effects["additional_effects"])
        self.assertEqual(self.topics["state-machines"]["execution_schedule"]["cross_edition"],
                         self.registry("scheduling/clocks")["cross_edition"])

    def test_content_is_the_pinned_catalogue(self):
        doc = self.topics["content"]
        self.assertEqual(doc, dict(self.registry("content/catalogue"),
                                   cross_edition=self.registry("content/cross-edition")))
        items = doc["items"]
        self.assertEqual(items["terrain.house"]["records"][0]["id"], 9)
        self.assertEqual(items["life.surface"]["mapping"]["compact"], 14)
        self.assertEqual(items["life.nest"]["mapping"]["emsBase"], 18)
        self.assertEqual(doc["artwork"]["version"], 1)
        self.assertEqual(items["life.nest"]["mapping"]["byCaste"]["ANT_CASTE_SOLDIER_WITH_FOOD"]["tiles"],
                         list(range(56, 64)))
        self.assertEqual(items["yard.rain"]["mapping"]["count"], 14)
        self.assertEqual(items["yard.bird"]["records"][1]["offset"], [-9, -1])
        self.assertEqual(items["spider.live"]["mapping"]["legPaths"]["shape"], [8, 8, 8, 3, 2])
        self.assertEqual(items["window.map"]["objects"][2]["symbol"], "OBJ_MAP_VIEWPORT")
        self.assertEqual(items["info.start"]["records"][0]["id"], 128)
        self.assertTrue(any(r["database"] == "SHARED" and r["kind"] == 9 and r["id"] == 1001
                            for r in doc["unassigned"]))

    def test_content_selector_relationships(self):
        doc = self.topics["content"]
        items = doc["items"]
        bindings = doc["bindings"]
        for table, window in (("g_1960", "map"), ("g_1984", "yard")):
            controls = items["window." + window]["objects"]
            for packed in doc["tables"][table]["indices"]:
                control = controls[packed & 255]
                self.assertEqual(bindings[control["symbol"]]["value"], packed)
                self.assertIn("command", control)
        slider = items["window.file_select"]["objects"][8]
        self.assertEqual(slider["linkedObject"], bindings["OBJ_FILE_SELECT_LIST"]["value"])
        self.assertEqual(items["picture.spider_dialog_frame_base"]["mapping"]["order"], [1, 2, 1, 0])
        self.assertEqual(items["info.mouth"]["chunks"][-1],
                         {"picture": 212, "links": [], "requested": False})
        self.assertEqual({r["id"] for r in doc["unassigned"] if r["kind"] == 11}, {0, 1, 2, 3})

    def test_audio_requests_and_resource_joins(self):
        topic = self.topics["audio"]
        registry = "evidence/semantic/audio/model.json"
        for key, value in json.loads((ROOT / registry).read_text(encoding="utf-8")).items():
            self.assertEqual(topic[key], value, key)
        for path in (registry, "tools/audio.py", "assets/SOUND.NDX", "assets/SOUND.DAT"):
            self.assertIn(path, self.index["input_hashes"])
        compiled = topic["compiled"]
        songs = {s["id"]: s for s in topic["songs"]}
        self.assertEqual(len(songs), 33)
        self.assertEqual(len({s["midi"] for s in songs.values()}), 30)
        self.assertEqual([(songs[i]["midi"], songs[i]["transpose"]) for i in range(11013, 11016)],
                         [(11013, 0), (11013, 6), (11013, 12)])
        self.assertEqual({songs[i]["completion_countdowns"] for i in range(11013, 11016)}, {939})
        self.assertEqual({i for i, s in songs.items() if not s["request_sites"]}, {10006, 10007, 11004, 11007})
        self.assertEqual(songs[10003]["symbol"], "SONG_ANT_THEME_BASE")
        self.assertIsNone(songs[10004]["symbol"])
        self.assertIsNone(compiled["effects"][35]["symbol"])
        self.assertEqual(compiled["effects"][55]["symbol"], "SND_LASER")
        for index, site in enumerate(topic["requests"]):
            for value in site.get("ids", []):
                if site["api"] == "myBeginSong":
                    self.assertIn(value, songs)
                    self.assertGreater(songs[value]["completion_countdowns"], 0)
                    self.assertIn(index, songs[value]["request_sites"])
                else:
                    self.assertEqual(compiled["effects"][value]["id"], value)
                    self.assertIn(index, compiled["effects"][value]["request_sites"])
        self.assertEqual(compiled["sample_pitch"]["steps"][0], 256)
        laser = compiled["effects"][55]
        self.assertEqual((laser["instrument"], laser["note"], laser["priority"]), (10, 100, 4))
        opl = compiled["banks"]["snd_opl_instruments"]
        self.assertEqual(opl[laser["instrument"]]["pcm"], 10)
        self.assertEqual(opl[30]["descriptor"], "fm05")
        self.assertEqual(compiled["banks"]["snd_lpt_instruments"][30]["pcm"], 30)

    def test_every_function_and_primary_global_appears_once(self):
        functions = self.topics["functions"]["functions"]
        globals_ = self.topics["globals"]["globals"]
        aliases = self.topics["globals"]["aliases"]
        function_ids = [row["id"] for row in functions]
        global_ids = [row["id"] for row in globals_]
        alias_names = [row["name"] for row in aliases]
        self.assertEqual(len(function_ids), len(set(function_ids)))
        self.assertEqual(set(function_ids), self.expected_functions)
        self.assertEqual(len(global_ids), len(set(global_ids)))
        self.assertEqual(set(global_ids), self.expected_globals)
        self.assertEqual(len(alias_names), len(set(alias_names)))
        self.assertEqual(set(alias_names), self.expected_aliases)

    def test_fixup_decoration_keeps_font_wrappers_separate_from_private_helpers(self):
        names = {r["name"]: r["id"] for r in self.topics["functions"]["functions"]}
        for suffix in ("CharWidth", "FontHeight", "StringWidth"):
            wrapper = "font_" + suffix
            self.assertEqual(semantic.fixup_code_id(names, "_" + wrapper), names[wrapper])
            self.assertEqual(semantic.fixup_code_id(names, "__" + wrapper), names["_" + wrapper])
        self.assertEqual(semantic.fixup_code_id(names, "_read"), names["_read"])

    def test_reviewed_element_types_preserve_declared_views(self):
        declarations = semantic.read_json(views.HERE / "inventory.json")["declarations"]
        records = semantic.read_json(views.HERE / "behaviour.json")["records"]
        globals_ = {r["id"]: r for r in self.topics["globals"]["globals"]}
        expected = {d["symbol"]: records[d["id"]]["logical_type"] for d in declarations
                    if d["kind"] == "object" and d["id"] in records}
        self.assertEqual({name: row["logical_type"] for name, row in globals_.items()
                          if row["logical_type"] is not None}, expected)
        for name, logical in {"Cycle": "i16", "GameTime": "u32", "SwarmXB": "i8",
                              "YMapPopR": "u8", "OptionStates": "i16",
                              "RedInitOn": "i16", "modeLevels": "u16"}.items():
            self.assertEqual(globals_[name]["logical_type"], logical, name)
        self.assertEqual(globals_["SwarmXB"]["type"]["c_type"]["of"]["name"], "unsigned char")
        self.assertEqual(globals_["YMapPopR"]["type"]["c_type"]["dimension"], "32")
        self.assertEqual(globals_["RedInitOn"]["type"]["status"], "conflicting_declarations")

    def test_declaration_review_rejects_missing_views_and_stale_citations(self):
        expected = views.scope(semantic.read_json(views.HERE / "inventory.json"),
                               semantic.read_json(views.HERE / "conflicts.json"),
                               self.topics["functions"]["functions"], self.topics["globals"]["globals"])
        records = semantic.read_json(views.HERE / "behaviour.json")["records"]
        key = next(k for k, (name, _, _) in expected.items() if name == "SwarmXB")
        views.verify(records, expected)
        with self.assertRaisesRegex(ValueError, "behaviour coverage"):
            views.verify({k: r for k, r in records.items() if k != key}, expected)
        with self.assertRaisesRegex(ValueError, "did not execute"):
            views.verify_hits({key: records[key]}, {records[key]["case"]: {("DoAntSim", "0026")}})
        for field, site, replacement in [("citations", "DrawSwarm", [0]),
                                         ("citations", "@save", [-1]),
                                         ("dos", "DrawSwarm", ["FFFF"])]:
            with self.subTest(field=field, site=site):
                broken = deepcopy(records[key])
                broken[field][site] = replacement
                with self.assertRaisesRegex(ValueError, "citation"):
                    views.verify({**records, key: broken}, expected)

    @unittest.skipUnless((ROOT / "build/deps/unicorn/unicorn").is_dir(), "requires pinned Unicorn")
    def test_original_declaration_witnesses(self):
        self.assertGreater(views.verify_originals(), 0)

    def test_all_exported_references_resolve(self):
        functions = self.topics["functions"]["functions"]
        globals_ = self.topics["globals"]["globals"]
        function_ids = {row["id"] for row in functions}
        global_ids = {row["id"] for row in globals_}

        for row in functions:
            for field in ("callers", "callees", "address_references"):
                for reference in row[field]:
                    self.assertIn(reference["function_id"], function_ids, (row["id"], field, reference))
            for field in ("reads", "writes"):
                for reference in row[field]:
                    self.assertIn(reference["global_id"], global_ids, (row["id"], field, reference))
            for reference in row["rng_use"]["path"] + row["rng_use"]["direct_targets"]:
                self.assertIn(reference, function_ids, (row["id"], "rng_use", reference))

        for row in globals_:
            for field in ("readers", "writers"):
                for reference in row[field]:
                    self.assertIn(reference["function_id"], function_ids, (row["id"], field, reference))
        for alias in self.topics["globals"]["aliases"]:
            self.assertIn(alias["target_id"], global_ids, alias)
        for consumer in self.topics["rng-consumers"]["consumers"]:
            for field in ("caller_id", "callee_id"):
                if consumer[field] is not None:
                    self.assertIn(consumer[field], function_ids, consumer)
            if consumer["reference_status"] == "resolved":
                self.assertIsNotNone(consumer["caller_id"], consumer)
                self.assertIsNotNone(consumer["callee_id"], consumer)
            elif consumer["reference_status"] == "resolved_runtime_public":
                self.assertIsNotNone(consumer["caller_id"], consumer)
                self.assertIsNone(consumer["callee_id"], consumer)
                self.assertTrue(consumer["callee_runtime_public"]["address"], consumer)
            else:
                self.assertIsNone(consumer["callee_id"], consumer)
        for record in self.topics["save-records"]["records"]:
            if record["global_id"] is not None:
                self.assertIn(record["global_id"], global_ids, record)

        type_topic = self.topics["types"]
        record_ids = {row["id"] for row in type_topic["records"]}
        unresolved = {row["id"] for row in type_topic["unresolved_records"]}

        def check_record_refs(value):
            if isinstance(value, dict):
                ref = value.get("record")
                if isinstance(ref, str):
                    self.assertIn(ref, record_ids | unresolved, ref)
                for child in value.values():
                    check_record_refs(child)
            elif isinstance(value, list):
                for child in value:
                    check_record_refs(child)

        check_record_refs([row["signature"].get("type") for row in functions])
        check_record_refs([row["type"].get("c_type") for row in globals_])

    def test_topic_counts_and_contract_links_are_current(self):
        self.assertEqual(len(self.topics["functions"]["functions"]),
                         self.index["semantic_graph"]["function_count"])
        self.assertEqual(len(self.topics["globals"]["globals"]),
                         self.index["semantic_graph"]["global_count"])
        self.assertEqual(self.topics["save-records"]["active_record_count"], 307)
        self.assertEqual(self.topics["save-records"]["stream_bytes"], 48386)
        for artifact in self.topics["contracts"]["artifacts"]:
            if artifact["status"] == "present":
                self.assertTrue((ROOT / artifact["path"]).is_file(), artifact["path"])

    def test_coverage_is_derived_from_current_registry_records(self):
        import coverage as behavioural
        document = self.topics['coverage']
        rows = document['rows']
        self.assertEqual(len(rows), len({row['id'] for row in rows}))
        self.assertEqual(len(rows), document['summary']['rows_total'])
        self.assertEqual(sum(document['summary']['by_status'].values()), len(rows))
        self.assertCountEqual([row['function_id'] for row in rows if row['kind'] == 'function'],
                              [row['id'] for row in self.topics['functions']['functions']
                               if row['category'] in behavioural.SIMULATION_CATEGORIES])
        self.assertEqual(sum(row['kind'] == 'save_record' for row in rows),
                         len(self.topics['save-records']['records']))
        rng = export.read_json(ROOT / behavioural.RNG)
        self.assertCountEqual([row['original_site'] for row in rows if row['kind'] == 'random_draw'],
                              [site for edge in rng['original_edges'] for site in edge['sites']])
        cases, _ = behavioural.logical_measurements()
        observed = {case['id']: case for case in cases}
        for row in rows:
            dos = [e for e in row['evidence'] if e['kind'] == 'logical_v2_dos']
            for hit in dos:
                self.assertEqual(hit['level'], 3)
                case = observed[hit['case_id']]
                statement = row['kind'] in ('transition', 'schedule')
                self.assertEqual(hit['receipt'], case['line_receipt' if statement else 'receipt'])
                if statement:
                    self.assertEqual(hit['scope'], 'cited_lines')
                    label = hit['label']
                    line, = hit['executed_lines']
                    self.assertIn(label, case['statements'][line['path'], line['line']])
                    self.assertTrue(any(ref['direct'] and ref['path'] == line['path']
                                        and ref['line'] == line['line'] for ref in row['source_citations']))
                elif row['kind'] == 'function':
                    self.assertEqual(hit['scope'], 'function')
                    label = 'fn:' + row['functions'][0]
                elif row['kind'] == 'random_draw':
                    self.assertEqual(hit['scope'], 'original_site')
                    label = 'rng:' + row['original_site']
                else:
                    self.assertEqual(row['kind'], 'save_record')
                    self.assertIn(hit['scope'], {'save_record', 'load_record'})
                    ordinal = row['registry_record']['pointer'].split('/')[-1]
                    label = hit['scope'].split('_')[0] + ':' + ordinal
                self.assertEqual(hit['first_after_step'], case['first_hits'][label], row['id'])
            if row['status'] == 'exact_scenario':
                native = any(e['kind'] == 'gcov' and e['level'] == 3 and e['scope'] in {'cited_lines', 'function'}
                             for e in row['evidence'])
                self.assertTrue(native or dos, row['id'])

    def test_commands_use_current_registry_and_routine_graph_evidence(self):
        topic = self.topics["commands"]
        catalogue = json.loads((ROOT / topic["catalogue"]).read_text())
        self.assertEqual([{k: v for k, v in c.items() if k != "source_site_projection"}
                          for c in topic["commands"]], catalogue["commands"])
        functions = {f["id"]: f for f in self.topics["functions"]["functions"]}
        names = {r["name"] for r in topic["routine_evidence"]}
        for command in topic["commands"]:
            for handler in command["handlers"]:
                self.assertIn(handler["function"], names)
                self.assertEqual(functions[handler["function_id"]]["name"], handler["function"])
        for routine in topic["routine_evidence"]:
            expected = {r["global_id"] for r in functions[routine["function_id"]]["writes"]}
            self.assertEqual({e["target"] for e in routine["writes"]}, expected)
        by_name = {r["name"]: r for r in topic["routine_evidence"]}
        cheats = {c["id"]: c for c in topic["commands"] if c["id"].startswith("cheat.")}
        # A non-random cheat must not inherit the egg/yard RNG sites in CheatKeys.
        restore = cheats["cheat.restore_player_health"]["source_site_projection"]
        self.assertEqual(restore[0]["rng_site_indices"], [])
        eggs = cheats["cheat.black_eggs"]["source_site_projection"][0]["rng_site_indices"]
        sites = {s["registry_index"]: s for s in by_name["CheatKeys"]["rng_sites"]}
        self.assertEqual({stream for i in eggs for stream in sites[i]["streams"]}, {"S", "R"})
        reported = {r["id"] for r in self.index["missing"]["items"] if r["topic"] == "commands"}
        self.assertTrue({c["id"] for c in topic["commands"] if c["unknowns"]} <= reported)

    def test_draft_vocabulary_accepts_semantic_arguments_and_rejects_dos_bindings(self):
        topic = self.topics["commands"]
        vocabulary = json.loads((ROOT / topic["draft_vocabulary"]).read_text())
        Draft202012Validator.check_schema(vocabulary)
        validator = Draft202012Validator(vocabulary)

        def example(schema):
            if "enum" in schema:
                return schema["enum"][0]
            kind = schema["type"]
            if isinstance(kind, list) and "null" in kind:
                return None
            if kind == "array":
                return [example(schema["items"]) for _ in range(schema["minItems"])]
            if kind == "integer":
                return schema.get("minimum", 0)
            if kind == "boolean":
                return False
            return "A" * schema.get("minLength", 1)

        for command in topic["commands"]:
            action = {"command": command["id"],
                      **{name: example(p["schema"]) for name, p in command["parameters"].items()}}
            document = {"schema": "simant-commands-v3-draft", "commands": [action]}
            self.assertEqual(list(validator.iter_errors(document)), [], command["id"])
            action["dos"] = {"pixel": [1, 2]}
            self.assertFalse(validator.is_valid(document), command["id"])

    def test_command_parameter_domains_preserve_source_contexts(self):
        topic = self.topics["commands"]
        rows = {c["id"]: c for c in topic["commands"]}
        for ident in ("view.center_tile", "player.walk", "player.dig", "player.pick_up",
                      "player.attack", "player.request_food", "player.exchange", "experiment.inspect"):
            self.assertIn("surface", rows[ident]["parameters"]["plane"]["schema"]["enum"], ident)
        for command in rows.values():
            self.assertNotIn("subsystem_effects", command)
            for name, parameter in command["parameters"].items():
                self.assertTrue(parameter["bounds"]["citations"], (command["id"], name))
        self.assertEqual(rows["file.name"]["parameters"]["name"]["schema"]["maxLength"], 8)
        self.assertNotIn("minimum", rows["view.scroll"]["parameters"]["dx"]["schema"])
        self.assertNotIn("maximum", rows["player.health_warning"]["parameters"]["percent"]["schema"])
        vocabulary = json.loads((ROOT / topic["draft_vocabulary"]).read_text())
        validator = Draft202012Validator(vocabulary)

        def accepted(action):
            return validator.is_valid({"schema": "simant-commands-v3-draft", "commands": [action]})

        self.assertTrue(accepted({"command": "player.exchange", "plane": "surface", "x": 70, "y": 20}))
        self.assertTrue(accepted({"command": "experiment.add_ant", "plane": "surface", "x": 127, "y": 63, "color": "black"}))
        self.assertFalse(accepted({"command": "experiment.add_ant", "plane": "black_nest", "x": 64, "y": 20, "color": "black"}))
        self.assertTrue(accepted({"command": "experiment.select_tool", "tool": "scent", "subtype": 4}))
        self.assertFalse(accepted({"command": "experiment.select_tool", "tool": "ant", "subtype": 4}))
        self.assertTrue(accepted({"command": "experiment.select_tool", "tool": "magnify", "subtype": None}))
        self.assertFalse(accepted({"command": "experiment.select_tool", "tool": "magnify", "subtype": 0}))

    def test_function_sources_signatures_and_name_kinds_use_their_registries(self):
        functions = self.topics["functions"]["functions"]
        runtime = [row for row in functions if row["source_proof"] == "runtime_member"]
        self.assertEqual(len(runtime), 90)
        self.assertTrue(all(row["source"]["status"] == "runtime_library_member" for row in runtime))
        self.assertTrue(all(row["signature"]["status"] == "from_runtime_member_public" for row in runtime))
        for row in runtime:
            signature = row["signature"]["type"]
            self.assertTrue(signature["library"], row["id"])
            self.assertTrue(signature["member"], row["id"])
            self.assertTrue(signature["public"] or signature["publics"], row["id"])
        self.assertFalse([row["id"] for row in functions if row["source"]["status"] == "missing"])
        self.assertFalse([row["id"] for row in functions if row["name_kind"] == "unrecorded"])
        commented_purposes = [row for row in functions if row["purpose"]["status"] == "source_comment"]
        self.assertGreater(len(commented_purposes), 100)
        for row in commented_purposes:
            self.assertTrue(row["purpose"]["text"])
            self.assertTrue(row["purpose"]["evidence"][0]["path"])
        asm = [row for row in functions if row["signature"]["status"] == "from_assembly_source"]
        self.assertGreater(len(asm), 200)
        for row in asm:
            self.assertEqual(row["source"]["origin"], "assembly_manifest_claim", row["id"])
            self.assertEqual(row["signature"]["source"]["path"], row["source"]["path"])
            self.assertIsInstance(row["signature"]["type"]["register_interface_comments"], list)
        documented_assembly_interfaces = [
            row for row in functions
            if row["signature"].get("assembly_source", {}).get("type", {}).get(
                "register_interface_comments")
        ]
        self.assertGreaterEqual(len(documented_assembly_interfaces), 2)
        for row in documented_assembly_interfaces:
            self.assertEqual(row["signature"]["status"], "from_declaration_census")

    def test_global_types_owners_comments_and_name_kinds_carry_provenance(self):
        globals_ = self.topics["globals"]["globals"]
        self.assertFalse([row["id"] for row in globals_ if row["name_kind"] == "unrecorded"])
        source_comments = [row for row in globals_ if row["meaning"]["status"] == "source_comment"]
        self.assertGreater(len(source_comments), 100)
        for row in source_comments:
            self.assertEqual(row["meaning"]["evidence"][0]["source"], "source_comment")
            self.assertTrue(row["meaning"]["evidence"][0]["path"])
        asm_owned = [row for row in globals_ if row["owner"]["status"] == "assembler_definition"]
        self.assertGreater(len(asm_owned), 100)
        self.assertTrue(all(row["owner"]["canonical_source"].endswith(".asm") for row in asm_owned))
        self.assertTrue(all(row["type"]["status"] in {
                                "from_assembler_definition", "from_assembler_declaration"}
                            for row in globals_ if row["type"].get("assembler_type")))

    def test_interior_views_keep_backing_storage_and_uncertainty(self):
        rows = {r['id']: r for r in self.topics['globals']['globals']}
        for name, owner, size in (
                ('AltHistGraphs', 'HistGraphs', 40),
                ('gfx_capture_rect_hook', 'driver_callback_table', 4),
                ('gfx_screen_clip_bottom', 'gfx_screen_clip_list', 2),
                ('g_5FF8', 'input_event_ring_state', 1)):
            row = rows[name]
            self.assertEqual(row['type']['storage_view']['target_symbol'], owner)
            self.assertEqual(row['size_bytes']['bytes'], size)
            self.assertEqual(row['owner']['status'], 'canonical_storage_view')
            if owner in rows:
                self.assertEqual(row['owner']['canonical_source'], rows[owner]['owner']['canonical_source'])
            else:
                self.assertIsNone(row['type']['storage_view']['target_id'])
                self.assertEqual(row['owner']['canonical_source'], 'src/platform/video/state/driver_callbacks.c')
        self.assertEqual(rows['g_5FF8']['meaning']['status'], 'missing')
        self.assertEqual(rows['RedInitOn']['type']['status'], 'conflicting_declarations')
        self.assertEqual(rows['RedInitOn']['size_bytes']['bytes'], 2)
        self.assertEqual(rows['gfx_picture_size_hook']['type']['status'], 'conflicting_declarations')

    def test_view_extent_requires_matching_addresses_and_cannot_exceed_owner(self):
        import copy
        def row(name, size, source=None):
            return {'id': name, 'size_bytes': {'bytes': size, 'status': 'missing'}, 'type': {},
                    'owner': {'status': 'canonical_definition' if source else 'missing',
                              'canonical_source': source, 'historical_owner': []}}
        records = [row('cell', None), row('backing', 4, 'src/test.c')]
        alias = {'kind': 'data', 'alias': '_cell', 'target': '_backing', 'offset': 2,
                 'view': {'kind': 'test', 'DOS_view_extent_bytes': 3}}
        syms = {'data': {'cell': {'seg': 1, 'off': 2}, 'backing': {'seg': 1, 'off': 0}}}
        export.attach_storage_views(records, {'aliases': [alias]}, syms)
        self.assertIsNone(records[0]['size_bytes']['bytes'])
        self.assertEqual(records[0]['owner']['status'], 'missing')
        self.assertNotIn('storage_view', records[0]['type'])
        alias['offset'] = 1  # stale address mapping: even ownership must not propagate
        fresh = [row('cell', None), row('backing', 4, 'src/test.c')]
        export.attach_storage_views(fresh, {'aliases': [alias]}, syms)
        self.assertEqual(fresh[0]['owner']['status'], 'missing')
        self.assertNotIn('storage_view', fresh[0]['type'])

    def test_symbolic_masm_initializers_have_directive_width(self):
        self.assertEqual(export.masm_data_size('table dw a, b, DGROUP:c', 'dw'), 6)
        self.assertEqual(export.masm_data_size('table dd handler', 'dd'), 4)
        self.assertIsNone(export.masm_data_size('table dw a(unknown)', 'dw'))
        self.assertIsNone(export.masm_data_size('table label byte', 'label'))
        self.assertEqual(export.masm_data_size('ring db 4096 + 18 - 1 dup (0)', 'db'),4113)

    def test_assembly_sizes_distinguish_tables_access_bounds_and_interior_views(self):
        rows = {r['id']: r for r in self.topics['globals']['globals']}
        for name, size, verdict in (
                ('glyph_edge_masks', 8, 'exact_emitted_table'),
                ('snd_sample_channel_records', 80, 'exact_emitted_table'),
                ('snd_sample_voice_status_views', 78, 'overlapping_view'),
                ('snd_opl_volume_curve', 255, 'exact_emitted_table'),
                ('gfx_planar_fill_patterns', 247, 'bounded_access_view')):
            self.assertEqual(rows[name]['size_bytes']['bytes'], size, name)
            self.assertEqual(rows[name]['size_bytes']['extent_verdict'], verdict, name)
            self.assertFalse(rows[name]['type']['assembly_storage_view']['historical_allocation_claim'])
        slot = rows['snd_sample_voice_status_views']['type']['assembly_storage_view']
        self.assertEqual(slot['owner_offset_bytes'], 2)
        self.assertEqual(slot['stride_bytes'], 20)
        # Largest field actually touched in record three: +14, four bytes.
        self.assertEqual(3 * 20 + 14 + 4, 78)
        self.assertGreater(4 * 20, rows['snd_sample_voice_status_views']['size_bytes']['bytes'])

    def test_planar_pattern_row_recurrence_stays_in_its_overlapping_view(self):
        # Each possible 16-bit y has one of four even row residues. These
        # residues and the masked pattern index cover every loop iteration.
        residues = {((y * 2) & 0xffff) & 7 for y in range(65536)}
        self.assertEqual(residues, {0, 2, 4, 6})
        indices = {pattern * 16 + residue for pattern in range(16) for residue in residues}
        self.assertEqual(max(indices), 246)
        self.assertTrue(all(((index + 2) & 0xf7) in indices for index in indices))
        # Stopping at the mono label (+80) loses valid planar rows.
        self.assertTrue(any(index >= 80 for index in indices))

    def test_recorded_assembly_and_runtime_extents_reproduce_from_their_sources(self):
        import declaration_extents
        program = export.read_json(ROOT / 'src/program.json')
        fresh = declaration_extents.assembly_views(program) + declaration_extents.runtime_views()
        recorded = {r['name']: r for r in export.read_json(
            ROOT / 'evidence/semantic/declarations/extents.json')['records']}
        for proof in fresh:
            self.assertEqual(proof, recorded[proof['name']])

    def test_original_sample_reaper_accesses_fit_the_78_byte_status_alias(self):
        if not (ROOT / 'build/deps/unicorn/unicorn').is_dir():
            self.skipTest('requires pinned Unicorn')
        from types import SimpleNamespace
        import behavior as b
        import functions
        pair = SimpleNamespace(function=functions.get('snd_reap_finished_sample_voices'),
                               vectors={}, delegate={}, identity={'oracle_sha256': b.exe.load().sha256})
        machine = b.Machine(pair)
        base = b.symbol_address('snd_sample_channel_records')
        alias = b.symbol_address('snd_sample_voice_status_views')
        self.assertEqual(alias, base + 2)
        accesses = []
        def watch(cpu, access, address, size, value, userdata):
            if machine.active:
                accesses.append((address - alias, size))
        hook = machine.cpu.hook_add(b.uc.UC_HOOK_MEM_READ | b.uc.UC_HOOK_MEM_WRITE,
                                    watch, begin=base, end=base + 81)
        try:
            for channel in range(4):
                for active in (False, True):
                    accesses.clear()
                    channels = bytearray(80)
                    channels[channel * 20 + 16:channel * 20 + 20] = b.words(0, 0x7000)
                    if active:
                        channels[channel * 20 + 2:channel * 20 + 6] = b.words(1, 0x7000)
                    result = machine.run(b.Case('constructed sampled-channel boundary', return_kind='void',
                        writes=[(base, bytes(channels)),
                                (b.symbol_address('snd_voice_slots'), bytes([1, channel, 7, 0, 0, 0]) + bytes(6)),
                                (0x70000, bytes(12) + b.words(1))],
                        callbacks={'snd_queue_sample_release': b.Callback(2, lambda m, a: 0)}))
                    self.assertTrue(accesses)
                    self.assertTrue(all(0 <= offset and offset + size <= 78 for offset, size in accesses))
                    calls = [r for r in result['raw_trace'] if r['name'] == 'snd_queue_sample_release']
                    self.assertEqual(len(calls), int(not active))
                    if not active:
                        self.assertEqual(max(offset + size for offset, size in accesses), channel * 20 + 18)
                        self.assertEqual(machine.read(base + channel * 20 + 16, 4), bytes(4))
        finally:
            machine.cpu.hook_del(hook)

    def test_runtime_data_owners_are_pinned_library_publics(self):
        rows = {r['id']: r for r in self.topics['globals']['globals']}
        for name in ('_ctype', '_psp', 'errno', 'sys_errlist', 'sys_nerr'):
            owner = rows[name]['owner']
            self.assertEqual(owner['status'],'runtime_library_member')
            self.assertIsNone(owner['canonical_source'])
            self.assertEqual(owner['runtime_member']['public'],'_' + name)
            self.assertEqual(rows[name]['meaning']['status'],'runtime_public_evidence')
        for name, length in (('_ctype', 257), ('_psp', 2), ('sys_errlist', 152)):
            self.assertEqual(rows[name]['size_bytes']['bytes'], length)
            self.assertEqual(rows[name]['size_bytes']['status'], 'recorded_runtime_view_extent')
        records = export.read_json(ROOT / 'evidence/semantic/declarations/extents.json')['records']
        errors = next(r for r in records if r['name'] == 'sys_errlist')
        self.assertEqual(errors['maximum_index'], 37)
        self.assertEqual(errors['pointer_count'], 38)

    def test_stale_rng_c_names_resolve_to_runtime_publics_without_fake_function_rows(self):
        rng = self.topics["rng-consumers"]["consumers"]
        rand = [row for row in rng if row["callee_name"] == "rand"]
        self.assertEqual(len(rand), 2)
        self.assertTrue(all(row["reference_status"] == "resolved_runtime_public" for row in rand))
        for row in rand:
            runtime = row["callee_runtime_public"]
            self.assertEqual(runtime["public"], "_rand")
            self.assertEqual(runtime["member"], "rand.c")
            self.assertIsNone(row["callee_id"])

    def test_every_non_guard_identifier_header_define_is_exported_once(self):
        import re

        expected = []
        for path in (ROOT / "include").glob("*_ids.h"):
            lines = path.read_text(encoding="cp1252").splitlines()
            for index, line in enumerate(lines):
                match = re.match(r"^\s*#\s*define\s+([A-Za-z_]\w*)", line)
                if match:
                    if (index and not line[match.end():].strip() and
                            re.fullmatch(r"#\s*ifndef\s+" + re.escape(match[1]) + r"\s*", lines[index - 1].strip())):
                        continue
                    expected.append(match[1])
        actual = [row["name"] for row in self.topics["constants"]["constants"]]
        self.assertEqual(len(actual), len(set(actual)))
        self.assertCountEqual(actual, expected)


if __name__ == "__main__":
    unittest.main()
