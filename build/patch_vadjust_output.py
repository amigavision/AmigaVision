#!/usr/bin/env python3
"""Add output-profile PAL framing to the verified avs-vadjust executable."""
from pathlib import Path
import struct
import subprocess
import tempfile

TAG = b'AVSOUT01'
SITE = 0x442
ORIGINAL = bytes.fromhex('61000010')

def remove_patch(data):
    size = struct.unpack_from('>I', data, 28)[0]*4
    end = 32+size
    if data[end-12:end-4] != TAG:
        return data
    old_size = struct.unpack_from('>I', data, end-4)[0]
    result = bytearray(data[:32+old_size]+data[end:])
    result[32+SITE:32+SITE+4] = ORIGINAL
    for offset in (20,28): struct.pack_into('>I', result, offset, old_size//4)
    return bytes(result)

def patch(data, assembler='/tmp/av-resolution-assembler/vasmm68k_mot'):
    original = remove_patch(data)
    size = struct.unpack_from('>I', original, 28)[0]*4
    if original[32+SITE:32+SITE+4] != ORIGINAL:
        raise ValueError('Unknown native record-write call')
    with tempfile.TemporaryDirectory() as tmp:
        output = Path(tmp)/'output.bin'
        subprocess.run([assembler,'-quiet','-m68000','-Fbin',f'-DPATCH_BASE={size}',
                        f'-DORIGINAL_SIZE={size}','-o',str(output),
                        str(Path(__file__).with_name('vadjust_output.s'))],check=True)
        code = output.read_bytes()
    result = bytearray(original[:32+size]+code+original[32+size:])
    result[32+SITE:32+SITE+4] = struct.pack('>Hh',0x6100,size-SITE-2)
    for offset in (20,28): struct.pack_into('>I', result, offset, (size+len(code))//4)
    return bytes(result)

if __name__=='__main__':
    import argparse
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('binary',type=Path)
    parser.add_argument('--assembler',default='/tmp/av-resolution-assembler/vasmm68k_mot')
    args=parser.parse_args()
    args.binary.write_bytes(patch(args.binary.read_bytes(),args.assembler))
