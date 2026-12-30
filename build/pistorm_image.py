#!/usr/bin/env python3
"""Experimental native-chipset Emu68 SD image packager (no gameplay emulation)."""
import argparse
from datetime import date
from contextlib import contextmanager
from time import monotonic
import hashlib
import os
from pathlib import Path, PurePosixPath
import shutil
import struct
import subprocess
import sys
import tempfile
import threading
import urllib.request
import zipfile

from user_paths import normalize_path
from artifact_checksums import write_checksums
import xz_reuse

ROOT = Path(__file__).resolve().parent.parent
BOOT_PARTITION_MIB = 33  # Converter minimum; Emu68 + a 1 MiB ROM fit with ample room.
REV = '64839e73a2e9bc694abfa7a3008129296cf8b194'
# Upstream reused the old classic filename for newer boards in v26.0.
EMU68_ARCHIVES = {
    'pistorm32lite': 'Emu68-pistorm-v26.0.zip',
    'pistorm': 'Emu68-pistorm-classic-v26.0.zip',
}
ASSETS = {
    'hdf2emu68-source.zip': (f'https://github.com/PiStorm/hdf2emu68/archive/{REV}.zip', 'bcab2c71359fca0e3c9a3cbc7a1b5729f1aeb3660a2d2f018c8ace0994943fa7'),
    EMU68_ARCHIVES['pistorm32lite']: ('https://github.com/michalsc/Emu68/releases/download/v26.0/Emu68-pistorm.zip', 'b064be423104aeb23544c09af0b5c3ab53bb6cc7162b2e496cbbed4b9156f4d4'),
    EMU68_ARCHIVES['pistorm']: ('https://github.com/michalsc/Emu68/releases/download/v26.0/Emu68-pistorm-classic.zip', '02b949436b1e5e6d555f311096fb6602b9f4dd5f7b0bcb46f864627dc90302bf'),
    'WHDLoadWrapper020.lha': ('https://drive.google.com/uc?export=download&id=1IhaKPNeqsyfrXVjIK8Ixv82IvAPjb5Iu', 'a8189c40e7940303ca6d85dcda49375693ac20a86feb8f6f010c93b11e0f2cd6'),
}


def sha(path):
    with Path(path).open('rb') as f:
        return hashlib.file_digest(f, 'sha256').hexdigest()


def asset(cache, name):
    path = cache / name
    url, expected = ASSETS[name]
    if not path.exists():
        print(f'Downloading PiStorm asset: {name}', flush=True)
        started = monotonic()
        partial = path.with_suffix('.download')
        try:
            urllib.request.urlretrieve(url, partial)
            if sha(partial) != expected:
                raise ValueError(f'Checksum mismatch: {name}')
            partial.replace(path)
        finally:
            partial.unlink(missing_ok=True)
            print(f'Timing: download {name}: {monotonic() - started:.1f}s', flush=True)
    if sha(path) != expected:
        raise ValueError(f'Checksum mismatch: {path}; remove it and retry')
    return path


def unzip(path, dest):
    with zipfile.ZipFile(path) as z:
        for info in z.infolist():
            p = PurePosixPath(info.filename)
            if p.is_absolute() or '..' in p.parts or (info.external_attr >> 16) & 0o170000 == 0o120000:
                raise ValueError(f'Unsafe ZIP entry: {p}')
        z.extractall(dest)


