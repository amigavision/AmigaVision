#!/usr/bin/env python3
"""Build a sparse, offline AmigaVision installer from the released Mr. Fusion image."""
import argparse
import hashlib
import json
from pathlib import Path
import re
import shutil
import struct
import subprocess
import sys
import tempfile
import zlib
from mister_native import VOLUME_LABEL, assemble

from artifact_checksums import write_checksums

ROOT = Path(__file__).resolve().parents[1]
SUPPORT = ROOT / 'build/mister_standalone'
FUSION_REV = 'v2.10'
UPDATE_REV = '69ac49d50eef86cd18910bc189a8b2670c3a003e'
DIST_REV = '6bf092c0a609e3e1742c48385ee17f45e1340973'
PROFILES = ('1080p', '1200p', '1280p', '1440p', '1600p')
# Asset URLs use immutable source revisions. The release archive may be
# overridden with a local copy.
ASSETS = {
    'fusion.bin': f'https://github.com/MiSTer-devel/mr-fusion/releases/download/{FUSION_REV}/mr-fusion-{FUSION_REV}.img.zip',
    'release.7z': 'https://raw.githubusercontent.com/MiSTer-devel/SD-Installer-Win64_MiSTer/022b58cc00c317cc7953b37fc93950ca1c45ffb9/release_20250402.7z',
    'update_all.sh': f'https://raw.githubusercontent.com/theypsilon/Update_All_MiSTer/{UPDATE_REV}/update_all.sh',
    'wifi.sh': 'https://raw.githubusercontent.com/MiSTer-devel/Scripts_MiSTer/5005d03c43758b1a2cce61ae1a8c1d38b1fe34fa/other_authors/wifi.sh',
    'MiSTer': f'https://raw.githubusercontent.com/MiSTer-devel/Distribution_MiSTer/{DIST_REV}/MiSTer',
    'Minimig.rbf': f'https://raw.githubusercontent.com/MiSTer-devel/Distribution_MiSTer/{DIST_REV}/_Computer/Minimig_20261205.rbf',
}


def fusion_version(tag):
    if not isinstance(tag, str) or not re.fullmatch(r'v?[0-9]+(?:\.[0-9]+){1,2}', tag):
        raise ValueError('Unexpected Mr. Fusion release tag')
    parts = tuple(map(int, tag.removeprefix('v').split('.')))
    return parts + (0,) * (3 - len(parts))


def check_fusion_release():
    """Report updates without changing the verified asset or requiring a network."""
    try:
        response = subprocess.check_output([
            'curl', '-fsL', '--max-time', '5',
            'https://api.github.com/repos/MiSTer-devel/mr-fusion/releases/latest',
        ], timeout=7)
        latest = json.loads(response)['tag_name']
        newer = fusion_version(latest) > fusion_version(FUSION_REV)
    except (OSError, subprocess.SubprocessError, ValueError, KeyError, TypeError):
        print(f'Could not check Mr. Fusion releases. Using pinned {FUSION_REV}.', file=sys.stderr)
        return
    if newer:
        print(f'Warning: Mr. Fusion {latest} is available. Using pinned {FUSION_REV}. '
              f'https://github.com/MiSTer-devel/mr-fusion/releases/tag/{latest}', file=sys.stderr)


def sha(path):
    digest = hashlib.sha256()
    with path.open('rb') as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b''):
            digest.update(block)
    return digest.hexdigest()


DIGESTS = {'fusion.bin': 'f9048d0509561341aebfb4455cc9e61387d5d43c29f3966502f4d3512960fd48',
           'release.7z': '5d087d9c501b2bc50aaf918146e7bf30e5981c08268d5a0e67a3233a4da642ba',
           'MiSTer': 'e63ca7c84d135b22d56f24d121676dde613385f94f355b064fd66952b56e8da9',
           'Minimig.rbf': 'f4fe543a064f7011d3abf68442adf19c70a1232919e7d095991c8a92acb8ce76',
           'wifi.sh': '9d1e3165c44b25529fd71b4781ab848a2b0ce2b08815e9c6ffbc12ba9285e4f9',
           'update_all.sh': '15db3c6050b5ee1960391344afe248ee49f25bdaae311051baeb7e77ab8c68f4'}


