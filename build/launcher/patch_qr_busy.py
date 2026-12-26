"""Worker IPC for QR zoom: query busy (8), force the next thumbnail redraw (9)."""
from pathlib import Path
import struct,subprocess,tempfile
TAG=b'QRBUSY02'
HOOKS=(0x3a0c,0x3e38)

def remove_patch(data):
 from patch_ecs_qr_pen import remove_patch as remove_pen
 data=remove_pen(data)
 from patch_thumbnail_publish import remove_patch as remove_publish
 data=remove_publish(data)
 end=32+struct.unpack_from('>I',data,28)[0]*4
 tag=data[end-12:end-4]
 if tag not in (b'QRBUSY01',TAG):return data
 base=struct.unpack_from('>I',data,end-4)[0]
 out=bytearray(data[:32+base]+data[end:])
 for i,address in enumerate(HOOKS[:1] if tag==b'QRBUSY01' else HOOKS):
  out[32+address:32+address+4]=data[32+base+i*4:32+base+i*4+4]
 for at in (20,28):struct.pack_into('>I',out,at,base//4)
 return bytes(out)

def patch(data,assembler='/tmp/avs-search-vasm/vasmm68k_mot'):
 from patch_thumbnail_publish import remove_patch as remove_publish
 if remove_publish(data)!=data:return data # already wrapped around QRBUSY02
 end=32+struct.unpack_from('>I',data,28)[0]*4
 if data[end-12:end-4]==TAG:return data
 data=remove_patch(data);end=32+struct.unpack_from('>I',data,28)[0]*4
 base=end-32;original=[];args=[]
 for address,define,expected in zip(HOOKS,('OLD_COMMAND','OLD_WORKER'),('7006b085','202dffe4')):
  old=data[32+address:32+address+4];original.append(old)
  if old[:2]==bytes.fromhex('6000'):
   target=address+2+struct.unpack_from('>h',old,2)[0]
   args.append(f'-D{define}={target}')
  elif old!=bytes.fromhex(expected):raise ValueError('Unknown helper hook at '+hex(address))
 with tempfile.TemporaryDirectory() as tmp:
  output=Path(tmp)/'busy.bin'
  subprocess.run([assembler,'-Fbin','-m68000','-quiet',f'-DPATCH_BASE={base+8}',*args,'-o',str(output),str(Path(__file__).with_name('qr_busy.s'))],check=True)
  blob=bytearray(output.read_bytes());entries=struct.unpack_from('>3I',blob)
  struct.pack_into('>I',blob,len(blob)-4,base)
 out=bytearray(data[:end]+b''.join(original)+blob+data[end:])
 for at in (20,28):struct.pack_into('>I',out,at,(base+8+len(blob))//4)
 for address,entry in zip(HOOKS,entries):
  out[32+address:32+address+4]=struct.pack('>Hh',0x6000,base+8+entry-address-2)
 return bytes(out)