def prepare_boot(cache, model, boot):
    unzip(asset(cache, EMU68_ARCHIVES[model]), boot)
    config = boot / 'config.txt'
    text = config.read_text()
    if model == 'pistorm':
        # PiStorm16 uses the ECS HDF with the standard kernel and FPGA firmware.
        with zipfile.ZipFile(asset(cache, EMU68_ARCHIVES['pistorm32lite'])) as standard:
            standard.extract('Emu68-pistorm.gz', boot)
            standard.extract('firmware/pistorm/firmware_ps16.bin.gz', boot)
        text = text.replace('kernel=Emu68-pistorm-classic.gz', """# Default to Classic. GPIO17 is low on Classic, high on PiStorm16/32-lite.
kernel=Emu68-pistorm-classic.gz
gpio=17=ip,pu
[gpio17=1]
kernel=Emu68-pistorm.gz
[all]""", 1)
    start = text.index('# If you have framethrower')
    end = text.index('# Force HDMI signal', start)
    config.write_text(text[:start] + """# FrameThrower starts at 1080p50 with integer scaling.
# For automatic HDMI mode and default scaling, comment out the five
# lines after dtoverlay. To disable capture, comment out all six lines.
dtoverlay=unicam,boot
hdmi_group=1
hdmi_mode=31
dtparam=w=720,h=540,x=0,y=21
dtparam=int,ph=0
dtparam=sc=3
# Non-interlaced scanlines: 0 strongest, 4 off.

# C790 HDMI-to-CSI: comment out all six lines above and enable this one.
#dtoverlay=unicam,boot,smooth,type=c790

# Use the full HDMI output area for the splash screen.
disable_overscan=1

""" + text[end:])


def wrapper_overlay(archive, dest):
    import lhafile
    lha = lhafile.Lhafile(str(archive))
    for name in lha.namelist():
        p = PurePosixPath(name)
        if p.is_absolute() or '..' in p.parts:
            raise ValueError(f'Unsafe LHA entry: {name}')
        parts = p.parts[1:]
        if not parts:
            continue
        if parts[0] in ('C', 'S'):
            relative = Path(*parts)
        elif parts[0] in ('DB', 'DB-General'):
            relative = Path('S/WHDLoad-Wrapper', *parts[1:])
        elif parts == ('ReadMe',):
            relative = Path('S/WHDLoad-Wrapper/ReadMe')
        else:
            continue
        target = dest / relative
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(lha.read(name))
    shutil.copyfile(dest / 'C/WHDLoadWrapper', dest / 'C/WHDLoad')
    scripts = dest / 'S/WHDLoad-Wrapper'
    shutil.copyfile(scripts / 'StartupScript_NoScreenText', scripts / 'StartupScript')
    (scripts / 'Updater/WHDUpdate.conf').write_text('DisableOnlineChecks=1\n')


def patch_hdf(args, work, candidate):
    # Always patch a private copy; never attach the source image writable.
    cloned = False
    if os.uname().sysname == 'Darwin':
        cloned = subprocess.run(['cp', '-c', str(args.hdf), str(candidate)], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL).returncode == 0
    if not cloned:
        shutil.copyfile(args.hdf, candidate)
    overlay = work / 'overlay'
    wrapper_overlay(asset(args.cache, 'WHDLoadWrapper020.lha'), overlay)
    shutil.copyfile(ROOT / 'data/cloner/boot.adf', work / 'boot.adf')
    (work / 'target.hdf').symlink_to(candidate)
    config = (ROOT / 'data/cloner/template.uae').read_text()
    for key, value in {'AVSTEMP': work, 'AVSCONTENT': os.environ.get('AVSCONTENT', ''), 'KICKSTART_ROM': args.rom}.items():
        config = config.replace('$' + key, str(value))
    (work / 'cfg.uae').write_text(config)
    lines = ['Stack 65536', 'Assign T: RAM:', 'FailAt 21',
             'If EXISTS DH0:C/WHDLoad.ori', ' Echo "Already wrapped" >tmp:status', ' UAEquit', ' Quit 20', 'EndIf']
    def checked(command):
        name, _, arguments = command.partition(' ')
        lines.extend([name + ' >tmp:command.log ' + arguments, 'If WARN', f' Echo "FAILED: {command}" >tmp:status', ' UAEquit', ' Quit 20', 'EndIf'])
    checked('Copy DH0:C/Wait tmp:wait')
    checked('DH0:C/Rename DH0:C/WHDLoad DH0:C/WHDLoad.ori')
    for library in ('68040.library', '68060.library', '680x0.library'):
        lines.append(f'If EXISTS DH0:Libs/{library}')
        checked(f'DH0:C/Rename DH0:Libs/{library} DH0:Libs/{library}.disabled-pistorm')
        lines.append('EndIf')
    checked('Copy tmp:overlay/#? DH0: ALL CLONE QUIET')
    checked('Copy DH0:C/WHDLoad tmp:installed-wrapper')
    # The filesystem batches writes. Flush before reporting success and quitting.
    checked('tmp:wait 5')
    lines.extend(['Echo "OK" >tmp:status', 'UAEquit'])
    (work / 'clone').write_text('\n'.join(lines) + '\n', encoding='latin1')
    print('Installing PiStorm overlay with the Amiberry filesystem cloner...', flush=True)
    try:
        with (work / 'amiberry.log').open('w') as log:
            subprocess.run([str(args.amiberry), '-f', str(work / 'cfg.uae'), '--log'], stdout=log, stderr=subprocess.STDOUT, check=True, timeout=300)
        if not (work / 'status').exists() or (work / 'status').read_text().strip() != 'OK':
            raise ValueError('Amiberry did not confirm overlay installation')
        if sha(work / 'installed-wrapper') != sha(overlay / 'C/WHDLoad'):
            raise ValueError('Installed WHDLoadWrapper verification failed')
    except Exception:
        log_path = args.output.with_suffix('.build.log')
        shutil.copyfile(work / 'amiberry.log', log_path)
        for name in ('status', 'command.log'):
            if (work / name).exists():
                print(name + ': ' + (work / name).read_text(encoding='latin1'), flush=True)
        print(f'Cloner log saved to {log_path}', flush=True)
        raise


