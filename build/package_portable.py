"""Build the content disk and matching overlay from one completed stage."""
import argparse
import csv
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import signal
import stat
import subprocess
from tempfile import mkdtemp, TemporaryDirectory
from uuid import uuid4

from lhafile import BadLhafile, LhaFile

import avs_util  # Import before avs_fs (mutual imports).
import avs_paths
from artifact_checksums import write_checksums
from avs_fs import build_pfs
from avs_image_update import (amiga_component, atomic_json, digest, make_script, manifest_path,
                              metadata, signature_matches, stat_signature)
from avs_imager import load_workspace_state, walk_tree_stats
from avs_partition_layout import DEFAULT_IMAGE_SIZE_BYTES, partition_layout
from package_distros import compress_xz, timed_stage

BUILD = Path(__file__).resolve().parent
REPO = BUILD.parent
# PFS reserves one byte of the stock cloner's filenamesize=96.
MAX_FILENAME_BYTES = 95
PROFILES = {'AGA': ('avs-highres', 'avs'), 'ECS': ('avs-ecs', 'avs-ecs-medres')}
WHDLOAD = re.compile(rb'\$VER: WHDLoad \d+\.\d+[^\x00\r\n]*')


def native_path(root, relative):
    for name in relative.split('/'):
        if not root.is_dir():
            return None
        matches = [path for path in root.iterdir() if path.name.casefold() == name.casefold()]
        if len(matches) > 1:
            raise ValueError(f'Ambiguous runtime source: {root / name}')
        if not matches:
            return None
        root = matches[0]
    return root if root.is_file() else None


def runtime_files(workspace):
    with (BUILD / 'portable-runtime.tsv').open(newline='') as manifest:
        for row in csv.DictReader(manifest, delimiter='\t'):
            spec = row['source']
            destination = row['destination']
            if spec.casefold().startswith('dh0/devs/kickstarts/'):
                if destination != 'Runtime/' + spec[4:]:
                    raise ValueError(f'Unexpected Kickstart destination: {destination}')
            source = None
            version = None
            if spec.startswith('portable/'):
                source = BUILD / spec
            elif spec.startswith('repo/'):
                source = REPO / spec.removeprefix('repo/')
            elif spec.startswith('DH0/'):
                for candidate in spec.removeprefix('DH0/').split('|'):
                    source = native_path(workspace / 'DH0', candidate)
                    if source is None:
                        continue
                    if destination == 'Runtime/WHDLoad/WHDLoad':
                        match = WHDLOAD.search(source.read_bytes())
                        if not match:
                            source = None
                            continue
                        version = match[0].decode('ascii', errors='replace')
                    break
            if source is None or not source.is_file():
                raise ValueError(f'Missing required provider for {destination}: {spec}')
            if not source.stat().st_size:
                raise ValueError(f'Empty runtime provider: {source}')
            sidecar = source.with_name(source.name + '.uaem')
            metadata = sidecar.read_text(encoding='utf-8') if sidecar.is_file() else None
            if metadata is not None and metadata.partition(' ')[0].lower() != row['protection']:
                raise ValueError(f'Unexpected Amiga protection bits: {source}')
            if not metadata and spec.startswith('DH0/') and row['protection'] != '----rwed':
                raise ValueError(f'Missing required Amiga metadata: {source}')
            yield source, destination, metadata or f"{row['protection']} 2020-02-02 22:22:22.00", version


def check_stage(root, variant, stage_id, stock):
    state = load_workspace_state(root)
    stage = state.get('completed_stage', {})
    config, profile = ('AmigaVision-ECS', 'ecs') if variant == 'ECS' else ('AmigaVision', 'any')
    if (not stage_id or stage.get('id') != stage_id or stage.get('config') != config
            or stage.get('profile') != profile or not state.get('archive_tree_cache_key')):
        raise ValueError(f'Incomplete, stale or wrong-edition {variant} preparation: {root}')
    if stock is None:
        if stage.get('mode') != 'prepare':
            raise ValueError('Stock completion evidence required')
    else:
        if (not stock.is_file() or not stock.stat().st_size or stock.name != config + '.hdf'
                or (root / 'target.hdf').resolve() != stock):
            raise ValueError(f'Wrong stock image: {stock}')
        if stage.get('mode') == 'incremental':
            result = json.loads(manifest_path(stock).read_text())
            if (result['profile'] != config or result['image'] != str(stock)
                    or not signature_matches(stock, result['image_signature'])):
                raise ValueError('Stock image does not match its successful update')
        elif stage.get('mode') != 'full' or (root / 'image-update.status').read_text().strip() != 'OK ' + stage_id:
            raise ValueError('Stock clone did not confirm success')

    content = root / 'DH1'
    for path, source in zip(('AVS', 'AVS-MedRes'), PROFILES[variant]):
        for name in ('AVS', 'AVSMenu', 'AVSHelper'):
            provider = 'avs' if name == 'AVS' else source
            if digest(content / path / name) != digest(REPO / 'data' / provider / name):
                raise ValueError(f'Wrong {variant} launcher: {path}/{name}')
        for name in ('AVS.conf', 'AVS.conf.base', 'avs-load-prefs', '.search/index', '.dir'):
            if not (content / path / name).is_file():
                raise ValueError(f'Incomplete profile: {path}/{name}')
        if not any((content / path / 'Options.avs').glob('*.run')):
            raise ValueError(f'Missing stock Options in {path}')
    for drawer in ('WHD', 'Music'):
        if not (content / drawer).is_dir() or not any((content / drawer).iterdir()):
            raise ValueError(f'Missing stock drawer: {drawer}')
    return state


