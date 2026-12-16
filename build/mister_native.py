"""Native macOS assembly of the Mr. Fusion installer."""
from contextlib import contextmanager
from pathlib import Path
import hashlib
import plistlib
import re
import shutil
import struct
import subprocess
import tempfile

SUPPORT = Path(__file__).parent / 'mister_standalone'
MIB = 1024**2
VOLUME_LABEL = 'AmigaVision'


@contextmanager
def attach(image):
    result = subprocess.check_output(['hdiutil', 'attach', '-nomount', '-plist',
                                      '-imagekey', 'diskimage-class=CRawDiskImage', image])
    devices = [item['dev-entry'] for item in plistlib.loads(result)['system-entities']
               if 'dev-entry' in item]
    disk, = [d for d in devices if re.fullmatch('/dev/disk[0-9]+', d)]
    try:
        if not re.fullmatch('/dev/disk[0-9]+', disk) or not {disk+'s1', disk+'s3'} <= set(devices):
            raise ValueError(f'Unexpected image devices {devices}')
        yield disk
    finally:
        subprocess.run(['hdiutil', 'detach', disk], check=True)


@contextmanager
def mounted(device, root, *, readonly=False):
    root.mkdir()
    subprocess.run(['diskutil', 'mount', *(['readOnly'] if readonly else []), '-mountPoint', root, device], check=True)
    try:
        yield root
    finally:
        subprocess.run(['diskutil', 'unmount', device], check=True)


