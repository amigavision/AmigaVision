#!/usr/bin/env python3
"""Check and optionally reset saved first-boot display choices.

Inspection reads RDB and PFS3 metadata. Writes use the Amiberry cloner.
On-disk layout references: tonioni/pfs3aio pfs3disk.h, anodes.c and
directory.c (https://github.com/tonioni/pfs3aio). This is not a general PFS tool.
"""
import argparse
import os
import shutil
import subprocess
from pathlib import Path
import struct
import sys
import tempfile

from user_paths import normalize_path


PREFS = 'Prefs/Env-Archive/Prefs'
PREFERENCES = ('AVSLauncherFrequency', 'AVSResolutionSetup')
CLONER = Path(__file__).resolve().parents[1] / 'data/cloner'


def u32(data, offset):
    return struct.unpack_from('>I', data, offset)[0]


class InspectionError(ValueError):
    pass


class BootVolume:
    def __init__(self, image):
        self.image = image
        rdb = self.read(0, 512)
        sector_size = u32(rdb, 16)
        block = u32(rdb, 28)
        while block != 0xffffffff:
            part = self.read(block * sector_size, sector_size)
            if part[37:37 + part[36]].upper() == b'DH0':
                break
            block = u32(part, 16)
        else:
            raise InspectionError('DH0 boot partition not found')
        env = struct.unpack_from('>17I', part, 128)
        self.start = env[9] * env[3] * env[5] * sector_size
        self.root = self.read(self.start + 1024, 512)
        self.options = u32(self.root, 4)
        self.reserved_size = struct.unpack_from('>H', self.root, 64)[0]
        self.index_count = (self.reserved_size - 12) // 4
        self.anode_count = (self.reserved_size - 16) // 12
        self.cache = {}

    def read(self, offset, size):
        self.image.seek(offset)
        return self.image.read(size)

    def metadata(self, block):
        if block not in self.cache:
            self.cache[block] = self.read(self.start + block * 512, self.reserved_size)
        return self.cache[block]

    def anode(self, number):
        if self.options & 2:
            sequence, slot = number >> 16, number & 0xffff
        else:
            sequence, slot = divmod(number, self.anode_count)
        index_number, index_slot = divmod(sequence, self.index_count)
        if self.options & 128:
            super_number, super_slot = divmod(index_number, self.index_count)
            extension = self.metadata(u32(self.root, 88))
            superblock = self.metadata(u32(extension, 64 + super_number * 4))
            index_pointer = u32(superblock, 12 + super_slot * 4)
        else:
            index_pointer = u32(self.root, 116 + index_number * 4)
        index = self.metadata(index_pointer)
        nodes = self.metadata(u32(index, 12 + index_slot * 4))
        return struct.unpack_from('>III', nodes, 16 + slot * 12)

    def find(self, directory, name):
        number = directory
        while number:
            _, block, number = self.anode(number)
            data = self.metadata(block)
            pos = 20
            while data[pos]:
                name_length = data[pos + 17]
                if data[pos + 18:pos + 18 + name_length].lower() == name.lower():
                    return u32(data, pos + 2)
                pos += data[pos]
        return None

    def preferences(self):
        directory = 5  # ANODE_ROOTDIR
        for name in PREFS.encode('ascii').split(b'/'):
            directory = self.find(directory, name)
            if directory is None:
                return []
        return [name for name in PREFERENCES if self.find(directory, name.encode('ascii')) is not None]


def saved_preferences(path):
    try:
        with path.open('rb') as image:
            return BootVolume(image).preferences()
    except (OSError, ValueError, IndexError, struct.error) as exc:
        raise InspectionError(f'Cannot read {path}: {exc}') from exc


def reset_preferences(path, names, amiberry, rom):
    amiberry = Path(normalize_path(amiberry))
    # Make expands quoted AVSCONTENT inside KICKSTART_ROM.
    rom = Path(normalize_path(os.fspath(rom).replace('"', '')))
    for file in (amiberry, rom):
        if not file.is_file():
            raise InspectionError(f'Required for display reset: {file}')
    original = path.stat()
    with tempfile.TemporaryDirectory(prefix='.display-reset-', dir=path.parent) as tmp:
        work = Path(tmp)
        candidate = work / 'target.hdf'
        if sys.platform != 'darwin' or subprocess.run(
                ['cp', '-c', str(path), str(candidate)], stderr=subprocess.DEVNULL).returncode:
            shutil.copy2(path, candidate)
        shutil.copyfile(CLONER / 'boot.adf', work / 'boot.adf')
        config = (CLONER / 'template.uae').read_text()
        for key, value in {'AVSTEMP': work, 'AVSCONTENT': os.environ.get('AVSCONTENT', '').strip('"'),
                           'KICKSTART_ROM': rom.resolve()}.items():
            config = config.replace('$' + key, str(value))
        (work / 'cfg.uae').write_text(config)
        commands = ['Stack 65536', 'Assign T: RAM:', 'FailAt 21']
        for name in names:
            commands.extend([f'DH0:C/Delete DH0:{PREFS}/{name} QUIET',
                             'If WARN', ' UAEquit', ' Quit 20', 'EndIf'])
        commands.extend(['DH0:C/Wait 5', 'Echo "OK" >tmp:status', 'UAEquit'])
        (work / 'clone').write_text('\n'.join(commands) + '\n', encoding='latin1')
        subprocess.run([str(amiberry.resolve()), '-f', str(work / 'cfg.uae'), '--log'],
                       stdout=subprocess.DEVNULL, check=True, timeout=300)
        status = work / 'status'
        if not status.exists() or status.read_text().strip() != 'OK' or saved_preferences(candidate):
            raise InspectionError(f'Display reset failed verification for {path}')
        current = path.stat()
        if (current.st_ino, current.st_mtime_ns, current.st_size) != (
                original.st_ino, original.st_mtime_ns, original.st_size):
            raise InspectionError(f'Source changed during display reset: {path}')
        candidate.replace(path)


def check_hdf(path, *, amiberry=None, rom=None, dry_run=False):
    path = Path(path).resolve()
    names = saved_preferences(path)
    if not names:
        return
    message = f'{path} contains saved display preferences in DH0:{PREFS}: {", ".join(names)}'
    if not dry_run and sys.stdin.isatty():
        print(message, flush=True)
        while True:
            try:
                answer = input('Remove these files from the source HDF using Amiberry and continue? [Y/n] ').strip().lower()
            except EOFError:
                break
            if answer in ('n', 'no'):
                break
            if answer in ('', 'y', 'yes'):
                try:
                    reset_preferences(path, names,
                                      amiberry or os.environ.get('AMIBERRYBIN', '/Applications/Amiberry.app/Contents/MacOS/Amiberry'),
                                      rom or os.environ.get('KICKSTART_ROM') or os.environ.get('PISTORM_ROM', ''))
                except (OSError, subprocess.SubprocessError) as exc:
                    raise InspectionError(f'Cannot reset display preferences in {path}: {exc}') from exc
                print('First-boot display preferences cleared and verified.')
                return
    raise InspectionError(f'Refusing to package: {message}. Remove the listed files or rebuild the HDF.')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('hdf', type=Path)
    args = parser.parse_args()
    try:
        check_hdf(args.hdf)
    except InspectionError as exc:
        print(f'error: {exc}', file=sys.stderr)
        return 1
    return 0


if __name__ == '__main__':
    sys.exit(main())
