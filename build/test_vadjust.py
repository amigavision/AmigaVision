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
    self.assertEqual(pal,(145,-1,63,57,640,432))
    self.assertEqual(ntsc,(145,-1,12,12,640,432))
    for record in (pal,ntsc):
     self.assertEqual(record[-1]*2.5,1080)
     self.assertEqual(record[-2]*2.5,1600)
 def test_interlaced_modes_fit_half_steps_and_progressive_defaults_stay_integer(self):
  records={row[0]:row[1:] for row in decode_records(make_vadjust())}
  # Interlaced timing keys include the documented extra nominal line.
  self.assertEqual(records[0x011e35e4][-1],433)
  self.assertEqual(records[0x0123d5e4][-1],541)
  self.assertEqual(records[0x010f25e4][-1],216)
  self.assertEqual(records[0x0111f5e4][-1],270)
 def test_pal5_position_keeps_width_and_other_modes_unchanged(self):
  baseline={r[0]:r[1:] for r in decode_records(make_vadjust(scale=5,ntsc=True))}
  square={r[0]:r[1:] for r in decode_records(make_vadjust(scale=5))}
  for key in (0x0011f5e4,0x0011e5e4,0x0111f5e4,0x0111e5e4,0x0211f5e4,0x0211e5e4):
   self.assertEqual(square[key][:2],(154,74))
   self.assertEqual(square[key][-2:],(1280,216))
  shifted={r[0]:r[1:] for r in decode_records(make_vadjust(scale=5,h_shift=7))}
  self.assertEqual(shifted[0x0011f5e4][:2],(161,67))
  for key in (0x011e35e4,0x0123d5e4,0x021c8310,0x02228310):
   self.assertEqual(square[key],baseline[key])
 def test_ini_preserves_overscale_and_uses_integer_scaling_for_uncropped_inputs(self):
  import configparser
  ini=configparser.ConfigParser(inline_comment_prefixes=(';',))
  ini.read(ROOT/'configs/MiSTer-Amiga.ini')
  self.assertEqual(ini['Amiga*']['vscale_mode'],'1')
  self.assertEqual(ini['Amiga*']['custom_aspect_ratio_1'],'40:27')
  self.assertEqual(set(ini.sections()),{'Amiga*','video=640x432','video=1280x432'})
  def factor(width,height,output):
   section=f'video={width}x{height}'
   mode=int(ini[section]['vscale_mode'] if section in ini else ini['Amiga*']['vscale_mode'])
   div=1 << (mode-1)
   return (output*div//height)/div
  for width,height in ((1600,270),(1600,216),(1280,216),(1280,180),(1600,540)):
   self.assertEqual(factor(width,height,1080),(1080*2//height)/2)
  for width in (640,1280):self.assertEqual(factor(width,432,1080),2.5)
  for output in (1080,1200):
   for height in (241,242,286,287):
    self.assertEqual(factor(1508,height,output),output//height)
 def test_overscale_off_uses_pal4_and_keeps_ntsc_and_dbl_captures(self):
  data=make_vadjust()
  disabled={r[0]:r[1:] for r in decode_records(data)}
  enabled={r[0]:r[1:] for r in decode_records(make_vadjust(scale=5))}
  self.assertEqual(disabled[0x0011f5e4][-2:],(1600,270))
  self.assertEqual(enabled[0x0011f5e4][-2:],(1280,216))
  self.assertEqual(1080//disabled[0x0011f5e4][-1],4)
  self.assertEqual(1080//enabled[0x0011f5e4][-1],5)
  for key in (0x000f25e4,0x000f15e4,0x010f25e4,0x010f15e4):
   self.assertEqual(disabled[key][-2:],(1600,216))
  for key in (0x011e35e4,0x0123d5e4,0x021c8310,0x02228310):
   self.assertEqual(disabled[key],enabled[key])
 def test_disable_and_boot_use_command_baseline_without_a_preset(self):
  disable=(ROOT/'configs/Layers/Base/DH1/AVS/Options.avs/MiSTer Overscale Disable.run').read_text()
  self.assertEqual(disable.splitlines(),['echo "1" >ENV:disable_vadjust','echo "1" >ENVARC:disable_vadjust','avs-vadjust'])
  startup=(ROOT/'configs/Layers/Base/DH0/S/startup-sequence').read_text()
  self.assertNotIn('vadjust-disabled.dat',startup)
  self.assertIn('      avs-vadjust\n      if exists MiSTer:ags_boot',startup)
  self.assertFalse((ROOT/'configs/Layers/Base/DH0/Prefs/Presets/AmigaVision/vadjust-disabled.dat').exists())
 def test_all_shipped_default_tables_match_generator(self):
  tables=list((ROOT/'content/distro_mister').rglob('*vadjust.dat'))
  self.assertEqual(len(tables),4)
  for path in tables:
   with self.subTest(path=path):self.assertEqual(path.read_bytes(),make_vadjust())


if __name__=='__main__':unittest.main()
