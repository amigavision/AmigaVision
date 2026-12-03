"""Minimal search wrappers: slash navigation and full-path file aliases."""
import sys,struct,unittest
from pathlib import Path
from machine68k import Machine,CPUType,Register as R
sys.path.insert(0,str(Path(__file__).parent))
from patch_global_search import patch,remove_patch,META_SIZE
from patch_parent_label import relocations
ROOT=Path(__file__).resolve().parents[2]
class SearchTests(unittest.TestCase):
 def setUp(self):
  self.original=remove_patch((ROOT/'data/avs-highres/AVSMenu').read_bytes());self.data=patch(self.original)
  self.base=struct.unpack_from('>I',self.original,28)[0]*4+META_SIZE
  self.entries=[self.base+x for x in struct.unpack_from('>22I',self.data,32+self.base)]
  self.m=Machine(CPUType.M68000,2048);self.mem=self.m.mem;self.c=self.m.cpu
  self.mem.w_block(0,self.data[32:32+struct.unpack_from('>I',self.data,28)[0]*4])
  self.menu,self.nav,self.frame,self.globals=0x90000,0x91000,0x92000,0x93000
  self.stack=0xa0000;self.events=[];self.alloc=0xd0004
  self.mem.w32(self.menu+8,self.nav);self.mem.w32(self.nav+20,0x94000)
  self.mem.w32(0x94000,0x95000)
  self.mem.w32(self.globals-44,0xc0000)
  for a in (0x9cb2,0x9c10,0x9c4a,0xa114,0x9fce,0xc1000,0xc1100,0xc1200):self.mem.w16(a,0x4e75)
 def tearDown(self):self.m.cleanup()
 def string(self,address):
  result=bytearray()
  while self.mem.r8(address):result.append(self.mem.r8(address));address+=1
  return bytes(result)
 def estr(self,address,value,capacity=511):
  self.mem.w16(address-4,capacity);self.mem.w16(address-2,len(value));self.mem.w_block(address,value+b'\0')
 def run_code(self,entry,stop,arguments=()):
  self.c.w_sr(0x2700);self.c.w_sp(self.stack);self.c.w32_reg(R.A4,self.globals);self.c.w32_reg(R.A5,self.frame)
  self.mem.w32(self.stack,0xb0000)
  for i,arg in enumerate(arguments):self.mem.w32(self.stack+4+i*4,arg)
  self.c.w_pc(entry)
  reached=[]
  def hook(pc):
   sp=self.c.r_sp()
   if pc==stop:
    reached.append(True);self.c.w_pc(0xf0000);raise StopIteration()
   if pc==0xc6000-198:
    size=self.c.r32_reg(R.D0);self.allocations.append(size)
    self.c.w32_reg(R.D0,0x120000 if len(self.allocations)==1 else 0x180000)
   elif pc==0xc6000-210:self.frees.append((self.c.r32_reg(R.A1),self.c.r32_reg(R.D0)))
   elif pc==0xc0000-30:self.c.w32_reg(R.D0,1)
   elif pc==0xc0000-42:
    self.mem.w_block(self.c.r32_reg(R.D2),self.database);self.c.w32_reg(R.D0,len(self.database));self.reads+=1
   elif pc==0xc0000-48:
    size=self.c.r32_reg(R.D3);self.writes.append(bytes(self.mem.r_block(self.c.r32_reg(R.D2),size)))
    self.c.w32_reg(R.D0,size)
   elif pc==0xc9000-240:
    rp=self.c.r32_reg(R.A1);x=self.c.r32_reg(R.D0);y=self.c.r32_reg(R.D1)
    self.moves.append((rp,x,y));self.mem.w16(rp+36,x);self.mem.w16(rp+38,y)
   elif pc==0xc9000-60:
    rp=self.c.r32_reg(R.A1);length=self.c.r32_reg(R.D0)
    self.drawn_text.append((rp,bytes(self.mem.r_block(self.c.r32_reg(R.A0),length))))
    self.mem.w16(rp+36,self.mem.r16(rp+36)+length*7)
   elif pc==0xc9000-342:self.pens.append((self.c.r32_reg(R.A1),self.c.r32_reg(R.D0)))
   elif pc==0xc9000-306:self.fills.append((self.c.r32_reg(R.A1),tuple(self.c.r32_reg(r) for r in (R.D0,R.D1,R.D2,R.D3))))
   elif pc==0xc0000-306:self.cursor_rectangle=tuple(self.c.r32_reg(r) for r in (R.D0,R.D1,R.D2,R.D3))
   elif pc==0xc0000-120:self.c.w32_reg(R.D0,3)
   elif pc==0x9cb2:
    self.events.append('allocate');self.mem.w16(self.alloc-4,self.mem.r32(sp+4));self.c.w32_reg(R.D0,self.alloc)
   elif pc in (0x9c10,0x9c4a):
    n,src,dst=[self.mem.r32(sp+i) for i in (4,8,12)]
    value=self.string(src);value=value if n==0xffffffff else value[:n]
    if pc==0x9c4a:value=self.string(dst)+value
    capacity=self.mem.r16(dst-4)
    self.estr(dst,value[:capacity],capacity=capacity)
    # Native E helpers may clobber A2/A3. Don't accidentally rely on them.
    self.c.w32_reg(R.A2,0xdead0);self.c.w32_reg(R.A3,0xbeef0)
   elif pc==0xa114:self.events.append('free')
   elif pc==0x9fce:self.c.w32_reg(R.D0,len(self.database) if hasattr(self,'database') else 100)
   elif pc==0xc1000:self.events.append(('path',self.string(self.mem.r32(sp+4))))
   elif pc==0xc1100:
    self.events.append('reload');self.mem.w16(self.menu+36,0)
    self.mem.w16(self.menu+38,24);self.mem.w32(self.nav+16,102)
    for i in range(102):
     item=0x95100 if i==0 else 0x95000 if i==1 else 0x95200+(i-2)*16
     self.mem.w32(0x94000+i*4,item)
     self.mem.w32(item+8,4)
     if i==1:
      self.estr(0x97304,b'Search:');self.mem.w32(item,0x97304);self.mem.w32(item+4,7)
     if i>=2:
      name=0x100004+i*516;self.estr(name,b'AVS:\0');self.mem.w32(item,name)
      self.mem.w32(item+4,5<<16)

   elif pc==0xc1300:self.redraws.append((self.mem.r32(sp+8),self.mem.r32(sp+4)))
   elif pc==0xc1200:self.events.append(('cancel',self.mem.r32(sp+8)))
   elif pc==0xe0000-30:self.c.w32_reg(R.D0,0)
   elif pc==0xe0000-48:self.c.w32_reg(R.D0,getattr(self,'native_key',0x3a))
  self.c.set_instr_hook_callback(hook)
  try:self.m.execute(1000000)
  except StopIteration:pass
  self.assertTrue(reached)
 def prepare_io(self,rows=None):
  rows=rows or [b'QAVS:By Title.avs/A.avs/Agony\tAgony',b'QAVS:By Title.avs/S.avs/SWOS\tSensible World of Soccer',b'QAVS:By Title.avs/S.avs/Soccer\tSoccer Kid']
  self.database=b'\n'.join(rows)+b'\n'
  self.writes=[];self.allocations=[];self.frees=[];self.reads=0;self.fail_alloc=False
  self.native_key=0xff
  self.mem.w32(self.globals-520,0xe0000);self.mem.w16(0xe0000-48,0x4e75)
  self.state=self.entries[6]
  self.redraws=[];self.fills=[];self.pens=[];self.drawn_text=[];self.moves=[]
  self.mem.w32(self.globals-52,0xc9000)
  for offset in (-342,-306,-240,-60):self.mem.w16(0xc9000+offset,0x4e75)
  self.mem.w16(0xc1300,0x4e75)
  self.mem.w32(0x94000,0x95100);self.mem.w32(0x95100,0x97204)
  self.estr(0x97204,b'Search: ',capacity=9);self.mem.w32(0x95104,8);self.mem.w32(0x95108,4)
  self.mem.w32(0x97600+4,0x97700);self.mem.w8(0x97700+5,8)
  self.mem.w32(self.menu+16,0x97600)
  self.mem.w16(0x97400+60,7);self.mem.w16(0x97400+62,11)
  self.mem.w32(self.menu+24,0x97400);self.mem.w32(self.menu+20,0x97500)
  self.mem.w16(0x97500+20,14);self.mem.w16(0x97500+24,7);self.mem.w16(0x97500+26,11)
  self.mem.w16(self.menu+34,384);self.mem.w16(self.menu+32,224);self.mem.w16(self.menu+40,30);self.mem.w16(self.menu+44,7)
  self.mem.w32(self.globals-40,0xc6000)
  for offset in (-198,-210):self.mem.w16(0xc6000+offset,0x4e75)
  for offset in (-30,-36,-42,-48,-90,-120):self.mem.w16(0xc0000+offset,0x4e75)
  self.mem.w32(self.menu,0xc2000);self.mem.w32(0xc2000+40,0xc1100);self.mem.w32(0xc2000+28,0xc1300)
  self.mem.w32(self.nav,0xc3000);self.mem.w32(0xc3000+32,0xc1000)
  self.mem.w32(self.menu+4,0xc7000)
  self.mem.w32(self.nav+4,0xc7000);self.mem.w32(0xc7000+4,0xc8000)
  for offset,value in ((26,2),(38,236),(40,1),(44,0),(46,269),(48,294),(50,48),(52,7)):
   self.mem.w16(0xc7000+offset,value)
  self.mem.w_block(0xc8000,b'AVS:\0')
  self.mem.w32(self.menu+12,0xc4000);self.mem.w32(0xc4000,0xc5000);self.mem.w32(0xc5000+12,0xc1200)
 def action(self,action,char=0,raw=0xff):
  self.mem.w32(self.menu+46,char);self.mem.w32(self.state+8,raw)
  self.c.w32_reg(R.D4,self.menu);self.c.w32_reg(R.D6,action)
  old=0x4c0a+struct.unpack_from('>h',self.original,32+0x4c0a)[0]
  self.run_code(self.entries[0],old)
 def test_live_query_starts_at_three_characters_without_debounce(self):
  self.prepare_io();self.action(9,ord('/'),0x3a)
  self.assertEqual(self.mem.r32(self.state),1)
  for char in 'So':
   self.action(0);self.action(9,ord(char))
   self.assertEqual(self.mem.r32(self.state+20),0)
  self.action(0);self.action(9,ord('c'))
  self.assertEqual(self.mem.r32(self.state+20),0)
  self.action(0)
  self.assertEqual(self.mem.r32(self.state+20),2)
  self.assertIn(b'SSearch: ',self.writes[-1]);self.assertEqual(self.string(self.mem.r32(0x95100)),b'Search: Soc')
  self.action(8,raw=0x41)
  self.assertEqual(self.mem.r32(self.state+16),2);self.assertEqual(self.mem.r32(self.state+20),0)
  self.assertEqual(self.mem.r32(self.state+64),0)
  self.assertEqual(self.reads,1);self.assertEqual(len(self.allocations),2)
  self.action(8,raw=0x45)
  self.assertEqual(self.mem.r32(self.state),0);self.assertEqual(len(self.frees),2)
  self.assertIn(('path',b'AVS:'),self.events)
  self.action(5,raw=0x45);self.assertEqual(self.c.r32_reg(R.D6),0)
 def test_result_limit_and_no_per_title_allocations(self):
  self.prepare_io([b'QAVS:By Title.avs/Soccer'+str(i).encode()+b'\tSoccer '+str(i).encode() for i in range(100)])
  self.action(9,ord('/'))
  for char in 'soc':self.action(0);self.action(9,ord(char))
  for _ in range(4):self.action(0)
  self.assertEqual(self.mem.r32(self.state+20),100)
  self.assertEqual(self.writes[-1].splitlines()[0],b'102')
  self.assertEqual(len(self.allocations),2);self.assertLess(len(self.writes[-1]),12288)
 def test_empty_results_cannot_launch_and_exit_cleanup_is_idempotent(self):
  self.prepare_io();self.action(9,ord('/'))
  self.action(6);self.assertEqual(self.c.r32_reg(R.D6),0)
  old_leave=0x5658+struct.unpack_from('>h',self.original,32+0x5658)[0]
  self.run_code(self.entries[4],old_leave)
  self.assertEqual(len(self.frees),2);self.assertEqual(self.mem.r32(self.state),0)
  self.run_code(self.entries[4],old_leave);self.assertEqual(len(self.frees),2)
 def test_slash_reaches_native_action_decoder(self):
  self.mem.w32(self.globals-520,0xe0000)
  self.mem.w16(0xe0000-30,0x4e75);self.mem.w16(0xe0000-48,0x4e75)
  self.c.w32_reg(R.A0,self.menu)
  self.run_code(0x5666,0xb0000,(0,))
  self.assertEqual(self.c.r32_reg(R.D0),9)
  self.assertEqual(self.mem.r32(self.menu+46),ord('/'))
 def test_existing_separator_and_favorites_types_survive_parser_hook(self):
  for prefix,expected in ((b'S',4),(b'V',3),(b'D',1),(b'F',2)):
   self.estr(0x96004,prefix+b'Test\n');self.estr(0x97004,b'Test')
   self.mem.w32(self.frame-76,0x96004);self.mem.w32(self.frame-24,self.nav)
   self.mem.w32(self.nav+16,1);self.mem.w32(0x95000,0x97004)
   self.mem.w32(0x95000+8,2 if prefix==b'F' else 1)
   self.run_code(self.entries[1],0x25e0)
   self.assertEqual(self.mem.r32(0x95000+8),expected)
 def test_q_alias_owns_full_path_and_title_beyond_native_64_chars(self):
  source=b'AVS:Curated Games.avs/A very long category name.avs/Agony'
  title=b'Agony: A Searchable Full Title'
  line=source+b'\t'+title
  self.estr(0x96004,b'Q'+line+b'\n');self.estr(0x97004,b'old truncated name')
  self.mem.w32(self.frame-76,0x96004);self.mem.w32(self.frame-24,self.nav)
  self.mem.w32(self.nav+16,1);self.mem.w32(0x95000,0x97004)
  self.run_code(self.entries[1],0x25e0)
  self.assertEqual(self.string(self.mem.r32(0x95000)),source)
  self.assertEqual(self.mem.r32(0x95000+8),2)
  packed=self.mem.r32(0x95000+4)
  self.assertEqual(packed>>16,len(source)+1)
  self.assertEqual(self.string(self.alloc+len(source)+1),title)
  self.assertEqual(self.events,['allocate','free'])
  self.estr(0x98004,b'.run');self.estr(0x99004,b'')
  self.c.w32_reg(R.A0,self.menu)
  self.run_code(self.entries[2],0xb0000,(0x98004,0x99004))
  self.assertEqual(self.string(0x99004),source+b'.run')
 def test_launch_uses_original_source_and_query_row_cannot_launch(self):
  self.prepare_io();self.action(9,ord('/'))
  self.mem.w32(self.state+20,1);self.mem.w16(self.menu+36,0)
  self.action(6);self.assertEqual(self.c.r32_reg(R.D6),0)
  self.mem.w16(self.menu+36,2);self.mem.w32(0x94008,0x95000)
  source=b'AVS:By Title.avs/Agony'
  self.estr(0x97004,source);self.mem.w32(0x95000,0x97004)
  self.mem.w32(0x95004,(len(source)+1)<<16|5)
  self.mem.w32(0xc2000+24,self.entries[2])
  self.estr(0x99004,b'');self.c.w32_reg(R.D3,0x99004);self.c.w32_reg(R.D4,self.menu)
  self.run_code(0x5286,0x52d4)
  self.assertEqual(self.string(0x99004),source+b'.run')
 def test_cursor_draws_a_filled_block_and_preserves_normal_text(self):
  self.mem.w16(0xc0000-60,0x4e75);self.mem.w16(0xc0000-306,0x4e75)
  self.prepare_io();self.action(9,ord('/'))
  self.mem.w_block(self.mem.r32(0x95100),b'Search: Soc\0')
  self.mem.w16(0x97000+36,42);self.mem.w16(0x97000+38,27)
  self.mem.w16(0x97000+60,7);self.mem.w16(0x97000+62,11)
  self.c.w32_reg(R.A0,self.mem.r32(0x95100));self.c.w32_reg(R.A1,0x97000)
  self.c.w32_reg(R.A6,0xc0000);self.c.w32_reg(R.D0,11)
  self.run_code(self.entries[11],0xb0000)
  self.assertEqual(self.cursor_rectangle,(42,16,47,28))
 def test_typing_only_repaints_query_without_reload_or_short_query_timer(self):
  self.prepare_io();self.action(9,ord('/'))
  writes=len(self.writes);reloads=self.events.count('reload')
  for char in 'So':
   self.action(0);self.action(9,ord(char))
   self.assertEqual(self.mem.r32(self.state+52),0)
   for _ in range(30):self.action(0)
  self.assertEqual(len(self.writes),writes)
  self.assertEqual(self.events.count('reload'),reloads)
  self.assertEqual(self.string(self.mem.r32(0x95100)),b'Search: So')
  self.assertEqual(self.redraws,[(1,1),(0,0),(0,0),(0,0)])
  self.assertEqual(self.mem.r32(0x95108),4)
  self.action(9,ord('c'))
  self.assertEqual(len(self.writes),writes)
  for _ in range(25):self.action(0)
  self.assertEqual(len(self.writes),writes)
  self.action(0)
  self.assertEqual(len(self.writes),writes)
 def test_up_from_first_result_restores_field_without_highlighting_it(self):
  self.prepare_io();self.action(9,ord('/'));self.redraws.clear()
  self.mem.w32(self.state+20,1);self.mem.w16(self.menu+36,2)
  self.action(1)
  self.assertEqual(self.mem.r16(self.menu+36),0)
  self.assertEqual(self.c.r32_reg(R.D6),0)
  self.assertEqual(self.redraws,[(2,2),(0,0)])
 def test_large_scan_yields_and_new_letter_cancels_it(self):
  rows=[b'QAVS:Game'+str(i).encode()+b'\tGame '+str(i).encode()+b'\tDeveloper Publisher' for i in range(100)]
  self.prepare_io(rows);self.action(9,ord('/'))
  for char in 'zzz':self.action(0);self.action(9,ord(char))
  self.action(0)
  start=self.mem.r32(self.state+56)
  self.action(0)
  self.assertGreater(self.mem.r32(self.state+56),start)
  self.assertEqual(self.mem.r32(self.state+64),1)
  self.assertEqual(len(self.writes),1)
  self.action(9,ord('a'))
  self.assertEqual(self.mem.r32(self.state+64),0)
  self.assertEqual(self.string(self.mem.r32(0x95100)),b'Search: zzza')
 def test_metadata_matches_keep_short_title_and_new_key_defers_publish(self):
  self.prepare_io([b'QAVS:Agony\tAgony\tAgony Art and Magic Psygnosis'])
  self.action(9,ord('/'))
  for char in 'psy':self.action(0);self.action(9,ord(char))
  self.native_key=0x20
  self.action(0)
  self.assertEqual(len(self.writes),1)
  self.assertEqual(self.mem.r32(self.state+64),1)
  self.native_key=0xff;self.action(0)
  self.assertEqual(self.mem.r32(self.state+20),1)
  for _ in range(20):self.action(0)
  item=self.mem.r32(0x94008)
  self.assertEqual(self.string(self.mem.r32(item)),b'AVS:Agony')
  self.assertEqual(self.string(self.mem.r32(item)+(self.mem.r32(item+4)>>16)),b'Agony')
  self.assertNotIn(b'Psygnosis',self.writes[-1])
 def test_actual_selection_normalizer_keeps_query_field_focused(self):
  self.prepare_io();self.action(9,ord('/'))
  self.mem.w32(self.nav+8,0xc8000);self.mem.w32(self.nav+16,3)
  self.mem.w32(0x94008,0x95200);self.mem.w32(0x95208,2)
  self.mem.w32(0x95008,4);self.mem.w16(self.menu+38,24)
  divider=self.original.find(b'AVSDIV14')
  base=struct.unpack_from('>I',self.original,divider+8)[0]
  gate=base+struct.unpack_from('>I',self.original,32+base+4)[0]
  code=self.data[32:]
  tail=code.find(bytes.fromhex('4cdf7fff6000'),gate)
  buffered=tail+6+struct.unpack_from('>h',code,tail+6)[0]
  self.c.w32_reg(R.A0,self.menu)
  self.run_code(gate,buffered,(0,0))
  self.assertEqual(self.mem.r16(self.menu+36),0)
  self.assertEqual(self.mem.r32(0x95108),4)
  # Ordinary separators still skip normally outside global search.
  self.mem.w32(self.state,0);self.c.w32_reg(R.A0,self.menu)
  self.run_code(gate,buffered,(0,0))
  self.assertEqual(self.mem.r16(self.menu+36),2)
 def test_load_entrypoints_block_editing_and_allow_navigated_results(self):
  self.prepare_io();self.action(9,ord('/'))
  for address,continuation in ((0x6dde,0x6de6),(0x6e40,0x6e48)):
   self.mem.w16(self.menu+36,0);self.c.w32_reg(R.A0,self.menu)
   self.run_code(address,0xb0000)
   self.mem.w16(self.menu+36,2);self.mem.w32(self.state+52,25)
   self.c.w32_reg(R.A0,self.menu);self.run_code(address,0xb0000)
   self.mem.w32(self.state+52,0);self.mem.w32(self.state+64,1)
   self.c.w32_reg(R.A0,self.menu);self.run_code(address,0xb0000)
   self.mem.w32(self.state+64,0);self.c.w32_reg(R.A0,self.menu)
   self.run_code(address,continuation)
 def test_unchanged_matches_do_not_reload_results_or_cancel_each_letter(self):
  self.prepare_io([b'QAVS:Agony\tAgony'])
  self.action(9,ord('/'))
  for char in 'ago':self.action(0);self.action(9,ord(char))
  for _ in range(26):self.action(0)
  writes=len(self.writes);reloads=self.events.count('reload')
  cancels=self.events.count(('cancel',7))
  self.action(9,ord('n'))
  for _ in range(26):self.action(0)
  self.assertEqual(len(self.writes),writes)
  self.assertEqual(self.events.count('reload'),reloads)
  self.assertEqual(self.events.count(('cancel',7)),cancels)
 def test_publication_updates_one_row_and_never_reloads_or_does_io(self):
  self.prepare_io([b'QAVS:Agony\tAgony'])
  self.action(9,ord('/'))
  for char in 'ago':self.action(0);self.action(9,ord(char))
  self.action(0)
  self.assertEqual(self.mem.r32(self.state+64),3)
  writes=len(self.writes);allocs=len(self.allocations);reloads=self.events.count('reload')
  before=len(self.redraws);self.action(0)
  self.assertEqual(self.redraws[before:],[(2,2)])
  self.assertEqual(self.mem.r32(self.state+84),3)
  self.native_key=0x20;before=len(self.redraws);self.action(0)
  self.assertEqual(len(self.redraws),before)
  self.assertEqual(self.mem.r32(self.state+84),3)
  self.native_key=0xff
  self.action(9,ord('n'))
  self.assertEqual(self.string(self.mem.r32(0x95100)),b'Search: agon')
  self.assertEqual(self.mem.r32(self.state+64),0)
  self.assertEqual(len(self.writes),writes)
  self.assertEqual(len(self.allocations),allocs)
  self.assertEqual(self.events.count('reload'),reloads)
 def test_cursor_is_not_encoded_as_a_character_and_preview_is_cleared(self):
  self.prepare_io();self.action(9,ord('/'))
  self.assertIn((0x97600,(236,1,639,280)),self.fills)
  self.assertIn((0x97600,(269,294,604,405)),self.fills)
  for char in 'soc':self.action(0);self.action(9,ord(char))
  self.assertEqual(self.string(self.mem.r32(0x95100)),b'Search: soc')
  self.assertNotIn(b'\x01',self.writes[0])
  for _ in range(50):self.action(0)
  self.assertEqual(self.mem.r16(self.menu+36),0)
  self.assertEqual(self.events.count('reload'),1)
 def test_editable_field_capacity_and_actual_text_draw_cover_bubb(self):
  self.prepare_io()
  self.assertEqual(self.mem.r16(0x97204-4),9)
  self.action(9,ord('/'))
  field=self.mem.r32(0x95100)
  self.assertGreaterEqual(self.mem.r16(field-4),64)
  for char in 'BUBB':self.action(0);self.action(9,ord(char))
  self.assertEqual(self.string(field),b'Search: BUBB')
  self.assertEqual(self.mem.r16(field-2),12)
  self.assertIn((0x97400,b'Search: BUBB'),self.drawn_text)
 def test_preview_uses_reserved_black_at_both_palette_depths(self):
  self.prepare_io();self.action(9,ord('/'))
  self.assertIn((0x97600,254),self.pens)
  self.mem.w8(0x97700+5,4)
  self.c.w32_reg(R.A0,self.menu)
  self.c.w32_reg(R.A3,self.state)
  self.run_code(self.entries[18],0xb0000)
  self.assertEqual(self.pens[-1],(0x97600,14))
 def test_backspace_finishes_clearing_bottom_rows_after_interruption(self):
  self.prepare_io([b'QAVS:Game'+str(i).encode()+b'\tBUBB '+str(i).encode() for i in range(8)])
  self.action(9,ord('/'))
  for char in 'BUBB':self.action(0);self.action(9,ord(char))
  for _ in range(46):self.action(0)
  self.assertEqual(self.mem.r32(self.state+64),0)
  self.assertEqual(self.mem.r32(self.mem.r32(0x94000+9*4)+8),2)
  for _ in range(4):
   self.action(0);self.action(8,raw=0x41)
   for _ in range(2):self.action(0)
  for _ in range(25):self.action(0)
  self.assertEqual(self.mem.r32(self.state+16),0)
  self.assertEqual(self.mem.r32(self.state+64),0)
  for row in range(2,102):
   item=self.mem.r32(0x94000+row*4)
   self.assertEqual(self.mem.r32(item+8),4)
   self.assertEqual(self.mem.r32(item+4),0)
  self.assertIn((2,23),self.redraws)
 def test_focus_repaints_cursor_when_leaving_and_returning_to_field(self):
  self.prepare_io();self.action(9,ord('/'))
  self.mem.w32(self.state+20,1)
  self.mem.w16(self.menu+36,2)
  before=len(self.fills);self.action(0)
  self.assertEqual(self.mem.r32(self.state+92),0)
  self.assertEqual(len(self.fills)-before,1) # mask erase, no cursor rectangle
  self.assertEqual(self.mem.r16(self.menu+36),2)
  before=len(self.fills);self.action(1)
  self.assertEqual(self.mem.r16(self.menu+36),0)
  self.assertEqual(self.mem.r32(self.state+92),1)
  self.assertEqual(len(self.fills)-before,4) # preview x2, mask erase, cursor
 def test_search_launch_serializes_home_and_normal_launch_keeps_navigation(self):
  self.prepare_io();self.action(9,ord('/'))
  self.c.w32_reg(R.D4,self.menu)
  self.run_code(0x5226,0x5252)
  sp=self.c.r_sp()
  self.assertEqual([self.mem.r32(sp+i) for i in (0,4,8,12)],[0,0,0,0xc8000])
  self.mem.w32(self.state,0);self.c.w32_reg(R.D4,self.menu)
  self.run_code(0x5226,0x522c)
  self.assertEqual(self.c.r_sp(),self.stack)
  self.assertEqual(self.c.r32_reg(R.A0),self.nav)
 def test_stale_saved_search_path_is_recovered_on_initial_reload(self):
  self.prepare_io();self.mem.w32(self.nav+8,0xca000)
  self.mem.w_block(0xca000,b'RAM:AVSSearch/\0');self.mem.w32(self.nav+12,1)
  self.c.w32_reg(R.A0,self.menu)
  self.run_code(0x6540,0x6548,(7,9,0x1234))
  self.assertEqual([self.mem.r32(self.stack+i) for i in (4,8,12)],[0,0,0])
  self.assertEqual(self.mem.r32(self.nav+12),0)
  self.assertIn(('path',b'AVS:'),self.events)
  self.mem.w_block(0xca000,b'AVS:Games.avs/\0');self.events.clear()
  self.c.w32_reg(R.A0,self.menu)
  self.run_code(0x6540,0x6548,(7,9,0))
  self.assertEqual([self.mem.r32(self.stack+i) for i in (4,8,12)],[7,9,0])
  self.assertEqual(self.events,[])
 def test_single_line_header_has_right_aligned_hint_until_typing(self):
  self.prepare_io();self.action(9,ord('/'))
  self.assertEqual(self.writes[0].splitlines()[0],b'102')
  self.assertEqual(self.writes[0].splitlines()[1:3],[b'SSearch: ',b'S '])
  self.assertEqual(self.string(self.mem.r32(0x95100)),b'Search: ')
  self.assertIn((0x97400,126,12),self.moves)
  self.assertIn((0x97400,b'(ESC to Exit)'),self.drawn_text)
  self.assertIn((0x97400,(63,1,68,13)),self.fills)
  before=len(self.drawn_text);self.action(9,ord('B'))
  self.assertEqual(self.string(self.mem.r32(0x95100)),b'Search: B')
  self.assertNotIn((0x97400,b'(ESC to Exit)'),self.drawn_text[before:])
  self.assertIn((0x97400,(0,0,223,15)),self.fills)
 def test_dropping_below_three_clears_immediately_with_spacer(self):
  self.prepare_io([b'QAVS:Game'+str(i).encode()+b'\tBUBB '+str(i).encode() for i in range(40)])
  self.action(9,ord('/'))
  self.assertEqual(self.writes[0].splitlines()[2],b'S ')
  self.assertEqual(self.mem.r32(self.mem.r32(0x94004)+8),4)
  for char in 'BUB':self.action(0);self.action(9,ord(char))
  for _ in range(55):self.action(0)
  self.assertEqual(self.mem.r32(self.state+20),40)
  self.action(8,raw=0x41)
  self.assertEqual(self.mem.r32(self.state+16),2)
  self.assertEqual(self.mem.r32(self.state+20),0)
  self.assertEqual(self.mem.r32(self.state+64),0)
  for row in range(2,102):
   item=self.mem.r32(0x94000+row*4)
   self.assertEqual(self.mem.r32(item+8),4)
   self.assertEqual(self.mem.r32(item+4),0)
  self.assertEqual(self.redraws[-1],(2,23))
 def test_hundred_results_publish_without_writing_beyond_viewport_bitmap(self):
  self.prepare_io([b'QAVS:Soccer'+str(i).encode()+b'\tSoccer '+str(i).encode() for i in range(110)])
  self.action(9,ord('/'))
  for char in 'soc':self.action(0);self.action(9,ord(char))
  for _ in range(65):self.action(0)
  self.assertEqual(self.mem.r32(self.state+20),100)
  self.assertEqual(self.mem.r32(self.state+64),0)
  last=self.mem.r32(0x94000+101*4)
  self.assertEqual(self.mem.r32(last+8),2)
  self.assertEqual(self.string(self.mem.r32(last)),b'AVS:Soccer99')
  for rp,(_,top,_,bottom) in self.fills:
   if rp==0x97400:
    self.assertGreaterEqual(top,0);self.assertLess(bottom,384)
  self.assertEqual(self.events.count('reload'),1)
  self.assertEqual(len(self.writes),1)
 def test_spacer_explicitly_clears_stale_cache_label_and_mask(self):
  self.prepare_io();self.action(9,ord('/'))
  spacer=self.mem.r32(0x94004)
  self.assertEqual(self.string(self.mem.r32(spacer)),b'')
  self.assertEqual(self.mem.r32(spacer+4),0)
  self.assertEqual(self.mem.r32(spacer+8),4)
  self.assertIn((0x97400,(0,16,223,31)),self.fills)
  self.assertIn((1,1),self.redraws)
  self.assertEqual(self.writes[0].splitlines()[2],b'S ')
 def test_roundtrip_all_variants_and_relocation_entries(self):
  for folder in ('avs','avs-highres','avs-ecs','avs-ecs-medres'):
   b=remove_patch((ROOT/'data'/folder/'AVSMenu').read_bytes());new=patch(b)
   self.assertEqual(remove_patch(new),b);self.assertEqual(patch(new),new)
   end=32+struct.unpack_from('>I',new,28)[0]*4
   self.assertIn(0x6d56,relocations(new[end:]))
if __name__=='__main__':unittest.main()
