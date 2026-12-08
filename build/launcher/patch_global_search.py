#!/usr/bin/env python3
"""Native search page, bounded result caches, and the large QR view toggle."""
from pathlib import Path
import struct,subprocess,tempfile
from patch_parent_label import relocations,relocation_tail
TAG=b'AVSSRC26'
TAGS=(b'AVSSRCH1',b'AVSSRCH2',b'AVSSRCH3',b'AVSSRCH4',b'AVSSRCH5',b'AVSSRCH6',b'AVSSRCH7',b'AVSSRCH8',b'AVSSRCH9',b'AVSSRC10',b'AVSSRC11',b'AVSSRC12',b'AVSSRC13',b'AVSSRC14',b'AVSSRC15',b'AVSSRC16',b'AVSSRC17',b'AVSSRC18',b'AVSSRC19',b'AVSSRC20',b'AVSSRC21',b'AVSSRC22',b'AVSSRC23',b'AVSSRC24',b'AVSSRC25',TAG)
RAW_TABLE_PREFIX=bytes.fromhex('00313233343536373839300000000000')
META_SIZE=172

def slash_offset(data,end):
    matches=[i for i in range(32,end-64) if data[i:i+16]==RAW_TABLE_PREFIX]
    if len(matches)!=1:raise ValueError('Unknown native raw-key table')
    return matches[0]+0x3a

def records(meta,tag):
    result=[(struct.unpack_from('>I',meta,0)[0],meta[4:8]),
            (struct.unpack_from('>I',meta,8)[0],meta[12:20]),
            (struct.unpack_from('>I',meta,20)[0],meta[24:32])]
    if tag in (b'AVSSRCH3',b'AVSSRCH4',b'AVSSRCH5',b'AVSSRCH6',b'AVSSRCH7',b'AVSSRCH8',b'AVSSRCH9',b'AVSSRC10',b'AVSSRC11',b'AVSSRC12',b'AVSSRC13',b'AVSSRC14',b'AVSSRC15',b'AVSSRC16',b'AVSSRC17',b'AVSSRC18',b'AVSSRC19',b'AVSSRC20',b'AVSSRC21',b'AVSSRC22',b'AVSSRC23',b'AVSSRC24',b'AVSSRC25',TAG):
        result += [(struct.unpack_from('>I',meta,32)[0],meta[36:42]),
                   (struct.unpack_from('>I',meta,42)[0],meta[46:54]),
                   (struct.unpack_from('>I',meta,54)[0],meta[58:62])]
    if tag in (b'AVSSRCH4',b'AVSSRCH5',b'AVSSRCH6',b'AVSSRCH7',b'AVSSRCH8',b'AVSSRCH9',b'AVSSRC10',b'AVSSRC11',b'AVSSRC12',b'AVSSRC13',b'AVSSRC14',b'AVSSRC15',b'AVSSRC16',b'AVSSRC17',b'AVSSRC18',b'AVSSRC19',b'AVSSRC20',b'AVSSRC21',b'AVSSRC22',b'AVSSRC23',b'AVSSRC24',b'AVSSRC25',TAG):
        result += [(struct.unpack_from('>I',meta,64)[0],meta[68:74]),
                   (struct.unpack_from('>I',meta,74)[0],meta[78:84])]
        address=struct.unpack_from('>I',meta,84)[0]
        if address: result.append((address,meta[88:92]))
    if tag in (b'AVSSRCH8',b'AVSSRCH9',b'AVSSRC10',b'AVSSRC11',b'AVSSRC12',b'AVSSRC13',b'AVSSRC14',b'AVSSRC15',b'AVSSRC16',b'AVSSRC17',b'AVSSRC18',b'AVSSRC19',b'AVSSRC20',b'AVSSRC21',b'AVSSRC22',b'AVSSRC23',b'AVSSRC24',b'AVSSRC25',TAG):
        result += [(struct.unpack_from('>I',meta,96)[0],meta[100:106]),
                   (struct.unpack_from('>I',meta,106)[0],meta[110:118]),
                   (struct.unpack_from('>I',meta,118)[0],meta[122:130])]
    if tag in (b'AVSSRC11',b'AVSSRC12',b'AVSSRC13',b'AVSSRC14',b'AVSSRC15',b'AVSSRC16',b'AVSSRC17',b'AVSSRC18',b'AVSSRC19',b'AVSSRC20',b'AVSSRC21',b'AVSSRC22',b'AVSSRC23',b'AVSSRC24',b'AVSSRC25',TAG):
        result += [(struct.unpack_from('>I',meta,132)[0],meta[136:142]),
                   (struct.unpack_from('>I',meta,142)[0],meta[146:154])]
    if tag in (b'AVSSRC24',b'AVSSRC25',TAG):
        result.append((struct.unpack_from('>I',meta,156)[0],meta[160:164]))
    if tag in (b'AVSSRC25',TAG):
        result.append((struct.unpack_from('>I',meta,164)[0],meta[168:172]))
    return result