def fingerprint(root, stock):
    """Include sidecars and file identities, without rehashing gigabytes of payload."""
    stamp = hashlib.sha256()
    for volume in ('DH0', 'DH1'):
        tree = root / volume
        if tree.is_symlink() or not tree.is_dir():
            raise ValueError(f'Invalid stock stage: {tree}')
        for relative, dirs, files in walk_tree_stats(str(tree)):
            seen = set()
            for name, info, link in dirs + files:
                if link or not (stat.S_ISDIR(info.st_mode) or stat.S_ISREG(info.st_mode)):
                    raise ValueError(f'Unsupported staged node: {tree / relative / name}')
                stamp.update(repr((volume, relative, name, stat_signature(info))).encode())
                if volume == 'DH1' and not name.endswith('.uaem'):
                    decoded = amiga_component(name)
                    if (any(ord(c) > 255 or c in '/:\0' for c in decoded)
                            or decoded in {'.', '..'} or len(decoded) > MAX_FILENAME_BYTES
                            or decoded.casefold() in seen):
                        raise ValueError(f'Unsupported or colliding Amiga name: {tree / relative / name}')
                    seen.add(decoded.casefold())
    stamp.update(digest(root / '.workspace-state.json').encode())
    if stock:
        stamp.update(str(stat_signature(stock.stat())).encode())
    return stamp.hexdigest()


def assemble(root, job, variant):
    files = list(runtime_files(root))
    seen = set()
    for _, name, _, _ in files:
        if (name.casefold() in seen or any(part in ('', '.', '..') or ':' in part
                                          or len(part) > MAX_FILENAME_BYTES for part in name.split('/'))):
            raise ValueError(f'Invalid or duplicate runtime destination: {name}')
        seen.add(name.casefold())
    reserved = {path.split('/')[0] for path in seen}
    entries = []
    for child in (root / 'DH1').iterdir():
        if amiga_component(child.name.removesuffix('.uaem')).casefold() in reserved:
            raise ValueError(f'Portable would overwrite {child}')
        if amiga_component(child.name).casefold() == '.backdrop':
            entries = child.read_text(encoding='latin-1').splitlines()
    records = []
    for source, name, attributes, version in files:
        if name == 'Runtime/C/avs-launcher-start':
            expected = native_path(REPO / 'configs/Layers/Base', source.relative_to(root).as_posix())
            if not expected or digest(source) != digest(expected):
                raise ValueError(f'Incorrect stock helper: {name}')
        if name == 'Runtime/S/WHDLoad.prefs':
            layer = 'ECS' if variant == 'ECS' else 'Base'
            if digest(source) != digest(REPO / 'configs/Layers' / layer / 'DH0/S/WHDLoad.prefs'):
                raise ValueError(f'Incorrect {variant} preferences')
        # The native disk copy and LhA use exactly the same runtime.
        destination = job / 'members' / name
        destination.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(source, destination)
        Path(str(destination) + '.uaem').write_text(attributes, encoding='utf-8')
        protection, comment = metadata(destination)
        records.append(dict(path=name, source=str(source), sha256=digest(destination),
                            bytes=destination.stat().st_size, protection=protection.lower(),
                            comment=comment, attributes=attributes.rstrip(),
                            **({'version': version} if version else {})))
    # Workbench Leave Out uses a volume-relative path. Keep it outside LhA's members/.
    launcher = ':AmigaVision Portable'
    entries = [line for line in entries if line.casefold() != launcher.casefold()]
    desktop = job / 'desktop'
    desktop.mkdir()
    (desktop / '.backdrop').write_text('\n'.join(entries + [launcher]) + '\n', encoding='latin-1')
    (desktop / '.backdrop.uaem').write_text('----rwed 2020-02-02 22:22:22.00')
    return records


