import unittest

from avs_image_update import boot_changes, changes


class BootChangesTest(unittest.TestCase):
    def test_workbench_files_are_incremental(self):
        for path in ('DH0/S/avs-add-games.rexx', 'DH0/S/ToolsDaemon.menu',
                     'DH0/C/OtherTool', 'DH0/S/startup-sequence.bak'):
            with self.subTest(path=path):
                old = {path: {'type': 'file', 'sha256': 'old'}}
                new = {path: {'type': 'file', 'sha256': 'new'}}
                self.assertEqual(boot_changes(old, new), [])
                self.assertEqual(changes(old, new), ([path], [path]))
                self.assertEqual(boot_changes({}, new), [])
                self.assertEqual(boot_changes(old, {}), [])

    def test_startup_and_display_changes_force_rebuild(self):
        for path in ('DH0/S/Startup-Sequence', 'DH0/S/avs-resolution-setup',
                     'DH0/C/avs-vadjust'):
            with self.subTest(path=path):
                old = {path: {'sha256': 'old'}}
                new = {path: {'sha256': 'new'}}
                self.assertEqual(boot_changes(old, old), [])
                self.assertEqual(boot_changes(old, new), [path])
                self.assertEqual(boot_changes({}, new), [path])
                self.assertEqual(boot_changes(old, {}), [path])
