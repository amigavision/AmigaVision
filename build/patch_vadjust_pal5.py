#!/usr/bin/env python3
"""Align native square PAL5x captures without clipping either edge."""
from pathlib import Path
import struct


def patch(data):
    # Native set(): d4=left, d3=end; 28(a5)=NTSC timing, -8(a5)=scale.
    original = bytes.fromhex('200406800000000c2800200306800000000c2600')
    prior = bytes.fromhex(
        'b8bc0000009866144aad001c660e0cad00000005fff8660420034e75'
        '2004d0bc0000000c28002003d0bc0000000c26004e75')
    stub = bytes.fromhex(
        'b8bc0000009866184aad001c66120cad00000005fff86608548454832003'
        '4e752004d0bc0000000c28002003d0bc0000000c26004e75')
    site = 0x3a2
    if data[32+site:32+site+2] == b'\x61\x00' and stub in data:
        return data
    if struct.unpack_from('>I', data, 24)[0] != 0x3e9:
        raise ValueError('Expected one native code hunk')
    if data[32+site:32+site+2] == b'\x61\x00':
        size = struct.unpack_from('>I', data, 28)[0] * 4
        target = site + 2 + struct.unpack_from('>h', data, 32+site+2)[0]
        old = prior + bytes((-len(prior)) % 4)
        if target + len(old) != size or data[32+target:32+size] != old:
            raise ValueError('Unknown prior PAL5x patch')
        restored = bytearray(data[:32+target] + data[32+size:])
        for offset in (20, 28):
            struct.pack_into('>I', restored, offset, target//4)
        restored[32+site:32+site+len(original)] = original
        data = bytes(restored)
    if data[32+site:32+site+len(original)] != original:
        raise ValueError('Unknown native horizontal-offset instructions')
    size = struct.unpack_from('>I', data, 28)[0] * 4
    extra = stub + bytes((-len(stub)) % 4)
    result = bytearray(data[:32+size] + extra + data[32+size:])
    for offset in (20, 28):
        struct.pack_into('>I', result, offset, (size+len(extra))//4)
    result[32+site:32+site+len(original)] = (
        b'\x61\x00' + struct.pack('>h', size-site-2) + b'\x4e\x71'*8)
    return bytes(result)


if __name__ == '__main__':
    import argparse
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('binary', type=Path)
    args = parser.parse_args()
    args.binary.write_bytes(patch(args.binary.read_bytes()))