def clone(root, job, image, device, volume, emulator, kickstart):
    cloner = REPO / 'data/cloner'
    shutil.copyfile(cloner / 'boot.adf', job / 'boot.adf')
    config = (cloner / 'template.uae').read_text()
    config = config.replace('$AVSTEMP', str(job)).replace('$KICKSTART_ROM', str(kickstart))
    config = config.replace('$AVSCONTENT', os.environ.get('AVSCONTENT', '').strip('"'))
    config += f'\nuaehf2=dir,ro,AVSRC:AVSRC:{root / "DH1"},-128\n'
    (job / 'cfg.uae').write_text(config)
    (job / 'cloner-temp').mkdir()
    for command, dest in [('Wait', 'image-update-wait'), ('lha', 'lha')]:
        source = native_path(root / 'DH0', 'C/' + command)
        if not source:
            raise ValueError(f'Missing staged command: C/{command}')
        shutil.copyfile(source, job / dest)
    token = uuid4().hex
    commands = [
        f'Copy AVSRC:#? {device}: ALL CLONE QUIET',
        f'Copy tmp:members/#? {device}: ALL CLONE QUIET',
        f'Copy tmp:desktop/.backdrop {device}:.backdrop CLONE QUIET',
        'Assign ENV: RAM:',  # LhA defaults on the minimal cloner boot.
        'tmp:lha -a -z -H2 -r a tmp:overlay.lha tmp:members/',
        'tmp:lha t tmp:overlay.lha',
    ]
    script = make_script([(device, 0)], [], [], True, token,
                         volume_names={device: volume}, extra_commands=commands)
    (job / 'clone').write_text(script, encoding='latin-1')
    (job / 'clone.uaem').write_text('-s--rwed 2020-02-02 22:22:22.00')
    target = job / 'target.hdf'
    target.symlink_to(image)
    try:
        with (job / 'amiberry.log').open('w') as log:
            subprocess.run([emulator, '-f', str(job / 'cfg.uae')], check=True,
                           stdout=log, stderr=subprocess.STDOUT)
        if (job / 'image-update.status').read_text().strip() != 'OK ' + token:
            raise ValueError(f'Clone failed, see {job}/image-update-command.log')
    finally:
        target.unlink(missing_ok=True)


def verify_overlay(archive, runtime):
    expected = {row['path']: row for row in runtime}
    with archive.open('rb') as stream:
        lha = LhaFile(stream)
        for info in lha.infolist():
            name = info.filename.replace('\\', '/')
            row = expected.pop(name, None)
            if not row or hashlib.sha256(lha.read(info.filename)).hexdigest() != row['sha256']:
                raise ValueError(f'Unexpected or corrupt overlay member: {name}')
            comment = info.comment or ''
            if isinstance(comment, bytes):
                comment = comment.decode('latin-1')
            if comment != row['comment']:
                raise ValueError(f'Wrong overlay comment: {name}')
            # Native level 2 writes the Amiga protection mask in the attribute byte.
            stream.seek(info.header_offset + 19)
            if stream.read(2) != bytes([64 if row['protection'] == '-s--rwed' else 0, 2]):
                raise ValueError(f'Wrong protection or header level: {name}')
        if expected:
            raise ValueError(f'Missing overlay members: {list(expected)}')


def verify_rdb(image, device, cylinders):
    raw = subprocess.check_output(['rdbtool', '-r', str(image), 'json'], text=True)
    disk = json.loads(raw)
    rdb = disk['rdb']
    parts, drivers = rdb['partitions'], rdb['filesystems']
    if len(parts) != 1 or len(drivers) != 1:
        raise ValueError('Portable image must contain one partition and one filesystem driver')
    part, driver = parts[0], drivers[0]
    env, physical = part['dos_env'], rdb['physical_drive']
    # rdbtool can guess a different raw CHS factorization for larger files.
    # The stored RDB geometry controls how AmigaOS addresses this partition.
    geometry = {'block_bytes': disk['blkdev']['block_bytes'], 'cylinders': physical['cyls'],
                'heads': physical['heads'], 'sectors': physical['secs']}
    expected_bytes = (cylinders + 2) * 16 * 63 * 512
    if (part['name'] != device or part['bootable'] or not part['automount']
            or env['dos_type_str'] != 'PDS3' or driver['dostype_str'] != 'PDS3'
            or geometry != {'block_bytes': 512, 'cylinders': cylinders + 2, 'heads': 16, 'sectors': 63}
            or env['low_cyl'] != 1 or env['high_cyl'] != cylinders
            or image.stat().st_size != expected_bytes):
        raise ValueError(f'Unexpected Portable RDB layout: {image}')
    return {'geometry': geometry, 'partition': part, 'driver_version': driver['version']}


