"""Execute the DBLPAL viewport centering wrapper using the real 68000 code."""
import struct
import unittest
from pathlib import Path
from machine68k import Machine, CPUType, Register as R
from patch_global_search import patch, remove_patch, META_SIZE

ROOT=Path(__file__).resolve().parents[2]


class ScreenCenterTests(unittest.TestCase):
 @classmethod
 def setUpClass(cls):
  cls.original=remove_patch((ROOT/'data/avs-highres/AVSMenu').read_bytes())
  cls.binary=patch(cls.original,assembler='/tmp/av-vasm/vasmm68k_mot')
  base=struct.unpack_from('>I',cls.original,28)[0]*4+META_SIZE
  cls.entry=base+struct.unpack_from('>I',cls.binary,32+base+31*4)[0]
 def run_center(self,mode,rectangle=(0,0,639,511),available=True):
  machine=Machine(CPUType.M68000,2048);mem,cpu=machine.mem,machine.cpu
  try:
   size=struct.unpack_from('>I',self.binary,28)[0]*4;mem.w_block(0,self.binary[32:32+size])
   intuition,tagptr,stack=0x90000,0x91000,0xa0000
   tags=[0x80000023,640,0x80000024,432,0x80000025,8,0x80000032,mode,0,0]
   original_tags=struct.pack('>10I',*tags);mem.w_block(tagptr,original_tags)
   mem.w16(intuition-474,0x4e75);mem.w16(intuition-612,0x4e75)
   mem.w32(stack,0xb0000);cpu.w_sp(stack);cpu.w_sr(0x2700)
   cpu.w32_reg(R.A0,0);cpu.w32_reg(R.A1,tagptr);cpu.w32_reg(R.A6,intuition)
   result={'queries':0,'returned':False}
   def hook(pc):
    if pc==0xb0000:
     result['returned']=True;cpu.w_pc(0xc0000);raise StopIteration()
    if pc==intuition-474:
     result['queries']+=1
     self.assertEqual(cpu.r32_reg(R.A0),0xa9004)
     self.assertEqual(cpu.r32_reg(R.D0),2)
     mem.w_block(cpu.r32_reg(R.A1),struct.pack('>4h',*rectangle))
     cpu.w32_reg(R.D0,int(available))
    elif pc==intuition-612:
     ptr=cpu.r32_reg(R.A1);result['original_tags']=ptr==tagptr;result['tags']={}
     for _ in range(20):
      tag,value=mem.r32(ptr),mem.r32(ptr+4);ptr+=8
      if tag==0:break
      if tag==2:ptr=value;continue
      result['tags'][tag]=value
     if 0x80000033 in result['tags']:
      result['clip']=struct.unpack('>4h',bytes(mem.r_block(result['tags'][0x80000033],8)))
     cpu.w32_reg(R.D0,0x123456)
   cpu.set_instr_hook_callback(hook);cpu.w_pc(self.entry)
   try:cpu.execute(100000)
   except StopIteration:pass
   self.assertTrue(result['returned']);self.assertEqual(cpu.r32_reg(R.D0),0x123456)
   self.assertEqual(bytes(mem.r_block(tagptr,len(original_tags))),original_tags)
   return result
  finally:machine.cleanup()
 def test_dblpal_centers_existing_bitmap_without_changing_dimensions(self):
  result=self.run_center(0xa9004)
  self.assertEqual(result['queries'],1)
  self.assertEqual(result['tags'][0x8000003f],1)
  self.assertEqual(result['tags'][0x80000021],0)
  self.assertEqual(result['tags'][0x80000022],44)
  self.assertEqual(result['clip'],(0,44,639,475))
  self.assertEqual(result['tags'][0x80000023],640)
  self.assertEqual(result['tags'][0x80000024],432)
  self.assertEqual(result['tags'][0x80000032],0xa9004)
 def test_centering_respects_configured_overscan_origin(self):
  result=self.run_center(0xa9004,rectangle=(12,20,651,531))
  self.assertEqual(result['clip'],(12,64,651,495))
 def test_other_modes_keep_original_screen_options(self):
  for mode in (0x19004,0x19000,0x99004,0xa9000):
   with self.subTest(mode=mode):
    result=self.run_center(mode)
    self.assertEqual(result['queries'],0);self.assertTrue(result['original_tags'])
 def test_query_failure_keeps_original_screen_options(self):
  self.assertTrue(self.run_center(0xa9004,available=False)['original_tags'])
 def test_background_keeps_original_pixels_and_uses_dblpal(self):
  root=ROOT/'data/avs-highres';normal=(root/'Background-15kHz.iff').read_bytes()
  dblpal=(root/'Background-31kHz.iff').read_bytes();offset=dblpal.index(b'CAMG')+8
  self.assertEqual(struct.unpack_from('>I',dblpal,offset)[0],0xa9004)
  self.assertEqual(dblpal[:offset]+dblpal[offset+4:],normal[:offset]+normal[offset+4:])
 def test_patch_roundtrip(self):
  self.assertEqual(remove_patch(self.binary),self.original)
  self.assertEqual(patch(self.binary),self.binary)


if __name__=='__main__':unittest.main()