def validate(image, hdf, boot, prefix_only=False):
    """Independently verify MBR, embedded RDB image and every FAT32 boot file."""
    with image.open('rb' if prefix_only else 'r+b') as f:
        mbr = f.read(512)
        if mbr[510:] != b'\x55\xaa':
            raise ValueError('Invalid MBR signature')
        parts = [struct.unpack_from('<B3sB3sII', mbr, 446 + i * 16) for i in range(2)]
        fat, amiga = parts
        if fat[2] != 0x0c or amiga[2] != 0x76 or fat[4] != 2048 or fat[4] + fat[5] > amiga[4]:
            raise ValueError('Invalid Emu68 partition layout')
        if hdf.stat().st_size > amiga[5] * 512:
            raise ValueError('Embedded HDF exceeds partition')
        # Converter stops at EOF of HDF; extend the final sector to the MBR boundary.
        expected_size = (amiga[4] + amiga[5]) * 512
        if image.stat().st_size > expected_size:
            raise ValueError('Unexpected data beyond image partitions')
        if prefix_only:
            if image.stat().st_size != amiga[4] * 512:
                raise ValueError('Boot prefix does not end at the HDF partition boundary')
        else:
            f.truncate(expected_size)
            f.seek(amiga[4] * 512)
            remaining, digest = hdf.stat().st_size, hashlib.sha256()
            while remaining:
                data = f.read(min(1024 * 1024, remaining))
                if not data:
                    raise ValueError('Truncated HDF')
                digest.update(data)
                remaining -= len(data)
            if digest.hexdigest() != sha(hdf):
                raise ValueError('Embedded HDF differs from patched source')
        base = fat[4] * 512
        f.seek(base)
        bpb = f.read(512)
        sector = struct.unpack_from('<H', bpb, 11)[0]
        cluster_sectors = bpb[13]
        reserved = struct.unpack_from('<H', bpb, 14)[0]
        fats = bpb[16]
        fat_sectors = struct.unpack_from('<I', bpb, 36)[0]
        root = struct.unpack_from('<I', bpb, 44)[0]
        if sector != 512 or not cluster_sectors or bpb[510:] != b'\x55\xaa' or not fat_sectors:
            raise ValueError('Invalid FAT32 boot sector')
        fat_start = base + reserved * sector
        data_start = fat_start + fats * fat_sectors * sector
        def chain(cluster):
            seen, data = set(), bytearray()
            while 2 <= cluster < 0x0ffffff8:
                if cluster in seen or cluster >= fat_sectors * sector // 4:
                    raise ValueError('Invalid FAT chain')
                seen.add(cluster)
                offset = data_start + (cluster - 2) * cluster_sectors * sector
                if offset + cluster_sectors * sector > (fat[4] + fat[5]) * 512:
                    raise ValueError('FAT cluster outside partition')
                f.seek(offset)
                data.extend(f.read(cluster_sectors * sector))
                f.seek(fat_start + cluster * 4)
                cluster = struct.unpack('<I', f.read(4))[0] & 0x0fffffff
            return data
        def check_directory(folder, start):
            entries, names = {}, {}
            for off in range(0, len(directory := chain(start)), 32):
                entry = directory[off:off + 32]
                if entry[0] == 0:
                    break
                if entry[0] == 0xe5:
                    names = {}
                    continue
                if entry[11] == 0x0f:
                    names[entry[0] & 31] = bytes(entry[1:11] + entry[14:26] + entry[28:32]).decode('utf-16le')
                    continue
                short = entry[:8].decode('ascii').rstrip() + ('.' + entry[8:11].decode('ascii').rstrip() if entry[8:11].strip() else '')
                name = ''.join(names[k] for k in sorted(names)).split('\0')[0].rstrip('\uffff') if names else short
                names = {}
                if entry[11] & 0x08:
                    continue
                cluster = struct.unpack_from('<H', entry, 26)[0] | struct.unpack_from('<H', entry, 20)[0] << 16
                size = struct.unpack_from('<I', entry, 28)[0]
                entries[name.casefold()] = (entry[11], cluster, size)
            for path in folder.iterdir():
                entry = entries.get(path.name.casefold())
                if entry is None:
                    raise ValueError(f'Boot entry missing: {path.relative_to(boot)}')
                attrs, cluster, size = entry
                if path.is_dir() and attrs & 0x10 and cluster >= 2:
                    check_directory(path, cluster)
                elif not path.is_file() or attrs & 0x10 or chain(cluster)[:size] != path.read_bytes():
                    raise ValueError(f'Boot file corrupt: {path.relative_to(boot)}')

        check_directory(boot, root)
    detail = 'boot prefix' if prefix_only else 'embedded HDF'
    print(f'Validated all boot files and {detail}; image size {expected_size:,} bytes.', flush=True)
    return expected_size


