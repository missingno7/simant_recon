"""Sparse, controlled original-DOS experiments using the ideal-v1 observer."""

import argparse
import json
from pathlib import Path

from oracle import ideal
from oracle.build_observer import replace_once


def extension(out):
    inputs = ideal.extension(out)
    observer = out / ideal.OBSERVER.name
    source = observer.read_text(encoding="utf-8")
    source = replace_once(source, "static bool SemanticStart(", """static unsigned probe_start = 0, probe_cadence = 1, probe_seen = 0;
static uint32_t probe_gate = 0, probe_wait = 0, probe_start_pc = 0;
static std::vector<std::pair<uint32_t, uint32_t>> probe_words;

static bool SemanticStart(""")
    source = replace_once(source, '        } else if (tag == "RNG") {', """        } else if (tag == "PROBE") {
            config >> std::hex >> probe_start_pc >> probe_gate >> probe_wait
                   >> std::dec >> probe_start >> probe_cadence;
            if (!ideal || !probe_start || !probe_cadence) abort();
        } else if (tag == "WORD") {
            uint32_t at, value;
            config >> std::hex >> at >> value;
            if (!ideal || at >= 0xa0000 || value > 65535) abort();
            probe_words.emplace_back(at, value);
        } else if (tag == "RNG") {""")
    source = replace_once(source, "static void SemanticObserve(uint32_t pc) {", """static void SemanticObserve(uint32_t pc) {
    if (pc == probe_start_pc && semantic_step == probe_start) {
        for (auto item : probe_words) mem_writew(item.first, item.second);
        probe_start_pc = 0;
    }
    if (pc == probe_gate && semantic_step > probe_start) {
        if (probe_seen++ % probe_cadence != 0) {
            // Omit only the periodic window draws. Keep both input pumps,
            // speed wait, phase stepping, and all nonperiodic draws.
            reg_eip = probe_wait - SegPhys(cs);
            return;
        }
    }""")
    observer.write_text(source, encoding="utf-8")
    core = out / "core_normal.cpp"
    source = core.read_text(encoding="utf-8")
    source = replace_once(source, "        if (CompactYield()) return CBRET_NONE;",
                          "        if (CompactYield()) return CBRET_NONE;\n        LOADIP;")
    core.write_text(source, encoding="utf-8")
    inputs[str(Path(__file__).resolve())] = ideal.ideal_build.sha(Path(__file__))
    return inputs


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    out = ideal.observation_path(args.out)
    ideal.ideal_build.build(out, extension=extension)
    receipt = out / "observer-build.json"
    data = json.loads(receipt.read_text(encoding="utf-8"))
    data["scope"] = ("ideal-v1 semantic observer with explicit experimental state initialization "
                     "and optional periodic redraw thinning")
    receipt.write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")
