"""Prepare an expired human speech flag in a normal DOS Full Game save."""

import argparse
from pathlib import Path

from oracle.fixtures import with_words
from oracle.snapshot import records


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("base", type=Path)
    parser.add_argument("out", type=Path)
    args = parser.parse_args()
    state = with_words(args.base.read_bytes(), {
        "BoyMessOn": 1, "BoyMsgOffset": 0, "BoyHere": 1,
        "BoyFrame": 0, "NodeNum": 38, "NodeCnt": 0,
    })
    offset, length, _ = records()["BoyMsgCnt"]
    if length != 4:
        raise ValueError("Unexpected DOS BoyMsgCnt save extent")
    state[offset:offset + length] = bytes(length)
    args.out.parent.mkdir(parents=True, exist_ok=True)
    with args.out.open("xb") as file:
        file.write(state)


if __name__ == "__main__":
    main()
