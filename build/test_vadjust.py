"""Both DBL launcher captures must fit 2.5x at 1080p in every profile."""
from pathlib import Path
import struct
import unittest
from make_vadjust import make_vadjust
from parse_vadjust import decode_records

ROOT=Path(__file__).resolve().parents[1]


class DBLCaptureTests(unittest.TestCase):
 def test_dbl_launcher_geometry_is_fixed_for_game_profiles(self):
  for options in ({},{'scale':4},{'scale':5,'v_shift':20},{'scale':6,'h_shift':36},
                  {'scale':5,'ntsc':True,'v_shift':-10}):
   with self.subTest(options=options):
    records={row[0]:row[1:] for row in decode_records(make_vadjust(**options))}
    pal=records[0x02228310];ntsc=records[0x021c8310]
    self.assertEqual(pal,(138,6,60,60,640,432))
    self.assertEqual(ntsc,(145,-1,12,12,640,432))
    for record in (pal,ntsc):
     self.assertEqual(record[-1]*2.5,1080)
     self.assertEqual(record[-2]*2.5,1600)
 def test_interlaced_modes_fit_half_steps_and_progressive_defaults_stay_integer(self):
  records={row[0]:row[1:] for row in decode_records(make_vadjust())}
  # Interlaced timing keys include the documented extra nominal line.
  self.assertEqual(records[0x011e35e4][-1],433)
  self.assertEqual(records[0x0123d5e4][-1],541)
  self.assertIn('vscale_mode=2',(ROOT/'configs/MiSTer-Amiga.ini').read_text())
  self.assertEqual(records[0x010f25e4][-1],216)
  self.assertEqual(records[0x0111f5e4][-1],270)
 def test_all_shipped_default_tables_match_generator(self):
  tables=list((ROOT/'content/distro_mister').rglob('*vadjust.dat'))
  self.assertEqual(len(tables),4)
  for path in tables:
   with self.subTest(path=path):self.assertEqual(path.read_bytes(),make_vadjust())


if __name__=='__main__':unittest.main()