def prepare_converter_source(source):
    """Apply the small POSIX and type fixes to the pinned upstream source."""
    path = source / 'hdf2emu68.c'
    text = path.read_text()
    fixes = (
        (r'%s\\%s', '%s/%s', 2),
        ('if (f=fopen(pp, "rb"))', 'if ((f = fopen(pp, "rb")) != NULL)', 1),
        ('int w;', 'UINT w;', 2),
    )
    for old, new, count in fixes:
        if text.count(old) != count:
            raise ValueError(f'Unexpected pinned converter source: {old!r}')
        text = text.replace(old, new)
    # Prefix mode keeps the exact legacy MBR/FAT construction but skips the
    # multi-gigabyte HDF copy. The Python publisher appends it to the xz stream.
    additions = (
        ('  int j;', '  int j;\n  int prefixOnly = 0;'),
        ('        else if (stricmp("-fatdir", argv[j]) == 0)',
         '        else if (stricmp("-prefix-only", argv[j]) == 0) { prefixOnly = 1; }\n'
         '        else if (stricmp("-fatdir", argv[j]) == 0)'),
        ('  free(diskImage);', '  if (prefixOnly) finalSizeMB = partition1SizeMB + partition2SizeMB + 1;\n  free(diskImage);'),
        ('  copyFileContent(sourceFile, outputFile, startSector * SECTOR_SIZE);',
         '  if (prefixOnly) {\n'
         '    if (fseek(outputFile, startSector * SECTOR_SIZE - 1, SEEK_SET) != 0 || fputc(0, outputFile) == EOF) {\n'
         '      perror("Could not create boot prefix"); return 1;\n'
         '    }\n'
         '  } else { copyFileContent(sourceFile, outputFile, startSector * SECTOR_SIZE); }'),
    )
    for old, new in additions:
        if text.count(old) != 1:
            raise ValueError(f'Unexpected pinned converter source: {old!r}')
        text = text.replace(old, new)
    path.write_text(text)


@contextmanager
def timed_step(label):
    started = monotonic()
    try:
        yield
    finally:
        print(f"Timing: {label}: {monotonic() - started:.1f}s", flush=True)


