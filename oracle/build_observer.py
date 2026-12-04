"""Build the semantic observer by replacing one pinned DOSBox-X V3 translation unit."""
import argparse
import os
import re
import subprocess
from pathlib import Path

from dos.run import observation_path
from portable.tests.acceptance.ideal_build import SOURCE, sha

from .capture import write_json

SOURCE_SHA256 = "2d3d45227858314525d78ee953875d5d60332af50718ddc3c76edf1551b7891d"
SCHEMA = "simant-semantic-observer-build-v2"
OBSERVER = Path(__file__).with_name("semantic_observer.inc")
VC = Path("C:/Program Files/Microsoft Visual Studio/2022/Community/VC/Auxiliary/Build/vcvars64.bat")


def replace_once(source, old, new):
    if source.count(old) != 1:
        raise ValueError(f"DOSBox-X patch context differs: {old}")
    return source.replace(old, new)


def build(out):
    out = observation_path(out)
    out.mkdir(parents=True)
    source = SOURCE / "src/dosbox.cpp"
    if sha(source) != SOURCE_SHA256:
        raise ValueError("Pinned DOSBox-X V3 dosbox.cpp differs")
    text = source.read_text(encoding="utf-8")
    text = replace_once(text, "void DOSBOX_AcceptanceOnInstruction(void) {",
                        '#include <map>\n#include <unordered_map>\n#include "semantic_observer.inc"\n'
                        'static std::string CheckpointExternal() { return "cycle-clock-unavailable"; }\n'
                        'static std::string CheckpointDevices() { abort(); }\n'
                        'static void CheckpointRestoreExternal(const std::string&, const std::string&) { abort(); }\n\n'
                        'void DOSBOX_AcceptanceOnInstruction(void) {')
    text = replace_once(text, "    DOSBOX_AcceptanceExecArmed = still_armed;",
                        "    if (semantic_log) SemanticObserve((uint32_t)current_linear);\n"
                        "    DOSBOX_AcceptanceExecArmed = still_armed || semantic_log;")
    text = replace_once(text, "    acceptance_pending = acceptance_events.size();",
                        "    acceptance_pending = acceptance_events.size();\n    if (SemanticStart()) return;")
    (out / source.name).write_text(text, encoding="utf-8")
    observer_hash = sha(OBSERVER)
    (out / OBSERVER.name).write_bytes(OBSERVER.read_bytes())
    checkpoint = Path(__file__).with_name("checkpoint_observer.inc")
    (out / checkpoint.name).write_bytes(checkpoint.read_bytes())

    obj = SOURCE / "obj/dosbox-x/x64/Release SDL2"
    logs = obj / "dosbox-x.tlog"
    compiler_log = logs / "CL.command.1.tlog"
    linker_log = logs / "link.command.1.tlog"
    recipe = compiler_log.read_text(encoding="utf-16").splitlines()
    args = next(recipe[i + 1] for i in reversed(range(len(recipe) - 1))
                if recipe[i].startswith("^") and Path(recipe[i][1:]).name.lower() == source.name)
    args = re.sub(r'/Fo"[^"]*"', '/Fo"dosbox.obj"', args, flags=re.I)
    args = re.sub(r'/Fd"[^"]*"', '/Fd"dosbox.pdb"', args, flags=re.I)
    args = args[:args.upper().rindex(" C:\\TOOLS\\")]
    (out / "compile.rsp").write_text(f'{args} /I"{source.parent}" "{source.name}"')
    link = linker_log.read_text(encoding="utf-16").splitlines()
    link = "\n".join(link[max(i for i, line in enumerate(link) if line.startswith("^")) + 1:])
    for tag, name in (("OUT", "dosbox-x.exe"), ("PDB", "dosbox-x.pdb"), ("IMPLIB", "dosbox-x.lib"),
                      ("LTCGOUT", "dosbox-x.iobj")):
        link = re.sub(rf'/{tag}:"[^"]*"', f'/{tag}:"{name}"', link, flags=re.I)
    link = re.sub(r'/NATVIS:\S+', '', link, flags=re.I)
    link = re.sub(r'"[^"\n]*\\DOSBOX\.OBJ"', '"dosbox.obj"', link, flags=re.I)
    (out / "link.rsp").write_text(link)
    (out / "environment.cmd").write_text(f'@echo off\ncall "{VC}" >nul\nset\n')
    env = dict(os.environ)
    env.update(line.split("=", 1) for line in subprocess.check_output(
        ["cmd", "/c", str(out / "environment.cmd")], cwd=out, text=True).splitlines()
        if "=" in line and not line.startswith("="))
    bin_dir = Path(env["VCToolsInstallDir"]) / "bin/Hostx64/x64"
    for tool, response in (("cl", "compile"), ("link", "link")):
        log_path = out / (response + ".log")
        with log_path.open("wb") as log:
            result = subprocess.run([str(bin_dir / (tool + ".exe")), "@" + response + ".rsp"],
                                    cwd=out, env=env, stdout=log, stderr=subprocess.STDOUT, timeout=300)
        if result.returncode:
            raise ValueError(log_path.read_text(errors="replace")[-4000:])
    if sha(OBSERVER) != observer_hash:
        raise ValueError("Observer source changed during build")
    executable = out / "dosbox-x.exe"
    receipt = out / "observer-build.json"
    write_json(receipt, dict(schema=SCHEMA, executable=str(executable), sha256=sha(executable),
                             scope="DOSBox-X V3 event admission and read-only state spans",
                             inputs={str(path): sha(path) for path in
                                     [source, OBSERVER, checkpoint, Path(__file__), compiler_log, linker_log,
                                      *sorted(obj.glob("*.obj"))]}))
    print(receipt)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, required=True)
    build(parser.parse_args().out)