def fetch(url, path):
    expected = DIGESTS[path.name]
    if path.is_file() and sha(path) == expected:
        return
    print(f'Downloading {path.name}', flush=True)
    partial = path.with_suffix('.download')
    try:
        if path.name == 'fusion.bin':
            # Only the initial 20 MiB hold boot files. The remaining ZIP
            # contains release.7z and scripts which we supply separately.
            with subprocess.Popen(['curl','-fsSL',url],stdout=subprocess.PIPE) as proc:
                try:
                    header = proc.stdout.read(30)
                    if header[:4] != b'PK\x03\x04' or header[8:10] != b'\x08\0':
                        raise ValueError('Unexpected Mr. Fusion archive')
                    proc.stdout.read(sum(struct.unpack_from('<HH',header,26)))
                    decoder = zlib.decompressobj(-15)
                    remaining = 20*1024**2
                    with partial.open('wb') as out:
                        while remaining:
                            block = proc.stdout.read(262144)
                            if not block:
                                raise ValueError('Incomplete Mr. Fusion download')
                            data = decoder.decompress(block,remaining)
                            out.write(data)
                            remaining -= len(data)
                finally:
                    proc.terminate()
        else:
            subprocess.run(['curl','-fL','--retry','3',url,'-o',partial],check=True)
        if sha(partial) != expected:
            raise ValueError(f'Checksum mismatch for {path.name}')
        partial.replace(path)
    finally:
        partial.unlink(missing_ok=True)


def copy_templates(source, dest):
    # Never stage big HDFs. Stream the chosen images directly from the original files.
    def ignore(directory, names):
        return [name for name in names if name.startswith('.') or name.startswith('._')
                or name.endswith(('.hdf', '.rom')) or name in ('pack', 'MiSTer filters.zip')]
    shutil.copytree(source, dest, dirs_exist_ok=True, ignore=ignore)


def standalone_ini(snippet):
    return ('[MiSTer]\nvideo_mode=8\nbootcore=Amiga.mgl\n'
            '\n' + snippet)


