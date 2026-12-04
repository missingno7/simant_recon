"""Read-only census of selected shipped kind-0 resources; outputs stay beside this file."""
import argparse
import hashlib
import json
from pathlib import Path
import struct
import sys

sys.dont_write_bytecode = True
ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / 'portable/tests/native_database'))
from resource_fixture_logic import lzss_payload

IDS = [0x12, 0x13, 0x15, 5, 0x18, 2, 3, 4, 10, 11, 0x17, 0x1a,
       0x1b, 0x1d, 0x1e, 0x1f, 0x21, 0x16]
TYPE_NAMES = {0:'filled outlined rectangle',1:'invisible hit/layout region',2:'filled rectangle',
              4:'list',5:'text button',6:'picture',7:'vertical slider',8:'vertical slider',
              9:'text',12:'title',13:'two-state picture button',15:'outline',
              16:'formatted text',17:'formatted text button',18:'formatted title',
              19:'horizontal outline',20:'vertical outline',21:'horizontal fill/outline',
              22:'vertical fill/outline'}

def extract(assets):
    ndx = (assets/'HCEGANT.NDX').read_bytes()
    dat = (assets/'HCEGANT.DAT').read_bytes()
    records = {}
    for i in range(struct.unpack_from('<H', ndx)[0]):
        off, ident, kind, flags = struct.unpack_from('<IhBB', ndx, 20+i*8)
        off += 14
        length = struct.unpack_from('<H', dat, off+6)[0]
        raw = dat[off+10:off+10+length]
        assert len(raw) == length
        if length and flags & 1:
            if flags & 4:
                raw = b'\xff\xff' + raw
            else:
                raw = lzss_payload(raw[2:], struct.unpack_from('<H', raw)[0])
        records[ident,kind] = raw
    windows = []
    for ident in IDS:
        raw = records[ident,0]
        count = struct.unpack_from('<H', raw, 12)[0]
        pos = 44+count*4
        objects = []
        for i in range(count):
            size = struct.unpack_from('<H', raw, pos+34)[0]
            assert size >= 40 and pos+size <= len(raw), (ident, i, pos, size, len(raw))
            obj = raw[pos:pos+size]
            typ = obj[33]
            o = dict(code=f'0x{ident*256+i:04X}', type=typ, type_name=TYPE_NAMES.get(typ,'unknown'),
                     resource_offset=pos, record_bytes=size,
                     flags=f'0x{struct.unpack_from("<H",obj,36)[0]:04X}',group=obj[32],
                     palette=obj[38], selected_palette=obj[39],
                     layout=list(struct.unpack_from('<4h',obj,8)),
                     operands=list(struct.unpack_from('<4h',obj,16)),
                     modes=list(struct.unpack_from('<4h',obj,24)))
            if typ==6: o['picture'] = struct.unpack_from('<h',obj,40)[0]
            if typ==13:
                o['selected_picture'],o['normal_picture'] = struct.unpack_from('<2h',obj,40)
            if typ in [5,9,12,16,17,18]:
                textoff=46 if typ>=16 else 42
                o['text'] = obj[textoff:].split(b'\x00',1)[0].decode('mac_roman')
                o['font'] = obj[40]
            objects.append(o)
            pos += size
        assert pos == len(raw), (ident, pos,len(raw))
        windows.append(dict(id=f'0x{ident*256:04X}',kind=0,resource_id=ident,
                            flags=f'0x{struct.unpack_from("<H",raw,28)[0]:04X}',
                            count=count,objects=objects))
    return dict(assets=str(assets),inputs={n:hashlib.sha256((assets/n).read_bytes()).hexdigest()
                  for n in ['HCEGANT.NDX','HCEGANT.DAT']},
                parser_evidence=['src/window/object_geometry.c:42','include/obj.h:11',
                                 'portable/tests/native_database/resource_fixture_logic.py:13'],
                windows=windows)

if __name__ == '__main__':
    ap = argparse.ArgumentParser()
    ap.add_argument('--assets', type=Path, default=Path('D:/Prog/simant_recon/build/current/portable/runtime-assets'))
    args = ap.parse_args()
    result = extract(args.assets)
    (Path(__file__).parent/'object-records.json').write_text(json.dumps(result,indent=2)+'\n',encoding='utf-8')
    for w in result['windows']:
        print(w['id'],w['flags'],w['count'])
        for o in w['objects']:
            print(' ',o['code'],o['type'],o['flags'],'g'+str(o['group']),
                  {k:o[k] for k in ['picture','selected_picture','normal_picture','text'] if k in o})