def get_converter(cache):
    """Share a compiled converter within the run, keyed by source and toolchain."""
    cache = Path(cache)
    cache.mkdir(parents=True, exist_ok=True)
    compiler = shutil.which('cc')
    if not compiler:
        raise FileNotFoundError('A C compiler (cc) is required for PiStorm packaging')
    identity = (Path(__file__).read_bytes() + REV.encode() + os.uname().machine.encode()
                + str(Path(compiler).resolve()).encode()
                + str(Path(compiler).stat().st_mtime_ns).encode())
    converter = cache / ('hdf2emu68-' + hashlib.sha256(identity).hexdigest()[:16])
    if converter.is_file() and os.access(converter, os.X_OK):
        print('Reusing compiled PiStorm converter', flush=True)
        return converter
    with timed_step('build PiStorm converter'), tempfile.TemporaryDirectory(prefix='converter-', dir=cache) as tmp:
        work = Path(tmp)
        unzip(asset(cache, 'hdf2emu68-source.zip'), work)
        source = work / f'hdf2emu68-{REV}'
        prepare_converter_source(source)
        temporary = work / 'hdf2emu68'
        subprocess.run([compiler, '-include', 'sys/stat.h', '-include', 'strings.h', '-Dstricmp=strcasecmp',
                        str(source / 'hdf2emu68.c'), str(source / 'fatfs/diskio.c'), str(source / 'fatfs/ff.c'),
                        str(source / 'fatfs/ffunicode.c'), '-I', str(source / 'fatfs'), '-O3', '-o', str(temporary)], check=True)
        temporary.replace(converter)
    return converter


@contextmanager
def stream_progress(label, total, state, output=None, interval=15):
    """Keep reporting even when a pipe write or compressor shutdown blocks."""
    stopped = threading.Event()
    started = monotonic()

    def report():
        done = state[0]
        detail = f'{done / 1024**3:.2f}/{total / 1024**3:.2f} GiB ({done / total:.1%})'
        if output is not None:
            detail += f'; compressed output {output.stat().st_size / 1024**3:.2f} GiB'
        prefix = f'PiStorm {label}: ' if label else ''
        print(f'{prefix}{detail}; elapsed {monotonic() - started:.0f}s', flush=True)

    def monitor():
        while not stopped.wait(interval):
            report()

    report()
    thread = threading.Thread(target=monitor, daemon=True)
    thread.start()
    try:
        yield
    finally:
        stopped.set()
        thread.join()
    report()