def reserve_fat(image):
    # Move the three initial system clusters before adding files. Reserve
    # 8 MiB for the FAT so first boot can address any MBR-sized card.
    base = 128*MIB
    with image.open('r+b') as f:
        f.seek(base)
        b = bytearray(f.read(6144))
        fat, length, heap, count, root = struct.unpack_from('<5I', b, 80)
        sectors = struct.unpack_from('<Q', b, 72)[0]
        if (b[3:11] != b'EXFAT   ' or b[108:111] != bytes([9,11,1]) or root != 4 or
                heap < fat+length or count != (sectors-heap)//2048):
            raise ValueError('Unexpected newfs_exfat geometry')
        f.seek(base + heap*512)
        system = bytearray(f.read(3*MIB))
        if system[0] != 7 or any(system[1:MIB]):
            raise ValueError('Expected a newly formatted exFAT volume')
        bitmap = next(i for i in range(2*MIB, 2*MIB+512, 32) if system[i]==0x81)
        if struct.unpack_from('<I', system, bitmap+20)[0] != 2:
            raise ValueError('Unexpected bitmap location')
        heap = max(heap, ((fat+16384+2047)//2048)*2048)
        count = (sectors-heap)//2048
        struct.pack_into('<Q', system, bitmap+24, (count+7)//8)
        struct.pack_into('<III', b, 84, heap-fat, heap, count)
        checksum = 0
        for i, byte in enumerate(b[:5632]):
            if i not in (106,107,112):
                checksum = (((checksum >> 1) | (checksum << 31)) + byte) & 0xffffffff
        b[5632:] = struct.pack('<I', checksum)*128
        f.seek(base)
        f.write(b*2)
        f.seek(base+(fat+length)*512)
        f.write(bytes((heap-fat-length)*512))
        f.seek(base+heap*512)
        f.write(system)


def assemble(args, work, assets, payload, size, image):
    with image.open('w+b') as f:
        f.write((assets/'fusion.bin').read_bytes())
        f.seek(446)
        table = f.read(64)
        if struct.unpack_from('<II', table, 24) != (2048,8192) or table[20]!=0xa2:
            raise ValueError('Unexpected Mr. Fusion boot partition')
        f.seek(446)
        for kind,start,length in [(11,10240,251904),(162,2048,8192),(7,262144,size//512-262144)]:
            f.write(struct.pack('<B3sB3sII',0,b'\xfe\xff\xff',kind,b'\xfe\xff\xff',start,length))
        f.truncate(size)
    with attach(image) as disk:
        # The verified prefix ends inside release.7z. FAT directory entries
        # beyond that point (including Scripts) have no backing data. Keep
        # only complete boot files and create a clean FAT on the work image.
        boot = work/'boot'
        (boot/'extlinux').mkdir(parents=True)
        with mounted(disk+'s1',work/'original', readonly=True) as original:
            for name in ('de10-nano.rbf', 'de10_nano_hdmi_config.bin',
                         'dump_adv7513_edid.bin', 'dump_adv7513_regs.bin',
                         'socfpga_cyclone5_de10_nano.dtb', 'zImage', 'extlinux/extlinux.conf'):
                shutil.copyfile(original/name, boot/name)
        subprocess.run(['newfs_msdos','-F','16','-v','MRFUSION',disk+'s1'],check=True)
        subprocess.run(['newfs_exfat','-c','2048','-v',VOLUME_LABEL,disk+'s3'],check=True)
    reserve_fat(image)
    with attach(image) as disk:
        with mounted(disk+'s1',work/'setup') as setup:
            shutil.copytree(boot,setup,dirs_exist_ok=True,copy_function=shutil.copyfile)
            configure_boot(setup, args, assets, size)
        subprocess.run(['fsck_msdos','-n',disk+'s1'],check=True)
        with mounted(disk+'s3',work/'data') as data:
            shutil.copytree(payload,data,dirs_exist_ok=True,copy_function=shutil.copyfile)
            (data/'games/Amiga/shared').mkdir(parents=True,exist_ok=True)
            for src,dest in [(assets/'MiSTer','MiSTer'),(assets/'Minimig.rbf','_Computer/Minimig.rbf'),
                             (args.rom,'games/Amiga/AmigaVision.rom'),(args.saves,'games/Amiga/AmigaVision-Saves.hdf'),
                             (args.hdf,'games/Amiga/AmigaVision.hdf')]:
                print(f'Copying {dest}',flush=True)
                shutil.copyfile(src,data/dest)
            (data/'.amigavision-installer').write_text(args.video_profile+'\n')
        subprocess.run(['fsck_exfat','-n',disk+'s3'],check=True)
    return image


def installer_archive(setup, assets):
    # Linux unpacks the external newc archive over its built-in initramfs.
    # Only replace the installer, leaving upstream init and drivers intact.
    # Keep Unix executable modes intact even when building onto an exFAT drive.
    with tempfile.TemporaryDirectory(prefix='mister-initrd-') as directory:
        pack_installer(setup, Path(directory), assets)


def pack_installer(setup, overlay, assets):
    script = Path('etc/init.d/S99install-MiSTer.sh')
    (overlay/script).parent.mkdir(parents=True)
    shutil.copyfile(SUPPORT/'install.sh',overlay/script)
    (overlay/script).chmod(0o755)
    selector = overlay/'etc/display.arm'
    shutil.copyfile(SUPPORT/'display.arm', selector)
    selector.chmod(0o755)
    entries = [str(script), 'etc/display.arm']
    for name in ('setup.ttf', 'LibreBaskerville-OFL.txt'):
        shutil.copyfile(SUPPORT/name, overlay/'etc'/name)
        entries.append('etc/'+name)
    for name in ('wifi.sh', 'update_all.sh'):
        shutil.copyfile(assets/name, overlay/'etc'/name)
        entries.append('etc/'+name)
    # Fail the build if a fallback screen is missing.
    for screen in ('splash', 'display', 'manual', 'install', 'resize', 'finish', 'error'):
        name = screen + '.png'
        shutil.copyfile(SUPPORT/name, overlay/'etc'/name)
        entries.append('etc/'+name)
    for step in range(1, 15):
        name = f'av-{step:02}.png'
        shutil.copyfile(SUPPORT/'errors'/name, overlay/'etc'/name)
        entries.append('etc/'+name)
    with (setup/'av.cpio').open('wb') as output:
        subprocess.run(['cpio','-o','-H','newc'],cwd=overlay,input=('\n'.join(entries)+'\n').encode(),
                       stdout=output,check=True)


def configure_usb(setup):
    """Match the DE10-Nano USB1 host wiring used by MiSTer's Linux DTB."""
    path = setup / 'socfpga_cyclone5_de10_nano.dtb'
    tree = bytearray(path.read_bytes())
    # Pin the layout and reset-controller phandle to Mr. Fusion v2.10.
    if hashlib.sha256(tree).hexdigest() != '66b6faee2fce0051d84db0a7e330af50efbf4c927929dc9975e8703dcaac09d2':
        raise ValueError('Review the Mr. Fusion USB1 device tree before updating the pin')

    # Insert FDT_PROP records at the start of the hardware node, leaving
    # USB0, the overlay fixups and U-Boot's framebuffer setup untouched.
    node = struct.pack('>I', 1) + b'usb@ffb40000'.ljust(16, b'\0')
    insert = tree.index(node) + len(node)
    strings = struct.unpack_from('>I', tree, 12)[0]
    props = bytearray()
    for name, value in (
        (b'resets', struct.pack('>II', 0x1d, 35)),  # rstmgr, USB1
        (b'reset-names', b'dwc2\0'),
        (b'dr_mode', b'host\0'),
        (b'disable-over-current', b''),  # DWC2 ULPI VBUS indicator selection
    ):
        props.extend(struct.pack('>III', 3, len(value), len(tree) - strings))
        props.extend(value.ljust((len(value)+3) & ~3, b'\0'))
        tree.extend(name + b'\0')
    struct.pack_into('>I', tree, 32, len(tree) - strings)
    tree[insert:insert] = props
    struct.pack_into('>I', tree, 4, len(tree))
    struct.pack_into('>I', tree, 12, strings + len(props))
    struct.pack_into('>I', tree, 36, strings + len(props) - struct.unpack_from('>I', tree, 8)[0])
    path.write_bytes(tree)


def configure_boot(setup, args, assets, size):
    configure_usb(setup)
    installer_archive(setup, assets)
    conf = setup/'extlinux/extlinux.conf'
    text = conf.read_text()
    if text.count('KERNEL ../zImage') != 1:
        raise ValueError('Unexpected Mr. Fusion boot menu')
    conf.write_text(text.replace('KERNEL ../zImage','KERNEL ../zImage\n\tINITRD ../av.cpio'))
    shutil.copyfile(args.release_file or assets/'release.7z',setup/'release.7z')
    shutil.copyfile(SUPPORT/'splash.png', setup/'splash.png')
    shutil.copyfile(SUPPORT/'grow.arm',setup/'grow')
    (setup/'payload-layout').write_text(f'262144 {size//512-262144}\n')