def remove_patch(data):
    end=32+struct.unpack_from('>I',data,28)[0]*4;tag=data[end-12:end-4]
    if tag not in TAGS:return data
    size=struct.unpack_from('>I',data,end-4)[0]
    hooks=records(data[32+size:32+size+META_SIZE],tag)
    offsets=relocations(data[end:])
    for address,original in hooks:
        if len(original)>=6:offsets.remove(address+2)
    out=bytearray(data[:32+size]+relocation_tail(offsets))
    for address,original in hooks:out[32+address:32+address+len(original)]=original
    for off in (20,28):struct.pack_into('>I',out,off,size//4)
    if tag in (b'AVSSRCH2',b'AVSSRCH3',b'AVSSRCH4',b'AVSSRCH5',b'AVSSRCH6',b'AVSSRCH7',b'AVSSRCH8',b'AVSSRCH9',b'AVSSRC10',b'AVSSRC11',b'AVSSRC12',b'AVSSRC13',b'AVSSRC14',b'AVSSRC15',b'AVSSRC16',b'AVSSRC17',b'AVSSRC18',b'AVSSRC19',b'AVSSRC20',b'AVSSRC21',b'AVSSRC22',b'AVSSRC23',b'AVSSRC24',b'AVSSRC25',TAG):out[slash_offset(out,32+size)]=0
    return bytes(out)

def patch(data,assembler='/tmp/avs-search-vasm/vasmm68k_mot'):
    end=32+struct.unpack_from('>I',data,28)[0]*4;size=end-32
    if data[end-12:end-4]==TAG:return data
    if data[end-12:end-4] in TAGS:
        data=remove_patch(data);end=32+struct.unpack_from('>I',data,28)[0]*4;size=end-32
    divider=data.find(b'AVSDIV14',32,end)
    if divider<0:raise ValueError('Expected current menu layout extension')
    base,parse_offset=struct.unpack_from('>2I',data,divider+8)
    parse=base+parse_offset
    action,paths,keys,leave,cleanup=0x4c08,0x6d54,0x5684,0x5656,0x90e6
    native=data[32+action:32+action+4]==bytes.fromhex('2a022006')
    def target(address):
        if data[32+address:32+address+2]!=bytes.fromhex('6000'):raise ValueError('Unknown branch at '+hex(address))
        return address+2+struct.unpack_from('>h',data,32+address+2)[0]
    old_action=action+4 if native else target(action)
    old_keys,old_leave,old_cleanup=[target(x) for x in (keys,leave,cleanup)]
    if data[32+parse:32+parse+8]!=bytes.fromhex('48e7c0c0206dffb4'):raise ValueError('Unknown cache parser')
    if data[32+paths:32+paths+8]!=bytes.fromhex('4e55000048e70300'):raise ValueError('Unknown path getter')
    if data[32+0x5286:32+0x528c]!=bytes.fromhex('2f0320442068'):
        raise ValueError('Unknown native launch path construction')
    display=base+struct.unpack_from('>I',data,32+base+5*4)[0]
    empty_signature=bytes.fromhex('2200e589207418000ca80000000400084e75')
    empty=data.find(empty_signature,32+base,divider)-32
    if empty<0:raise ValueError('Unknown selection normalization helper')
    if data[32+0x6dde:32+0x6de6]!=bytes.fromhex('4e55000048e70300'):raise ValueError('Unknown image loader')
    if data[32+0x6e40:32+0x6e48]!=bytes.fromhex('4e55ffdc2b48fff0'):raise ValueError('Unknown text loader')
    hooks=[(action,4),(parse,8),(paths,8),(keys,6),(leave,8),(cleanup,4)]
    viewport=data.find(b'AVSVIEW3',32,end)
    viewport_text=0
    if viewport>=0:
        vb=struct.unpack_from('>I',data,viewport+8)[0]
        signature=bytes.fromhex('226a00184eaeffc4')
        found=data.find(signature,32+vb,viewport)
        if found<0:raise ValueError('Unknown viewport Text call')
        viewport_text=found-32+4
    meta=b''.join(struct.pack('>I',a)+data[32+a:32+a+n] for a,n in hooks)+bytes(2)+b''.join(struct.pack('>I',a)+data[32+a:32+a+n] for a,n in [(0x5286,6),(display,6)])+struct.pack('>I',viewport_text)+(data[32+viewport_text:32+viewport_text+4] if viewport_text else bytes(4))+bytes(4)
    extra=[(empty,6),(0x6dde,8),(0x6e40,8)]
    meta += b''.join(struct.pack('>I',a)+data[32+a:32+a+n] for a,n in extra)+bytes(2)
    hooks += [(0x5286,6),(display,6)]
    destinations=[0,1,2,3,4,5,10,11]
    if viewport_text:
        hooks.append((viewport_text,4));destinations.append(11)
    hooks += extra
    destinations += [13,14,15]
    if data[32+0x5226:32+0x522c]!=bytes.fromhex('204420680008'):raise ValueError('Unknown launch serialization')
    if data[32+0x6540:32+0x6548]!=bytes.fromhex('4e55000048e70700'):raise ValueError('Unknown reload prologue')
    extra_return=[(0x5226,6),(0x6540,8)]
    meta += b''.join(struct.pack('>I',a)+data[32+a:32+a+n] for a,n in extra_return)+bytes(2)
    hooks += extra_return
    destinations += [20,21]
    mask_ready=0x699e
    mask_original=data[32+mask_ready:32+mask_ready+4]
    native_mask=mask_original==bytes.fromhex('20280010')
    if not native_mask and mask_original[:2]!=bytes.fromhex('6000'):
        raise ValueError('Unknown initial menu raster hook')
    old_mask=0x69a2 if native_mask else target(mask_ready)
    meta += struct.pack('>I',mask_ready)+mask_original
    hooks.append((mask_ready,4));destinations.append(30)
    screen_open=0x8a36
    screen_original=data[32+screen_open:32+screen_open+4]
    if screen_original!=bytes.fromhex('4eaefd9c'):
        raise ValueError('Unknown OpenScreenTagList call')
    meta += struct.pack('>I',screen_open)+screen_original
    hooks.append((screen_open,4));destinations.append(31)
    assert len(meta)==META_SIZE
    with tempfile.TemporaryDirectory() as temp:
        output=Path(temp)/'search.bin'
        subprocess.run([assembler,'-Fbin','-m68000','-quiet',f'-DPATCH_BASE={size+META_SIZE}',
                        f'-DOLD_ACTION={old_action}',f'-DOLD_PARSE={parse}',f'-DOLD_KEYS={old_keys}',
                        f'-DOLD_LEAVE={old_leave}',f'-DOLD_CLEANUP={old_cleanup}',
                        f'-DOLD_MASK_READY={old_mask}',
                        *(['-DNATIVE_MASK_READY=1'] if native_mask else []),
                        *(['-DNATIVE_ACTION=1'] if native else []),
                        '-I'+str(Path(__file__).parent.resolve())+'/', '-o',str(output),str(Path(__file__).with_name('global_search.s'))],check=True)
        blob=bytearray(output.read_bytes())
    entries=struct.unpack_from('>32I',blob);struct.pack_into('>I',blob,len(blob)-4,size)
    offsets=relocations(data[end:])+[address+2 for address,length in hooks if length>=6]
    out=bytearray(data[:end]+meta+blob+relocation_tail(offsets))
    for off in (20,28):struct.pack_into('>I',out,off,(size+META_SIZE+len(blob))//4)
    slash=slash_offset(data,end)
    if data[slash]!=0:raise ValueError('Unexpected native slash mapping')
    out[slash]=ord('/')
    for i,(address,length) in enumerate(hooks):
        destination=size+META_SIZE+entries[destinations[i]]
        if length==4:replacement=struct.pack('>Hh',0x6100 if address in (viewport_text,screen_open) else 0x6000,destination-(address+2))
        else:replacement=struct.pack('>HI',0x4ef9,destination)+bytes.fromhex('4e71')*((length-6)//2)
        out[32+address:32+address+length]=replacement
    return bytes(out)

if __name__=='__main__':
    import argparse
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('menu',type=Path)
    args=parser.parse_args();args.menu.write_bytes(patch(args.menu.read_bytes()))