def compress_streamed_image(prefix, hdf, boot, output, xz_tool='xz', reuse_seed=None, reuse_manifest=None):
    """Publish only after an independent decompression matches every input byte."""
    with timed_step('validate PiStorm boot prefix'):
        expected_size = validate(prefix, hdf, boot, prefix_only=True)
    before = hdf.stat()
    prefix_before = prefix.stat()
    padding = expected_size - prefix_before.st_size - before.st_size
    if padding < 0 or padding > 1024 * 1024:
        raise ValueError('Invalid PiStorm partition padding')
    if reuse_seed and reuse_manifest:
        try:
            xz_reuse.reuse(reuse_seed, reuse_manifest, output,
                           [xz_reuse.Segment(prefix, 0, prefix_before.st_size),
                            xz_reuse.Segment(hdf, 0, before.st_size, True),
                            xz_reuse.Segment(None, 0, padding)], label='PiStorm XZ reuse', xz=xz_tool)
            return
        except xz_reuse.ReuseUnavailable as error:
            print(f'PiStorm XZ reuse unavailable; using ordinary compression: {error}', flush=True)
    else:
        print('PiStorm: no current-run xz seed; using ordinary compression', flush=True)
    partial = output.with_name(output.name + f'.partial.{os.getpid()}')
    expected = hashlib.sha256()
    env = dict(os.environ, TMPDIR=str(prefix.parent), TMP=str(prefix.parent), TEMP=str(prefix.parent))
    try:
        supplied = [0]
        with timed_step('stream and compress PiStorm image'), partial.open('wb') as dest, \
                stream_progress('', expected_size, supplied, partial):
            with subprocess.Popen([xz_tool, '-T0', '-1', '-c'], stdin=subprocess.PIPE, stdout=dest, env=env) as process:
                try:
                    for source in (prefix, hdf):
                        with source.open('rb') as file:
                            while chunk := file.read(4 * 1024 * 1024):
                                expected.update(chunk)
                                process.stdin.write(chunk)
                                supplied[0] += len(chunk)
                    zeros = bytes(padding)
                    expected.update(zeros)
                    process.stdin.write(zeros)
                    supplied[0] += len(zeros)
                    process.stdin.close()
                    if process.wait():
                        raise subprocess.CalledProcessError(process.returncode, process.args)
                except BaseException:
                    process.kill()
                    process.wait()
                    raise
        for source, original in ((hdf, before), (prefix, prefix_before)):
            after = source.stat()
            if (original.st_size, original.st_mtime_ns, original.st_ctime_ns) != (after.st_size, after.st_mtime_ns, after.st_ctime_ns):
                raise ValueError(f'PiStorm stream input changed: {source}')
        with timed_step('verify compressed PiStorm stream'):
            actual, size = hashlib.sha256(), 0
            verified = [0]
            with subprocess.Popen([xz_tool, '-T0', '-d', '-c', str(partial)], stdout=subprocess.PIPE, env=env) as process, \
                    stream_progress('verification', expected_size, verified):
                try:
                    while chunk := process.stdout.read(4 * 1024 * 1024):
                        size += len(chunk)
                        actual.update(chunk)
                        verified[0] = size
                    if process.wait():
                        raise subprocess.CalledProcessError(process.returncode, process.args)
                finally:
                    if process.poll() is None:
                        process.kill()
                        process.wait()
            if size != expected_size or actual.digest() != expected.digest():
                raise ValueError('Compressed PiStorm image differs from boot prefix, patched HDF, or padding')
        partial.replace(output)
    finally:
        partial.unlink(missing_ok=True)