def image_size(main, saves, payload, requested):
    used = main.stat().st_size + saves.stat().st_size
    used += sum(((p.stat().st_size + 1048575)//1048576)*1048576 for p in payload.rglob('*') if p.is_file())
    # Installer prefix, release files, FAT/bitmap overhead and free working space.
    minimum = ((used + 768 * 1024**2 + 1024**2 - 1) // 1024**2) * 1024**2
    size = requested or minimum
    if size % 512 or size < minimum:
        raise ValueError(f'Image needs at least {minimum} bytes; requested {size}')
    return size


def validate_layout(path, size):
    if path.stat().st_size != size:
        raise ValueError('Image has an unexpected length')
    with path.open('rb') as stream:
        mbr = stream.read(512)
        if mbr[510:] != b'\x55\xaa':
            raise ValueError('Missing MBR signature')
        expected = ((0x0b, 10240, 251904), (0xa2, 2048, 8192),
                    (0x07, 262144, size // 512 - 262144), (0, 0, 0))
        for index, wanted in enumerate(expected):
            entry = mbr[446 + index * 16:462 + index * 16]
            actual = (entry[4], *struct.unpack_from('<II', entry, 8))
            if actual != wanted:
                raise ValueError(f'Unexpected partition {index + 1}: {actual}')
        stream.seek(262144 * 512 + 3)
        if stream.read(8) != b'EXFAT   ':
            raise ValueError('Payload partition is not exFAT')


def build(args):
    for name in ('hdf', 'saves', 'rom'):
        path = getattr(args, name)
        if not path.is_file() or not path.stat().st_size:
            raise ValueError(f'Missing or empty {name}: {path}')
    if not args.mister_root.is_dir():
        raise ValueError(f'Missing MiSTer content: {args.mister_root}')
    for output in (args.output, *([args.output.with_suffix('')] if args.keep_img else [])):
        if output.exists():
            raise ValueError(f'Output already exists: {output}')
    for tool in ('hdiutil', 'diskutil', 'newfs_exfat', 'newfs_msdos', 'fsck_msdos', 'fsck_exfat', 'cpio', 'xz'):
        if not shutil.which(tool):
            raise ValueError(f'{tool} is required for the native macOS build')
    check_fusion_release()
    args.cache.mkdir(parents=True, exist_ok=True)
    assets = args.cache / 'assets'
    assets.mkdir(exist_ok=True)
    for name, url in ASSETS.items():
        if name == 'release.7z' and args.release_file:
            continue
        else:
            fetch(url, assets / name)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    # Stage metadata and mount points locally, even for an external output drive.
    with (tempfile.TemporaryDirectory(prefix='mister-standalone-', dir=args.output.parent) as temp,
          tempfile.TemporaryDirectory(prefix='mister-stage-') as stage):
        work = Path(stage)
        payload = work / 'payload'
        copy_templates(ROOT / 'content/distro_mister', payload)
        if args.mister_root != ROOT / 'content/distro_mister':
            copy_templates(args.mister_root, payload)
        profiles = payload / 'AmigaVision Video Profiles'
        profiles.mkdir(exist_ok=True)
        for profile in PROFILES:
            source = ROOT / 'configs' / ('MiSTer-Amiga.ini' if profile == '1080p' else f'MiSTer-Amiga-{profile}.ini')
            (profiles / f'Standalone-{profile}.ini').write_text(standalone_ini(source.read_text()))
        installer_source = payload / 'AmigaVision Installer'
        installer_source.mkdir(exist_ok=True)
        for name in ('COPYING', 'grow.c', 'install.sh'):
            shutil.copyfile(SUPPORT / name, installer_source / name)
        for source, dest in ((args.shared_dir, payload / 'games/Amiga/shared'),
                             (args.listings_dir, payload / 'games/Amiga/listings')):
            if source and source.is_dir():
                shutil.copytree(source, dest, dirs_exist_ok=True, ignore=shutil.ignore_patterns('.DS_Store', '._*'))
        size = image_size(args.hdf, args.saves, payload, args.image_bytes)
        print(f'Building {size:,}-byte image on macOS',flush=True)
        image = assemble(args, work, assets, payload, size, Path(temp) / 'image.img')
        validate_layout(image, size)
        compressed = Path(temp) / 'image.img.xz'
        with compressed.open('wb') as dest:
            subprocess.run(['xz', '-T0', '-1', '-c', str(image)], stdout=dest, check=True)
        subprocess.run(['xz', '-T0', '-t', str(compressed)], check=True)
        compressed.replace(args.output)
        if args.keep_img:
            image.replace(args.output.with_suffix(''))
    manifest = {'mr_fusion_revision': FUSION_REV,
                'installer_sha256': sha(SUPPORT / 'install.sh'),
                'selector_sha256': sha(SUPPORT / 'display.arm'),
                'font_sha256': sha(SUPPORT / 'setup.ttf'),
                'volume_label': VOLUME_LABEL, 'distribution_revision': DIST_REV,
                'update_all_revision': UPDATE_REV, 'image_bytes': size,
                'video_profile': args.video_profile,
                'inputs': {name: {'path': str(getattr(args, name)), 'sha256': sha(getattr(args, name))}
                           for name in ('hdf', 'saves', 'rom')},
                'assets': {name: {'url': ('local:' + str(args.release_file) if name == 'release.7z' and args.release_file else url),
                                  'sha256': sha(args.release_file if name == 'release.7z' and args.release_file else assets / name)} for name, url in ASSETS.items()}}
    args.output.with_name(args.output.name + '.build.json').write_text(json.dumps(manifest, indent=2) + '\n')
    write_checksums(args.output)
    print(f'Created {args.output}', flush=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for flag in ('hdf', 'saves', 'rom', 'output', 'cache', 'mister-root'):
        parser.add_argument('--' + flag, type=Path, required=True)
    parser.add_argument('--shared-dir', type=Path)
    parser.add_argument('--listings-dir', type=Path)
    parser.add_argument('--release-file', type=Path)
    parser.add_argument('--image-bytes', type=int, default=0,
                        help='logical image size; 0 for minimum payload plus headroom')
    parser.add_argument('--video-profile', choices=('ask', *PROFILES), default='ask')
    parser.add_argument('--keep-img', action='store_true')
    args = parser.parse_args()
    for key, value in vars(args).items():
        if isinstance(value, Path):
            setattr(args, key, value.expanduser().resolve())
    if not str(args.output).endswith('.img.xz'):
        parser.error('--output must end in .img.xz')
    try:
        build(args)
    except (ValueError, OSError, subprocess.CalledProcessError) as error:
        parser.exit(1, f'error: {error}\n')


if __name__ == '__main__':
    main()