def publish(candidate, output, names):
    # Link only finished, immutable artifacts. Publish the inventory last.
    # Exclusive creation also protects competing builders and dangling symlinks.
    try:
        for name in names:
            source = candidate / name
            with source.open('rb') as stream:
                os.fsync(stream.fileno())
            os.link(source, output / name)
    except BaseException:
        for name in reversed(names):
            path = output / name
            if not path.is_symlink() and path.exists() and path.samefile(candidate / name):
                path.unlink()
        raise


def package(args, job, receipt, state, candidate):
    root, variant = args.workspace, args.variant
    name = f'AmigaVision-Portable-{variant}-{args.version}'
    image, archive = candidate / (name + '.hdf'), candidate / (name + '.lha')
    artifacts = [image, archive]
    if args.xz:
        artifacts.append(candidate / (image.name + '.xz'))
    report = candidate / (image.name + '.build.json')
    names = [p.name + ext for p in artifacts for ext in ('.sha256.txt', '.md5.txt')]
    names += [p.name for p in artifacts] + [report.name]
    for filename in names:
        path = args.output / filename
        if path.exists() or path.is_symlink():
            raise FileExistsError(f'Output already exists: {path}')
    if not args.kickstart.is_file() or not args.kickstart.stat().st_size:
        raise ValueError(f'Missing build Kickstart: {args.kickstart}')
    device, volume = 'AVP' + variant, 'AmigaVision ' + variant
    with timed_stage('Portable runtime and sizing'):
        runtime = assemble(root, job, variant)
        size = sum(avs_util.get_dir_size(str(path), 512)
                   for path in (root / 'DH1', job / 'members', job / 'desktop'))
        partitions = partition_layout({device: size}, DEFAULT_IMAGE_SIZE_BYTES)
        cylinders = partitions[0][1]
    with timed_stage('Portable RDB creation'):
        build_pfs(str(image), str(job), True, partitions, first_bootable=False)
        disk = image.stat()
        if disk.st_size - disk.st_blocks * 512 > shutil.disk_usage(candidate).free:
            raise ValueError(f'Insufficient space for {disk.st_size:,}-byte image in {args.output}')
    with timed_stage('Portable native clone and overlay'):
        clone(root, job, image, device, volume, args.amiberry, args.kickstart)
        shutil.copyfile(job / 'overlay.lha', archive)
        verify_overlay(archive, runtime)
        rdb = verify_rdb(image, device, cylinders)
    if args.xz:
        compress_xz(image, artifacts[-1], 'xz', preset=args.xz_preset)
    checksums = {path.name: write_checksums(path) for path in artifacts}
    if fingerprint(root, args.stock) != receipt['fingerprint']:
        raise ValueError('Stock stage or image changed during packaging')
    provenance = {
        **receipt, 'version': args.version, 'stage': state['completed_stage'],
        'base': state['base_hdf'], 'base_fingerprint': state['base_hdf_cache_dir'],
        'archives': state['archive_tree_cache_key'],
        'volume': volume, 'rdb': rdb, 'filesystem_sha256': digest(REPO / 'data/pfs3/pfs3.bin'),
        'launchers': {profile: {name: digest(root / 'DH1' / profile / name)
                                for name in ('AVS', 'AVSMenu', 'AVSHelper', '.search/index')}
                      for profile in ('AVS', 'AVS-MedRes')},
        'lha_sha256': digest(job / 'lha'), 'runtime': runtime, 'checksums': checksums,
    }
    report.write_text(json.dumps(provenance, indent=2) + '\n')
    publish(candidate, args.output, names)
    for path in artifacts:
        print(args.output / path.name, flush=True)


