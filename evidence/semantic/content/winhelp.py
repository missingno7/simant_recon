"""Index the shipped WinHelp file. Keep identifiers and digests, never body text.

This reader is for SIMANT.HLP's uncompressed 2 KiB topic blocks and phrase
table. It neither renders topics nor follows links in a running viewer.
"""
import hashlib
import re
import struct


def require(condition, reason):
    if not condition:
        raise ValueError(f"SIMANT.HLP: {reason}")


def word(data, pos):
    return struct.unpack_from("<H", data, pos)[0]


def dword(data, pos):
    return struct.unpack_from("<I", data, pos)[0]


def stream(data, offset):
    reserved, used, flags = struct.unpack_from("<IIB", data, offset)
    require(used + 9 <= reserved <= len(data) - offset, "stream extent")
    return data[offset + 9:offset + 9 + used]


def leaves(tree):
    """Follow the leaf chain, skipping internal nodes and unused page tails."""
    size = word(tree, 4)
    require(word(tree, 0) == 0x293b and len(tree) == 38 + word(tree, 30) * size,
            "B-tree header")
    page, previous, count = 0, 0xffff, 0
    seen = set()
    while page != 0xffff:
        require(page not in seen and page < word(tree, 30), "leaf chain")
        seen.add(page)
        pos = 38 + page * size
        free, entries, back, following = struct.unpack_from("<4H", tree, pos)
        require(back == previous and free <= size - 8, "leaf header")
        count += entries
        yield tree[pos + 8:pos + size - free], entries
        previous, page = page, following
    require(count == dword(tree, 34), "B-tree entry count")


def directory(data):
    require(dword(data, 0) == 0x35f3f and dword(data, 12) == len(data), "header")
    files = {}
    for leaf, count in leaves(stream(data, dword(data, 4))):
        pos = 0
        for _ in range(count):
            end = leaf.index(0, pos)
            name = leaf[pos:end].decode("ascii")
            require(name not in files, "duplicate directory entry")
            files[name] = stream(data, dword(leaf, end + 1))
            pos = end + 5
        require(pos == len(leaf), "directory length")
    return files


def titles(files):
    result = {}
    for leaf, count in leaves(files["|TTLBTREE"]):
        pos = 0
        for _ in range(count):
            offset = dword(leaf, pos)
            end = leaf.index(0, pos + 4)
            require(offset not in result, "duplicate title offset")
            result[offset] = leaf[pos + 4:end]
            pos = end + 1
        require(pos == len(leaf), "title leaf length")
    return result


def keywords(files, offsets):
    data = files["|KWDATA"]
    total = 0
    positions = []
    for leaf, count in leaves(files["|KWBTREE"]):
        pos = 0
        for _ in range(count):
            end = leaf.index(0, pos)
            n, start = struct.unpack_from("<HI", leaf, end + 1)
            positions.extend(range(start, start + n * 4, 4))
            pos = end + 7
        total += count
        require(pos == len(leaf), "keyword leaf length")
    require(sorted(positions) == list(range(0, len(data), 4)), "keyword reference coverage")
    require(all(dword(data, p) in offsets for p in positions), "keyword target")
    return total, len(positions)


def expand(data, phrases):
    result = bytearray()
    pos = 0
    while pos < len(data):
        code = data[pos]
        pos += 1
        if 1 <= code <= 15:
            index = (code - 1) * 256 + data[pos]
            pos += 1
            result.extend(phrases[index >> 1])
            if index & 1:
                result.append(32)
        else:
            result.append(code)
    return bytes(result)


def topic_records(files):
    table = files["|Phrases"]
    require(word(table, 2) == 256, "phrase base")
    starts = [4 + word(table, 4 + 2 * i) for i in range(word(table, 0) + 1)]
    phrases = [table[a:b] for a, b in zip(starts, starts[1:])]
    data = files["|TOPIC"]
    pos, previous = 12, 0
    while pos < len(data):
        size, length, back, step, skip, kind = struct.unpack_from("<5IB", data, pos)
        require(back == previous and 21 <= skip <= size <= step, "topic record links")
        # step includes padding and intervening block headers. size excludes
        # both. No record in this file spans more than two blocks.
        boundary = (pos // 2048 + 1) * 2048
        record = data[pos:min(boundary, pos + size)]
        if len(record) < size:
            remaining = size - len(record)
            require(remaining <= 2036 and pos + size + 12 <= pos + step, "block crossing")
            record += data[boundary + 12:boundary + 12 + remaining]
        text = record[skip:]
        if len(text) < length:
            text = expand(text, phrases)
        require(len(record) == size and len(text) == length, f"expanded length at {pos}")
        yield pos, kind, text
        pos, previous = pos + step, step
    require(pos == len(data), "topic extent")


def index(data):
    files = directory(data)
    tree = titles(files)
    mapping = files["|CTXOMAP"]
    contexts = {offset: code for code, offset in struct.iter_unpack("<II", mapping[2:])}
    require(len(contexts) == word(mapping, 0) == len(set(contexts.values()))
            and contexts.keys() <= tree.keys(), "context mapping")
    keys, refs = keywords(files, tree)
    topics = []
    empty = []
    bodies = {}
    current = None
    for offset, kind, text in topic_records(files):
        if kind == 2:
            if not text:
                empty.append(offset)
                current = None
                continue
            require(tree.get(offset) == text, f"title tree mismatch at {offset}")
            match = re.fullmatch(r"(.+) \(id=0x([0-9a-f]+)\)", text.decode("cp1252"))
            require(match, f"title identifier at {offset}")
            current = offset
            topics.append(dict(id=int(match[2], 16), title=match[1], context=contexts.get(offset), offset=offset))
            bodies[offset] = []
        else:
            require(kind == 1 and current is not None, f"orphan body at {offset}")
            bodies[current].append(text)
    require(list(bodies) == list(tree), "title coverage")
    for topic in topics:
        parts = bodies[topic["offset"]]
        body = b"".join(parts).decode("cp1252").encode("utf-8")
        topic.update(records=len(parts), bytes=len(body), sha256=hashlib.sha256(body).hexdigest())
    return dict(keywords=keys, keyword_references=refs, empty_headers=empty, topics=topics)
