"""Run from the repository root with python -m unittest discover -s build -p test_package_portable.py."""
import csv
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
from tempfile import TemporaryDirectory
from types import SimpleNamespace
import unittest
from unittest.mock import patch

import avs_util
from avs_image_update import image_signature, make_script
from avs_imager import extract_entry
from avs_partition_layout import partition_layout
import package_portable as portable
from package_portable import assemble, check_stage, fingerprint, publish, runtime_files, verify_rdb


class PortableBuildTests(unittest.TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name).resolve()
        self.content = self.root / 'DH1'
        self.boot = self.root / 'DH0'
        self.boot.mkdir()
        self.content.mkdir()

    def stage(self, variant='ECS', mode='prepare'):
        for profile, source in zip(('AVS', 'AVS-MedRes'), portable.PROFILES[variant]):
            path = self.content / profile
            (path / '.search').mkdir(parents=True)
            (path / 'Options.avs').mkdir()
            shutil.copyfile('data/avs/AVS', path / 'AVS')
            for name in ('AVSMenu', 'AVSHelper', 'AVS.conf'):
                shutil.copyfile(Path('data') / source / name, path / name)
            for name in ('.dir', '.search/index', 'Options.avs/Test.run'):
                (path / name).write_text('fixture')
        for drawer in ('Music', 'WHD'):
            (self.content / drawer).mkdir()
            (self.content / drawer / 'fixture').touch()
        stage = dict(config='AmigaVision-ECS' if variant == 'ECS' else 'AmigaVision',
                     profile='ecs' if variant == 'ECS' else 'any', mode=mode, id='now')
        state = dict(completed_stage=stage, archive_tree_cache_key='fixture', base_hdf=str(self.root / 'base'))
        (self.root / '.workspace-state.json').write_text(json.dumps(state))
        return state

    def providers(self, variant):
        with Path('build/portable-runtime.tsv').open() as stream:
            for row in csv.DictReader(stream, delimiter='\t'):
                spec = row['source']
                if not spec.startswith('DH0/'):
                    continue
                name = spec[4:].split('|')[0 if variant == 'AGA' else -1]
                path = self.boot / name
                path.parent.mkdir(parents=True, exist_ok=True)
                source = Path('configs/Layers/Base/DH0') / name
                if name == 'S/WHDLoad.prefs' and variant == 'ECS':
                    source = Path('configs/Layers/ECS/DH0') / name
                if source.is_file():
                    shutil.copyfile(source, path)
                else:
                    path.write_bytes(b'$VER: WHDLoad 20.1' if name.startswith('C/WHDLoad') else b'fixture')
                attrs = row['protection'] + ' 2020-02-02 22:22:22.00 Source comment'
                Path(str(path) + '.uaem').write_text(attrs)

    def test_shared_inventory_and_read_only_stage(self):
        for variant in portable.PROFILES:
            with self.subTest(variant=variant):
                self.providers(variant)
                job = self.root / variant
                rows = assemble(self.root, job, variant)
                self.assertEqual(len(rows), 42)
                members = {row['path']: row for row in rows}
                self.assertEqual((job / 'desktop/.backdrop').read_bytes(), b':AmigaVision Portable\n')
                self.assertIn('AmigaVision Portable.info', members)
                self.assertFalse((job / 'members/.backdrop').exists())
                self.assertNotIn('Runtime/C/avs-uname', members)
                self.assertEqual(members['Runtime/C/avs-notify']['protection'], '-s--rwed')
                kicks = job / 'members/Runtime/Devs/Kickstarts'
                rtbs = list(kicks.glob('*.RTB'))
                self.assertEqual(len(rtbs), 7)
                self.assertTrue(all(rtb.with_suffix('').is_file() for rtb in rtbs))
                for row in rows:
                    target = job / 'members' / row['path']
                    self.assertFalse(target.samefile(row['source']))
                    self.assertEqual(target.read_bytes(), Path(row['source']).read_bytes())
                    if row['source'].startswith(str(self.boot)):
                        self.assertEqual(row['comment'], 'Source comment')
                        self.assertEqual(Path(str(target) + '.uaem').read_bytes(),
                                         Path(row['source'] + '.uaem').read_bytes())
                self.assertFalse(list(self.content.iterdir()))
                shutil.rmtree(self.boot)
                self.boot.mkdir()

    def test_existing_desktop_entries_stay_on_the_image(self):
        self.providers('ECS')
        original = self.content / '.BackDrop'
        original.write_bytes(b':Tools/Editor\n:AMIGAVISION PORTABLE\n:Other App')
        job = self.root / 'job'
        assemble(self.root, job, 'ECS')
        self.assertEqual((job / 'desktop/.backdrop').read_bytes(),
                         b':Tools/Editor\n:Other App\n:AmigaVision Portable\n')
        self.assertEqual(original.read_bytes(), b':Tools/Editor\n:AMIGAVISION PORTABLE\n:Other App')

    def test_wrong_startup_helper(self):
        self.providers('ECS')
        (self.boot / 'S/avs-launcher-start').write_text('stale')
        with self.assertRaisesRegex(ValueError, 'Incorrect stock helper: Runtime/C/avs-launcher-start'):
            assemble(self.root, self.root / 'job', 'ECS')

    def test_missing_rom_stops_both_outputs(self):
        self.providers('ECS')
        rom = self.boot / 'Devs/Kickstarts/kick34005.A500'
        rom.write_bytes(b'')
        with self.assertRaisesRegex(ValueError, 'Empty runtime provider'):
            assemble(self.root, self.root / 'job', 'ECS')
        rom.unlink()
        with self.assertRaisesRegex(ValueError, 'Missing required provider.*kick34005.A500'):
            assemble(self.root, self.root / 'job', 'ECS')
        self.assertFalse((self.root / 'job').exists())

    def test_wrong_prefs_and_ambiguous_source(self):
        self.providers('ECS')
        with self.assertRaisesRegex(ValueError, 'Incorrect AGA preferences'):
            assemble(self.root, self.root / 'job', 'AGA')
        (self.boot / 'C/WHDLoad.ori').write_text('not a valid provider')
        files = {dest: source for source, dest, *_ in runtime_files(self.root)}
        self.assertEqual(files['Runtime/WHDLoad/WHDLoad'].name, 'WHDLoad')
        with patch.object(Path, 'iterdir', return_value=[Path('Test'), Path('TEST')]):
            with self.assertRaisesRegex(ValueError, 'Ambiguous'):
                portable.native_path(self.boot, 'test')

    def test_overlay_alias_and_missing_script_metadata(self):
        self.providers('ECS')
        (self.content / '%52untime').mkdir()
        with self.assertRaisesRegex(ValueError, 'overwrite'):
            assemble(self.root, self.root / 'job', 'ECS')
        (self.boot / 'S/avs-cd.uaem').unlink()
        with self.assertRaisesRegex(ValueError, 'metadata'):
            list(runtime_files(self.root))

    def test_missing_and_stale_preparations(self):
        with self.assertRaises(ValueError):
            check_stage(self.root, 'ECS', 'now', None)
        self.stage()
        check_stage(self.root, 'ECS', 'now', None)
        for edition, token in [('ECS', 'old'), ('AGA', 'now')]:
            with self.assertRaises(ValueError):
                check_stage(self.root, edition, token, None)
        (self.content / 'AVS-MedRes/.search/index').unlink()
        with self.assertRaisesRegex(ValueError, 'Incomplete profile'):
            check_stage(self.root, 'ECS', 'now', None)

    def test_retry_rejects_changed_stage(self):
        self.stage()
        (self.boot / 'C').mkdir()
        with (TemporaryDirectory() as output,
              patch('sys.stdout'),
              patch.dict(os.environ, {'HOME': str(self.root)}, clear=True),
              patch.object(subprocess, 'check_output', return_value='test-revision'),
              patch.object(portable, 'package') as package):
            args = SimpleNamespace(check_paths=False, version='test', retry=None, workspace=self.root.resolve(),
                                   variant='ECS', stage_id='now', stock=None, temp=Path(output) / 'work',
                                   output=Path(output), keep=False)
            package.side_effect = OSError('disk full')
            with self.assertRaisesRegex(OSError, 'disk full'):
                portable.build(args)
            args.retry, = args.temp.glob('*/retry.json')
            package.reset_mock(side_effect=True)
            portable.build(args)
            package.assert_called_once()

            package.reset_mock()
            (self.boot / 'C/pickfile').write_bytes(b'restored')
            with self.assertRaisesRegex(ValueError, 'changed since failure'):
                portable.build(args)
            package.assert_not_called()

    def test_stock_build_requires_matching_completion(self):
        state = self.stage('AGA', mode='full')
        stock = (self.root / 'AmigaVision.hdf').resolve()
        stock.write_bytes(b'stock')
        (self.root / 'target.hdf').symlink_to(stock)
        status = self.root / 'image-update.status'
        with self.assertRaises(FileNotFoundError):
            check_stage(self.root, 'AGA', 'now', stock)
        status.write_text('OK old')
        with self.assertRaisesRegex(ValueError, 'Stock clone did not confirm'):
            check_stage(self.root, 'AGA', 'now', stock)
        status.write_text('OK now')
        check_stage(self.root, 'AGA', 'now', stock)

        state['completed_stage']['mode'] = 'incremental'
        (self.root / '.workspace-state.json').write_text(json.dumps(state))
        manifest = self.root / 'manifest.json'
        with patch.object(portable, 'manifest_path', return_value=manifest):
            with self.assertRaises(FileNotFoundError):
                check_stage(self.root, 'AGA', 'now', stock)
            manifest.write_text(json.dumps(dict(profile='AmigaVision', image=str(stock),
                                                image_signature=image_signature(stock))))
            check_stage(self.root, 'AGA', 'now', stock)
            stock.write_bytes(b'changed stock')
            with self.assertRaisesRegex(ValueError, 'does not match'):
                check_stage(self.root, 'AGA', 'now', stock)

    def test_wrong_launcher(self):
        self.stage()
        for name in ('AVS/AVSHelper', 'AVS-MedRes/AVS'):
            path = self.content / name
            original = path.read_bytes()
            path.write_bytes(b'stale')
            with self.assertRaisesRegex(ValueError, 'Wrong ECS launcher'):
                check_stage(self.root, 'ECS', 'now', None)
            path.write_bytes(original)

    def test_name_preflight(self):
        self.stage()
        for name in ('Encoded%3fName', 'Encoded%253fName', 'a' * 95):
            (self.content / name).touch()
        before = fingerprint(self.root, None)
        (self.content / 'WHD/fixture.uaem').write_text('----rwed 2020-02-02 00:00:00.00')
        self.assertNotEqual(before, fingerprint(self.root, None))
        for name in ('a' * 96, 'Encoded?Name', 'bad%2fname'):
            path = self.content / name
            path.touch()
            with self.assertRaisesRegex(ValueError, 'colliding'):
                fingerprint(self.root, None)
            path.unlink()
        (self.content / 'link').symlink_to(self.boot)
        with self.assertRaisesRegex(ValueError, 'Unsupported'):
            fingerprint(self.root, None)

    def test_stock_and_portable_clone_scripts(self):
        stock = make_script([('DH0', 1), ('DH1', 1)], [], ['DH0', 'DH1'], True, 'stock')
        self.assertIn('drive DH0: name "Amiga" quick noicons filenamesize=96', stock)
        self.assertIn('Copy >tmp:image-update-command.log tmp:DH1/#? DH1: ALL CLONE', stock)
        (self.boot / 'C').mkdir()
        for name in ('Wait', 'lha'):
            (self.boot / 'C' / name).touch()
        job = self.root / 'job'
        job.mkdir()
        (job / 'image-update.status').write_text('OK portable')
        with (patch.object(portable, 'uuid4', return_value=SimpleNamespace(hex='portable')),
              patch.object(subprocess, 'run')):
            portable.clone(self.root, job, job / 'disk.hdf', 'AVPECS', 'AmigaVision ECS', 'amiberry', 'kick')
        script = (job / 'clone').read_text()
        self.assertIn('drive AVPECS: name "AmigaVision ECS" quick noicons filenamesize=96', script)
        self.assertIn('AVSRC:#? AVPECS: ALL CLONE QUIET\nIf WARN', script)
        self.assertIn('tmp:desktop/.backdrop AVPECS:.backdrop CLONE QUIET\nIf WARN', script)
        self.assertLess(script.index('tmp:members/#?'), script.index('tmp:desktop/.backdrop'))
        self.assertIn('a tmp:overlay.lha tmp:members/\nIf WARN', script)
        self.assertLess(script.index('image-update-wait'), script.index('OK portable'))

    def test_content_only_sizing_beyond_32_bit_range(self):
        self.assertEqual(partition_layout({'AVPAGA': 16_000_000_000}), [['AVPAGA', 32638]])

    def test_rdb_validation_uses_stored_geometry_over_raw_geometry_guess(self):
        with TemporaryDirectory() as root:
            image = Path(root) / 'layout.hdf'
            cylinders = 3732
            with image.open('wb') as stream:
                stream.truncate((cylinders + 2) * 16 * 63 * 512)
            raw = {
                'blkdev': {'block_bytes': 512, 'cylinders': 933, 'heads': 64, 'sectors': 63},
                'rdb': {
                    'physical_drive': {'cyls': cylinders + 2, 'heads': 16, 'secs': 63},
                    'partitions': [{'name': 'AVPECS', 'bootable': False, 'automount': True,
                                    'dos_env': {'dos_type_str': 'PDS3', 'low_cyl': 1,
                                                'high_cyl': cylinders}}],
                    'filesystems': [{'dostype_str': 'PDS3', 'version': '19.2'}],
                },
            }
            with patch('package_portable.subprocess.check_output', return_value=json.dumps(raw)):
                self.assertEqual(verify_rdb(image, 'AVPECS', cylinders)['geometry']['heads'], 16)
                raw['rdb']['physical_drive']['heads'] = 64
                with patch('package_portable.subprocess.check_output', return_value=json.dumps(raw)):
                    with self.assertRaisesRegex(ValueError, 'Unexpected Portable RDB layout'):
                        verify_rdb(image, 'AVPECS', cylinders)

    def test_independent_copy_fallback_keeps_source_and_amiga_metadata(self):
        source, previous, staged = self.root / 'source', self.root / 'previous', self.root / 'staged'
        for path in (source, previous, staged):
            path.mkdir()
        files = {'.backdrop': 'Original', '.backdrop.uaem': '-s--rwed 2020-02-02 22:22:22.00 Comment'}
        for name, value in files.items():
            (source / name).write_text(value)
            (previous / name).write_text('Earlier layer')
            os.link(previous / name, staged / name)
        for dest in (self.root / 'fresh', staged):
            with patch.object(avs_util, 'clonefile_tree', return_value=False):
                avs_util.clone_tree(str(source), str(dest), independent=True)
            for name, value in files.items():
                self.assertEqual((dest / name).read_text(), value)
                (dest / name).write_text('Modified')
                self.assertEqual((source / name).read_text(), value)
                self.assertEqual((previous / name).read_text(), 'Earlier layer')

    def test_uncached_archive_fallback_preserves_other_archives_in_same_drawer(self):
        with TemporaryDirectory() as root:
            workspace = Path(root)
            dest = workspace / 'DH1/WHD/M/E'
            dest.mkdir(parents=True)
            (dest / 'existing').write_bytes(b'other archive')

            def extract_with_fallback(_archive, scratch):
                avs_util.rm_path(scratch)
                Path(scratch).mkdir()
                (Path(scratch) / 'new').write_bytes(b'native result')

            with (patch('avs_imager.get_archive_path', return_value='magazine.lha'),
                  patch('avs_imager.get_whd_dir', return_value=str(dest)),
                  patch('avs_imager.entry_is_notwhdl', return_value=True),
                  patch.object(avs_util, 'lha_extract', side_effect=extract_with_fallback)):
                extract_entry(workspace, {}, use_cache=False, isolate=True)
            self.assertEqual((dest / 'existing').read_bytes(), b'other archive')
            self.assertEqual((dest / 'new').read_bytes(), b'native result')
            self.assertFalse(list(workspace.glob('.archive-*')))

    def test_publish_rolls_back_when_final_name_races(self):
        with TemporaryDirectory() as root:
            candidate, output = Path(root) / 'candidate', Path(root) / 'output'
            candidate.mkdir()
            output.mkdir()
            names = ['fixture.sha256', 'fixture.hdf']
            for name in names:
                (candidate / name).write_bytes(b'candidate')
            (output / 'fixture.hdf').write_bytes(b'existing')
            with self.assertRaises(FileExistsError):
                publish(candidate, output, names)
            self.assertEqual((output / 'fixture.hdf').read_bytes(), b'existing')
            self.assertFalse((output / 'fixture.sha256').exists())


    def test_interruption_rolls_back_complete_links(self):
        job = self.root / 'job'
        job.mkdir()
        names = ['a', 'b']
        for name in names:
            (job / name).touch()
        link = os.link

        def interrupt(source, target):
            link(source, target)
            raise KeyboardInterrupt

        with patch('os.link', interrupt), self.assertRaises(KeyboardInterrupt):
            publish(job, self.root, names)
        self.assertFalse((self.root / 'a').exists())

    def test_portable_paths_before_preparation(self):
        output = self.root / 'portable'
        temp = output / 'work'
        cache = self.root / 'Library/Caches/AmigaVision'
        with patch.dict(os.environ, {'HOME': str(self.root), 'AVSCONTENT': str(self.content)}, clear=True):
            with self.assertRaisesRegex(ValueError, 'PORTABLE_TEMP'):
                portable.check_paths(output, self.content / 'scratch', self.boot)
            with self.assertRaisesRegex(ValueError, 'PORTABLE_OUT'):
                portable.check_paths(cache / 'build/ecs/release', temp, self.boot)
            mini = self.root / 'mini-workspace'
            other_cache = self.root / 'make-cache'
            os.environ.update(MINI_TEMP=str(mini), BUILD_CACHE_ROOT=str(other_cache))
            for root in (mini, other_cache / 'build/mini'):
                with self.subTest(root=root):
                    with self.assertRaisesRegex(ValueError, 'PORTABLE_OUT'):
                        portable.check_paths(root / 'release', temp, self.boot)
                    with self.assertRaisesRegex(ValueError, 'PORTABLE_TEMP'):
                        portable.check_paths(output, root / 'scratch', self.boot)
            portable.check_paths(output, temp, self.boot)
        self.assertFalse(any(self.content.iterdir()))
        self.assertFalse(cache.exists())
        self.assertFalse(output.exists())

    def test_make_order_and_opt_in(self):
        def expand(target, *options):
            return subprocess.check_output(['make', '-n', 'MAKE=:', 'PYTHON=' + sys.executable,
                                            'MAKELEVEL=0', target, *options], text=True)
        for target in ('image', 'ecs-image'):
            standard = expand(target, 'PORTABLE=0')
            self.assertNotIn('package_portable', standard)
            self.assertNotIn('--stage-id', standard)
            combined = expand(target, 'PORTABLE=1')
            self.assertEqual(combined.count('avs_imager.py'), 1)
            self.assertEqual(combined.count('--check-paths'), 1)
            self.assertLess(combined.index('--check-paths'), combined.index('avs_index.py'))
            self.assertLess(combined.index('clone-amiberry'), combined.rindex('package_portable.py'))
            if target == 'ecs-image':
                self.assertLess(combined.index('--check-paths'), combined.index('mkdir -p'))
                self.assertLess(combined.rindex('package_portable.py'), combined.index('rm -rf'))
        for target in ('portable-ecs', 'portable-aga'):
            single = expand(target)
            self.assertLess(single.index('--check-paths'), single.index('mkdir -p'))
            self.assertEqual(single.count('avs_imager.py'), 1)
            self.assertIn('--prepare-only --no-build-cache', single)
            self.assertNotIn('clone-amiberry', single)


if __name__ == '__main__':
    unittest.main()
