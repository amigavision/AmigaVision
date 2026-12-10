#!/usr/bin/env python3
"""Read-only release check for the saved first-boot display choice.

Only reads the RDB and PFS3 metadata needed for one path, using Python's standard
library. On-disk layout references: tonioni/pfs3aio pfs3disk.h, anodes.c and
directory.c (https://github.com/tonioni/pfs3aio). This is not a general PFS tool.
"""
import argparse
from pathlib import Path
import struct
import sys


PREFERENCE = 'Prefs/Env-Archive/Prefs/AVSLauncherFrequency'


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

    def has_preference(self):
        directory = 5  # ANODE_ROOTDIR
        for name in PREFERENCE.encode('ascii').split(b'/'):
            directory = self.find(directory, name)
            if directory is None:
                return False
        return True


def check_hdf(path):
    path = Path(path)
    try:
        with path.open('rb') as image:
            selected = BootVolume(image).has_preference()
    except (OSError, ValueError, struct.error) as exc:
        raise InspectionError(f'Cannot read {path}: {exc}') from exc
    if selected:
        raise InspectionError(
            f'Refusing to package {path}: DH0:{PREFERENCE} exists; '
            'the first-boot display choice is already saved. Remove this file '
            'from the source HDF or rebuild the image, then retry packaging.')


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