def check_paths(output, temp, base, workspace=None):
    """Check both destinations before preparation and again with the actual stage."""
    protected = [avs_paths.env_path('AVSCONTENT'), base, avs_paths.cache_root(),
                 avs_paths.env_path('AVSTEMP'), avs_paths.env_path('ECS_TEMP'),
                 avs_paths.env_path('MINI_TEMP'), workspace]
    # Make can override the cleanup root independently of the Python cache.
    cache = avs_paths.env_path('BUILD_CACHE_ROOT')
    if cache:
        protected.extend(Path(cache) / 'build' / name for name in ('ecs', 'mini'))
    for source in protected:
        if source:
            root = Path(source).resolve()
            for name, path in (('PORTABLE_OUT', output), ('PORTABLE_TEMP', temp)):
                if path.is_relative_to(root):
                    raise ValueError(f'{name} must be outside {root}: {path}')


def build(args):
    if args.check_paths:
        check_paths(args.output, args.temp, args.base or avs_paths.base())
        return
    if not re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9._-]*', args.version):
        raise ValueError(f'Invalid release version: {args.version!r}')
    if args.retry:
        saved = json.loads(args.retry.read_text())
        if saved['variant'] not in PROFILES:
            raise ValueError('Unknown edition in retry receipt')
        args.workspace, args.variant = Path(saved['workspace']).resolve(), saved['variant']
        args.stage_id = saved['stage_id']
        args.stock = Path(saved['stock']).resolve() if saved['stock'] else None
    root = args.workspace
    state = check_stage(root, args.variant, args.stage_id, args.stock)
    check_paths(args.output, args.temp, state['base_hdf'], root)
    receipt = {
        'workspace': str(root), 'variant': args.variant, 'stage_id': args.stage_id,
        'stock': str(args.stock) if args.stock else None, 'fingerprint': fingerprint(root, args.stock),
        'inventory_sha256': digest(BUILD / 'portable-runtime.tsv'),
        'catalogue_sha256': digest(REPO / 'data/db/titles.csv'),
        'revision': subprocess.check_output(['git', 'rev-parse', 'HEAD'], cwd=REPO, text=True).strip(),
    }
    if args.retry and saved != receipt:
        raise ValueError('Preparation, stock image or revision changed since failure')
    args.temp.mkdir(parents=True, exist_ok=True)
    job = Path(mkdtemp(prefix=args.variant + '-clone-', dir=args.temp))
    atomic_json(job / 'retry.json', receipt)
    print(f'Portable work: {job}', flush=True)
    try:
        args.output.mkdir(parents=True, exist_ok=True)
        with TemporaryDirectory(prefix='.portable-', dir=args.output) as temp:
            package(args, job, receipt, state, Path(temp))
    except BaseException:
        print(f'Preparation retained. Retry with make portable-retry PORTABLE_RECEIPT="{job}/retry.json"', flush=True)
        raise
    if not args.keep:
        shutil.rmtree(job)


def main():
    parser = argparse.ArgumentParser(description=__doc__)

    def absolute(value):
        return Path(value).resolve()

    parser.add_argument('--check-paths', action='store_true', help='check destinations before preparing a stage')
    parser.add_argument('--base-dir', '-b', '--base-hdf', dest='base')
    parser.add_argument('--variant', choices=PROFILES)
    parser.add_argument('--workspace', type=absolute)
    parser.add_argument('--stage-id')
    parser.add_argument('--stock', type=absolute)
    parser.add_argument('--retry', type=absolute)
    parser.add_argument('--output', required=True, type=absolute)
    parser.add_argument('--temp', required=True, type=absolute)
    parser.add_argument('--version', required=True)
    parser.add_argument('--amiberry', required=True)
    parser.add_argument('--kickstart', required=True, type=absolute)
    parser.add_argument('--keep', action='store_true')
    parser.add_argument('--xz', action='store_true')
    parser.add_argument('--xz-preset', type=int, choices=range(10), default=1)
    args = parser.parse_args()
    if args.check_paths:
        if args.retry or args.variant or args.workspace or args.stage_id or args.stock:
            parser.error('--check-paths precedes preparation')
    elif args.retry:
        if args.variant or args.workspace or args.stage_id or args.stock:
            parser.error('--retry replaces all preparation arguments')
    elif not (args.variant and args.workspace and args.stage_id):
        parser.error('supply --variant, --workspace and --stage-id or --retry')
    signal.signal(signal.SIGTERM, signal.default_int_handler)
    try:
        build(args)
    except KeyboardInterrupt:
        parser.exit(130, 'Portable packaging interrupted\n')
    except (OSError, ValueError, KeyError, EOFError, BadLhafile, subprocess.CalledProcessError) as error:
        parser.exit(1, f'Portable build failed: {error}\n')


if __name__ == '__main__':
    main()
