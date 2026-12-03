#!/usr/bin/env python3
"""Contextual parent-row labels, using a relocated trampoline in the old label."""
from pathlib import Path
import struct,subprocess,tempfile
TAG=b'AVSPAR02'
TAGS=(b'AVSPAR01', TAG)
HOOK=0x2262
TRAMPOLINE=0x2e92
ORIGINAL=bytes.fromhex('41fa0c2e')

def relocations(tail):
    kind,count,target=struct.unpack_from('>3I',tail)
    if kind!=1004 or target!=0 or tail[12+count*4:]!=struct.pack('>2I',0,1010):
        raise ValueError('Unknown menu HUNK relocation layout')
    return list(struct.unpack_from('>'+str(count)+'I',tail,12))

def relocation_tail(offsets):
    return struct.pack('>'+str(len(offsets)+5)+'I',1004,len(offsets),0,*offsets,0,1010)

def remove_patch(data):
    from patch_global_search import remove_patch as remove_search
    data=remove_search(data)
    end=32+struct.unpack_from('>I',data,28)[0]*4
    if data[end-12:end-4] not in TAGS:return data
    size=struct.unpack_from('>I',data,end-4)[0]
    offsets=relocations(data[end:]);offsets.remove(TRAMPOLINE+2)
    result=bytearray(data[:32+size]+relocation_tail(offsets))
    for off in (20,28):struct.pack_into('>I',result,off,size//4)
    result[32+HOOK:32+HOOK+4]=ORIGINAL
    result[32+TRAMPOLINE:32+TRAMPOLINE+6]=b'< Back'
    return bytes(result)

def patch(data,assembler='/tmp/avs-parent-vasm/vasmm68k_mot'):
    end=32+struct.unpack_from('>I',data,28)[0]*4;size=end-32
    if data[end-12:end-4]==TAG:return data
    if data[end-12:end-4]==b'AVSPAR01':
        data=remove_patch(data)
        end=32+struct.unpack_from('>I',data,28)[0]*4;size=end-32
    if data[32+HOOK:32+HOOK+4]!=ORIGINAL or data[32+TRAMPOLINE:32+TRAMPOLINE+7]!=b'< Back\0':
        raise ValueError('Unknown native parent-row constructor')
    offsets=relocations(data[end:])
    if TRAMPOLINE+2 in offsets:raise ValueError('Parent trampoline relocation already present')
    with tempfile.TemporaryDirectory() as tmp:
        output=Path(tmp)/'parent.bin'
        subprocess.run([assembler,'-Fbin','-m68000','-quiet',f'-DPATCH_BASE={size}',
                        '-o',str(output),str(Path(__file__).with_name('parent_label.s'))],check=True)
        blob=output.read_bytes()
    result=bytearray(data[:end]+blob+relocation_tail(offsets+[TRAMPOLINE+2]))
    for off in (20,28):struct.pack_into('>I',result,off,(size+len(blob))//4)
    result[32+HOOK:32+HOOK+4]=struct.pack('>Hh',0x6100,TRAMPOLINE-(HOOK+2))
    result[32+TRAMPOLINE:32+TRAMPOLINE+6]=struct.pack('>HI',0x4ef9,size)
    return bytes(result)

if __name__=='__main__':
    import argparse
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('menu',type=Path);a=p.parse_args()
    a.menu.write_bytes(patch(a.menu.read_bytes()))
