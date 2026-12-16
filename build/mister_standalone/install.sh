#!/bin/sh
# AmigaVision variant of Mr. Fusion's S99install-MiSTer.sh.
# Mr. Fusion copyright 2024 Michael Smith and contributors, GPL-3.0.
# Unlike upstream, NEVER format the payload partition or put HDFs in RAM.
[ "$1" = start ] || exit 0
set -eu
# The published kernel has no framebuffer console. Feed fbv its own quit
# key so that the USB keyboard remains available for the resolution prompt.
screen() {
  if [ "$1" != display ] && [ "$1" != manual ] && /etc/display.arm "$1"; then return 0; fi
  printf q | fbv -fciu "/etc/$1.png" >/dev/null 2>&1 || true
}
stage=01
release_mounted=no
data_mounted=no
fail() {
  status=$?
  trap - EXIT
  set +e
  set +x
  echo "Stage $stage failed with status $status" >&2
  if [ "$data_mounted" = yes ]; then umount /mnt/data; fi
  if [ "$release_mounted" = yes ]; then
    if mount -o remount,rw /dev/mmcblk0p1 /mnt/release; then
      cp /tmp/av.log /mnt/release/AV-ERROR.TXT
      sync
    fi
    umount /mnt/release
  fi
  sync
  /etc/display.arm "$stage" || printf q | fbv -fciu "/etc/av-$stage.png" >/dev/null 2>&1
  exit 1
}
trap fail EXIT
exec 2>/tmp/av.log
set -x
chvt 1
exec </dev/tty1 >/dev/tty1
clear
mkdir -p /mnt/release /mnt/data /tmp/release
mount -r /dev/mmcblk0p1 /mnt/release
release_mounted=yes
# U-Boot chooses the installer mode before MiSTer.ini takes effect.
fb_size=$(cat /sys/class/graphics/fb0/virtual_size || echo unknown)
echo "Installer framebuffer (width,height) $fb_size" >&2
stage=02
mount.exfat-fuse /dev/mmcblk0p3 /mnt/data
data_mounted=yes
stage=03
# Check identity before any partition table or bootloader writes.
[ -f /mnt/data/.amigavision-installer ]
[ -s /mnt/data/games/Amiga/AmigaVision.hdf ]
[ -s /mnt/data/games/Amiga/AmigaVision-Saves.hdf ]
[ -s /mnt/data/games/Amiga/AmigaVision.rom ]
printf 'Installer framebuffer (width,height) %s\n' "$fb_size" >/mnt/data/AV-VIDEO.TXT
cd /tmp/release
stage=04
screen splash
7zr x /mnt/release/release.7z >&2
stage=05
screen install
clear
echo 'Installing MiSTer and AmigaVision...'
echo 'Please leave the power on until MiSTer restarts.'
[ -s files/linux/uboot.img ]
# Refresh only release-owned files. A failed copy can leave a short linux.img.
mkdir -p /mnt/data/linux /mnt/data/Scripts
cp -r files/linux/. /mnt/data/linux/
cmp files/linux/linux.img /mnt/data/linux/linux.img
stage=13
cp files/menu.rbf files/MiSTer_example.ini /mnt/data/
cp files/Scripts/update.sh /mnt/data/Scripts/
for script in wifi.sh update_all.sh; do
  cp "/etc/$script" "/mnt/data/Scripts/$script"
  cmp "/etc/$script" "/mnt/data/Scripts/$script"
done
for name in wpa_supplicant.conf samba.sh; do
  if [ -f "/mnt/release/$name" ]; then cp "/mnt/release/$name" /mnt/data/linux/; fi
done
# Same locally administered unicast MAC policy as Mr. Fusion.
stage=14
MAC=$(hexdump -n 5 -ve '1/1 ":%02X"' /dev/urandom)
printf 'ethaddr=02%s\n' "$MAC" >/mnt/data/linux/u-boot.txt

stage=06
profile=$(cat /mnt/data/.amigavision-installer)
# Keep the keyboard-only screen as a fallback for unexpected framebuffer formats.
if [ "$profile" = ask ] && ! profile=$(/etc/display.arm); then
  screen display
  echo 'AmigaVision display setup'
  echo '1: 1080p / 4K TV (default)   2: 1200p   3: 1280p   4: 1440p   5: 1600p'
  echo 'Type a number and press Enter'
  answer=''
  if read -r -n 1 -t 30 answer && [ -n "$answer" ]; then
    screen manual
    while read -r -n 1 key && [ -n "$key" ]; do
      case "$key" in [1-5]) answer=$key;; esac
    done
  fi
  case "$answer" in
    2) profile=1200p;; 3) profile=1280p;; 4) profile=1440p;; 5) profile=1600p;; *) profile=1080p;;
  esac
fi
if [ -f /mnt/data/AV-INPUT.TXT ]; then
  usb=/proc/device-tree/soc/usb@ffb40000
  if [ -f "$usb/disable-over-current" ]; then
    echo 'MiSTer USB1 configuration active' >>/mnt/data/AV-INPUT.TXT
  fi
  grep -E '^(N: Name|H: Handlers)' /proc/bus/input/devices >>/mnt/data/AV-INPUT.TXT || true
  dmesg | grep -Ei 'dwc2|usb [0-9]|hid-generic|usbhid' | tail -50 >>/mnt/data/AV-INPUT.TXT || true
fi
cp "/mnt/data/AmigaVision Video Profiles/Standalone-$profile.ini" /mnt/data/MiSTer.ini
# In the final table p1 is the existing exFAT p3; p2 stays at the same offset.
# Values are recorded at build time and checked against the live partition.
stage=07
read -r start size </mnt/release/payload-layout
[ "$(cat /sys/class/block/mmcblk0p3/start)" = "$start" ]
[ "$(cat /sys/class/block/mmcblk0p3/size)" = "$size" ]
[ "$(cat /sys/class/block/mmcblk0p2/start)" = 2048 ]
[ "$(cat /sys/class/block/mmcblk0p2/size)" = 8192 ]
[ "$(wc -c <files/linux/uboot.img)" -le 4194304 ]
card=$(cat /sys/block/mmcblk0/size)
[ "$start" = 262144 ]
[ "$card" -ge "$((start + size))" ]
awk -v sectors="$card" 'BEGIN { exit !(sectors <= 4294967295) }'
full=$((card - start))
cp /mnt/release/grow /tmp/grow
chmod +x /tmp/grow
stage=08
sync
umount /mnt/data
data_mounted=no
stage=09
/tmp/grow /dev/mmcblk0p3 "$size" "$full" --check
umount /mnt/release
release_mounted=no
# Both filesystems are unmounted before changing their partition identities.
stage=10
screen resize
echo 'Expanding MiSTer storage to fill the SD card...'
/tmp/grow /dev/mmcblk0p3 "$size" "$full"
stage=11
sfdisk --wipe never --wipe-partitions never --force /dev/mmcblk0 >/tmp/layout.log <<EOF_LAYOUT
start=$start, size=$full, type=07
start=2048, size=8192, type=a2
EOF_LAYOUT
[ "$(cat /sys/class/block/mmcblk0p1/size)" = "$full" ]
stage=12
screen finish
echo 'Installing the MiSTer bootloader...'
dd if=files/linux/uboot.img of=/dev/mmcblk0p2 bs=64k 2>/tmp/boot.log
sync
echo 'Setup complete. Restarting into AmigaVision...'
trap - EXIT
reboot
