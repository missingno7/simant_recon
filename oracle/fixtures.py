"""Prepare deliberately constructed saves for the directed DOS replays."""
import argparse
from pathlib import Path

from dos.run import observation_path

from . import decode
from .snapshot import records

YARD_WORDS = {
    "RainOn": 1, "RainCnt": 85,
    "SwarmCntB": 1, "SwarmCntR": 1, "QueenStorageB": 2, "QueenStorageR": 2,
    "SwarmDelayB": 200, "SwarmDelayR": 200,
    "CatOn": 1, "CatX": 300, "CatY": 25, "CatDir": 2, "CatCycle": 0, "CatFrame": 1,
}
SWARM_COORDINATES = ("SwarmXB", "SwarmYB", "SwarmXR", "SwarmYR")


def with_words(source, words):
    decode.save_records(source)
    result = bytearray(source)
    layout = records()
    for name, value in words.items():
        offset, length, size = layout[name]
        if length != 2 or size != 2:
            raise ValueError(f"Unexpected DOS save extent for {name}")
        result[offset:offset + 2] = value.to_bytes(2, "little")
    return result


def yard_fixture(source):
    result = with_words(source, YARD_WORDS)
    layout = records()
    for name in SWARM_COORDINATES:
        offset, length, size = layout[name]
        if length != 50 or size != 1:
            raise ValueError(f"Unexpected DOS swarm coordinate extent for {name}")
        result[offset] = 0
    return bytes(result)


def spider_fixture(source):
    result = with_words(source, {"MeSMode": 6})
    offset, length, size = records()["OptionStates"]
    if length != 12 or size != 2:
        raise ValueError("Unexpected DOS options extent")
    result[offset + 10:offset + 12] = b"\x01\x00"
    return bytes(result)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("input", type=Path)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--kind", choices=("yard", "spider"), default="yard")
    args = parser.parse_args()
    out = observation_path(args.out)
    prepare = yard_fixture if args.kind == "yard" else spider_fixture
    result = prepare(args.input.read_bytes())
    out.parent.mkdir(parents=True, exist_ok=True)
    with out.open("xb") as file:
        file.write(result)


if __name__ == "__main__":
    main()
