#!/usr/bin/env python3
"""Give the launcher's one-row blank pointer a complete Chip RAM sprite."""
from pathlib import Path
import struct

POINTER_ALLOC = 0x8af2
POINTER_CALL = 0x8b42
POINTER_SETUP = 0x8b22
# Two control words, two one-row image words, two terminating zero words.
POINTER_BYTES = 12
ALLOC_CONTEXT = bytes.fromhex('2f3c000100024eb90000a2f64fef0008')
SET_POINTER_CONTEXT = bytes.fromhex(
    '70012f40000070012f40000470002f40000870002f40000c'
    '2c6cffd04cdf030f4eaefef24cdf0008')


def patch(data):
    if len(data) < 32 or struct.unpack_from('>I', data)[0] != 0x3f3:
        raise ValueError('Expected a launcher HUNK executable')
    start = 32 + POINTER_ALLOC
    if data[start:start+2] != bytes.fromhex('4878'):
        raise ValueError('Unknown blank-pointer size argument')
    size = struct.unpack_from('>H', data, start+2)[0]
    if size not in (4, POINTER_BYTES):
        raise ValueError(f'Unknown blank-pointer allocation size: {size}')
    if data[start+4:start+4+len(ALLOC_CONTEXT)] != ALLOC_CONTEXT:
        raise ValueError('Unknown blank-pointer Chip RAM allocation call')
    call_start = 32 + POINTER_SETUP
    if data[call_start:call_start+len(SET_POINTER_CONTEXT)] != SET_POINTER_CONTEXT:
        raise ValueError('Unknown one-row SetPointer call')
    result = bytearray(data)
    struct.pack_into('>H', result, start+2, POINTER_BYTES)
    return bytes(result)


if __name__ == '__main__':
    import argparse
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('menus', type=Path, nargs='+')
    args = parser.parse_args()
    for path in args.menus:
        path.write_bytes(patch(path.read_bytes()))
