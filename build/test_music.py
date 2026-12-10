from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from avs_music import install_music, amiga_quote


class MusicTests(unittest.TestCase):
    def test_curated_formats_scripts_and_incremental_removal(self):
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            menu = root / 'AVS'
            category = menu / 'Demo Scene.avs/Music.avs'
            category.mkdir(parents=True)
            source = root / 'content/extra_dirs/Music/1 AmigaVision Favorites'
            source.mkdir(parents=True)
            track = source / 'City Lights (Heatbeat).mod'
            track.write_bytes(b'module')
            (source / 'Another (Artist).ahx').write_bytes(b'ahx')
            (source / 'Unsupported.hip').touch()
            self.assertEqual(install_music(menu, root / 'DH1', root / 'content'), 2)
            script = (category / 'City Lights.run').read_text()
            self.assertIn('"DH1:Music/AmigaVision Favorites/City Lights (Heatbeat).mod"', script)
            self.assertIn('AmigaVision.ilbm', script)
            self.assertIn('Heatbeat', (category / 'City Lights.txt').read_text())
            self.assertEqual((root / 'DH1/Music/AmigaVision Favorites' / track.name).read_bytes(), b'module')
            track.unlink()
            self.assertEqual(install_music(menu, root / 'DH1', root / 'content'), 1)
            self.assertFalse((category / 'City Lights.run').exists())
            self.assertFalse((root / 'DH1/Music/AmigaVision Favorites' / track.name).exists())

    def test_menu_opt_in(self):
        with TemporaryDirectory() as tmp:
            self.assertEqual(install_music(tmp, tmp, tmp), 0)

    def test_amigados_escaping(self):
        self.assertEqual(amiga_quote('A*"B'), '"A***"B"')


if __name__ == '__main__':
    unittest.main()