def write_raw_image(prefix, hdf, boot, output):
    """Publish an uncompressed image after verifying the complete byte stream."""
    expected_size = validate(prefix, hdf, boot, prefix_only=True)
    inputs = [(source, source.stat()) for source in (prefix, hdf)]
    padding = expected_size - sum(stat.st_size for _, stat in inputs)
    if padding < 0 or padding > 1024 * 1024:
        raise ValueError('Invalid PiStorm partition padding')
    if output.exists():
        raise FileExistsError(f'Output already exists: {output}')
    partial = output.with_name(output.name + f'.partial.{os.getpid()}')
    expected = hashlib.sha256()
    try:
        supplied = [0]
        with timed_step('write uncompressed PiStorm image'), partial.open('xb') as dest, \
                stream_progress('raw image', expected_size, supplied):
            for source, _ in inputs:
                with source.open('rb') as file:
                    while chunk := file.read(4 * 1024 * 1024):
                        dest.write(chunk)
                        expected.update(chunk)
                        supplied[0] += len(chunk)
            zeros = bytes(padding)
            dest.write(zeros)
            expected.update(zeros)
            supplied[0] += padding
        for source, before in inputs:
            after = source.stat()
            if (before.st_size, before.st_mtime_ns, before.st_ctime_ns) != (after.st_size, after.st_mtime_ns, after.st_ctime_ns):
                raise ValueError(f'PiStorm stream input changed: {source}')
        with timed_step('verify uncompressed PiStorm image'):
            if partial.stat().st_size != expected_size or sha(partial) != expected.hexdigest():
                raise ValueError('Uncompressed PiStorm image differs from input stream')
        partial.replace(output)
    finally:
        partial.unlink(missing_ok=True)


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--model', choices=('pistorm', 'pistorm32lite'), default='pistorm32lite')
    p.add_argument('--hdf', type=Path, required=True)
    p.add_argument('--rom', type=Path, required=True)
    p.add_argument('--output', type=Path, help='Optional explicit artifact filename')
    p.add_argument('--output-dir', type=Path, help='Directory selected by run_distros.sh; defaults to DISTRO_OUT or AVSDEST/distros')
    p.add_argument('--date-stamp', default=os.environ.get('DISTRO_DATE', date.today().strftime('%Y.%m.%d')))
    p.add_argument('--amiberry', type=Path, required=True)
    p.add_argument('--archive', action='store_false', dest='skip_archive', default=False)
    p.add_argument('--skip-archive', action='store_true', help='Keep an uncompressed .img instead of .img.xz')
    p.add_argument('--skip-checksums', action='store_true', help='Suppress separate checksum files (used by distro packaging)')
    p.add_argument('--cache', type=Path, default=ROOT / 'data/cache/pistorm')
    p.add_argument('--reuse-seed', type=Path, help='Current-run Amiga HDF xz archive')
    p.add_argument('--reuse-manifest', type=Path, help='Hashes recorded during seed compression')
    args = p.parse_args()
    if bool(args.reuse_seed) != bool(args.reuse_manifest):
        p.error('--reuse-seed and --reuse-manifest must be supplied together')
    default_output_dir = os.environ.get('DISTRO_OUT', str(Path(os.environ.get('AVSDEST', str(Path.home() / 'Developer/AV-Output'))) / 'distros'))
    output_dir = Path(normalize_path(args.output_dir or (Path(normalize_path(args.output)).parent if args.output else default_output_dir)))
    variant = 'PiStormECS' if args.model == 'pistorm' else 'PiStormAGA'
    if not args.output:
        output_dir = output_dir / f'AmigaVision-{variant}'
    filename = Path(normalize_path(args.output)).name if args.output else f'AmigaVision-{variant}-{args.date_stamp}.img.xz'
    if args.skip_archive and filename.endswith('.img.xz'):
        filename = filename[:-3]
    args.output = output_dir / filename
    for key in ('hdf', 'rom', 'output', 'amiberry', 'cache'):
        setattr(args, key, getattr(args, key).expanduser().resolve())
    suffix = '.img' if args.skip_archive else '.img.xz'
    if args.output in (args.hdf, args.rom) or not str(args.output).endswith(suffix):
        p.error(f'Output must be a separate {suffix} file')
    if args.skip_archive and args.output.exists():
        p.error(f'Output already exists: {args.output}')
    for path in (args.hdf, args.rom, args.amiberry):
        if not path.is_file():
            p.error(f'Required file missing: {path}')
    with args.hdf.open('rb') as f:
        if f.read(4) != b'RDSK':
            p.error('Source must be a whole RDB HDF')
    if args.rom.stat().st_size not in (256 * 1024, 512 * 1024, 1024 * 1024):
        p.error('Expected a raw Kickstart ROM (256/512/1024 KiB)')
    args.cache.mkdir(parents=True, exist_ok=True)
    try:
        args.output.parent.mkdir(parents=True, exist_ok=True)
    except OSError as exc:
        p.error(f"Cannot create output directory {args.output.parent}: {exc.strerror}")
    # Work alongside output for APFS clones and atomic final publication.
    with tempfile.TemporaryDirectory(prefix='.pistorm-', dir=args.output.parent) as tmp:
        work = Path(tmp)
        boot = work / 'boot'
        prepare_boot(args.cache, args.model, boot)
        shutil.copyfile(args.rom, boot / 'kick.rom')
        converter = get_converter(args.cache)
        candidate = work / 'patched.hdf'
        with timed_step("copy HDF and install PiStorm overlay"):
            patch_hdf(args, work, candidate)
        prefix = work / 'boot-prefix.img'
        print('Creating Emu68 boot prefix...', flush=True)
        with timed_step('assemble PiStorm boot prefix'):
            subprocess.run([str(converter), str(candidate), '-fatsize', str(BOOT_PARTITION_MIB), '-fatdir', str(boot),
                            '-output', str(prefix), '-prefix-only'], check=True)
        if args.skip_archive:
            write_raw_image(prefix, candidate, boot, args.output)
        else:
            compress_streamed_image(prefix, candidate, boot, args.output,
                                    reuse_seed=args.reuse_seed, reuse_manifest=args.reuse_manifest)
    if not args.skip_checksums:
        with timed_step('PiStorm checksums'):
            checksums = write_checksums(args.output)
        print(f"SHA256 {checksums['sha256']}\nMD5 {checksums['md5']}")
    print(f'Created {args.output}\nPrototype: hardware testing required.')


if __name__ == '__main__':
    main()
