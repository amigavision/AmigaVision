#!/usr/bin/env python3
"""Match avs-vadjust's fixed DBL records to the 640x432 launcher captures."""
from pathlib import Path
import struct
from make_vadjust import DBL_RECORDS


def arguments(key,left,end,top,bottom):
    return (b'\x2f\x3c'+struct.pack('>I',key)+
            b''.join(b'\x48\x78'+struct.pack('>H',v&65535) for v in (left,end,top,bottom)))


def patch(data):
    prior={0x021C8310:((145,1,0,-1),),
           0x02228310:((58,74,0,-1),(58,74,0,-12),(138,-6,58,-62),(138,-6,59,-61),(138,-6,60,-60))}
    for key,*values in DBL_RECORDS:
        new=arguments(key,*values)
        matches=[arguments(key,*old) for old in prior[key] if arguments(key,*old) in data]
        if data.count(new)==1 and not matches:
            continue
        if len(matches)!=1 or data.count(matches[0])!=1 or new in data:
            raise ValueError(f'Unknown or ambiguous native DBL record {key:08x}')
        data=data.replace(matches[0],new,1)
    return data


if __name__=='__main__':
    import argparse
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('binary',type=Path)
    args=parser.parse_args()
    args.binary.write_bytes(patch(args.binary.read_bytes()))
