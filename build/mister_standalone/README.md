# Standalone MiSTer image (#580)

Run `make mister-standalone` on macOS with Python 3.11 and xz installed. This packages the
existing `AmigaVision.hdf`, `AmigaVision-Saves.hdf` and `AmigaVision.rom`, together
with the checked-in MiSTer templates and the configured canonical MiSTer content.
It does not build or modify the source HDFs or launch an emulator.

The result is `AmigaVision-MiSTer-Standalone-<date>.img.xz` in `DISTRO_OUT`, with
checksums and a build manifest recording asset revisions and input hashes.
Flash it with Raspberry Pi Imager or another image writer. On first boot the
Mr. Fusion-based installer installs MiSTer offline, asks for HDMI resolution,
then reboots directly into AmigaVision. Use the D-pad or left stick on a USB
controller recognized by the installer, or keyboard arrows or 1–5.
Confirm with a primary face button, Start or Enter. With no input, setup selects 1080p after 30 seconds.
The first key press, controller button or directional movement cancels the
countdown and hides the timer until you confirm. The selector listens for keyboard input on both Linux evdev and the active
virtual console. It uses the first keyboard path that supplies a menu key
to avoid counting a single press twice. Controller input stays on evdev. A keyboard-only screen is available
if the framebuffer format is unsupported. For a 4K TV, choose 1080p and let the TV
scale it. If AmigaVision's own output-group question appears, select the same
group there. 1280p belongs to its 1200p/1280p group.

WiFi setup and `update_all.sh` are available in MiSTer's Scripts menu after
installation. Update All is bundled, not run automatically. First boot needs no
network. Update All itself needs a network connection. Updating the ordinary
MiSTer distribution maintains Main, Linux and Minimig in the usual way.

```sh
# Default to a compact image and ask about HDMI on first boot.
make mister-standalone

# Optional larger starting image. Both sizes expand on the card.
make mister-standalone MISTER_STANDALONE_BYTES=30000000000

# Preselect resolution for unattended deployment (skip the HDMI question).
make mister-standalone MISTER_STANDALONE_VIDEO=1440p

# Keep the sparse raw image as well as the compressed artifact.
make mister-standalone MISTER_STANDALONE_ARGS=--keep-img
```

Overrides reuse the release build's `AMIGAVISION_HDF`, `DISTRO_SAVES_HDF`,
`DISTRO_ROM`, `MISTER_DISTRO_DIR`, `DISTRO_SHARED_DIR`, `DISTRO_LISTINGS_DIR`,
`DISTRO_OUT` and `DISTRO_DATE`. Existing shared-folder contents and generated
listings are included when available. `MISTER_STANDALONE_CACHE` defaults to
`AVSCONTENT/mister-standalone`; `MISTER_STANDALONE_OUTPUT` overrides the artifact
path. `MISTER_STANDALONE_ARGS='--release-file /path/release.7z'` uses a locally
provided MiSTer release archive. Paths with spaces should be quoted inside that
argument string.

## Layout and local disk usage

Each build checks GitHub for a newer stable Mr. Fusion release, even when
all assets are cached. A newer release triggers a warning with a link.
If GitHub is unreachable, the build continues with the pinned version.
Updating the pin and its checksum remains a manual step.

The builder uses macOS disk image tools. It checks SHA-256 hashes for the
first 20 MiB of the Mr. Fusion v2.10 image and the separately downloaded
MiSTer release, Main, Minimig, WiFi and Update All. The boot prefix includes
U-Boot, the boot filesystem metadata, FPGA files and kernel. The builder
copies the complete boot files onto a fresh FAT16 filesystem in the working
image. The partial upstream filesystem has directories beyond the downloaded
prefix, so it cannot serve as the final boot volume. WiFi and Update All ship
inside av.cpio and are verified after copying to AmigaVision/Scripts.

On the DE10-Nano, the installer uses the same USB1 host mode, DWC2 reset
line and ULPI VBUS indicator configuration (`disable-over-current`) as the
MiSTer Linux device tree. The stock Mr. Fusion v2.10 tree omitted these
properties on `/soc/usb@ffb40000`. In testing the controller repeatedly
reported overcurrent changes and no keyboard was detected. When updating
Mr. Fusion, review the device tree and reset-controller phandle in
`configure_usb` before changing its digest.

U-Boot loads av.cpio over the built-in initramfs to replace the stock
installer. The replacement preserves the preloaded HDFs. The ARM helper reads the active framebuffer dimensions
and pitch. It draws text and the SVG logo from vector outlines directly at
the target pixel size on every screen. The 1280×720 coordinates in screens.h
only define layout. PNGs provide a fallback if native drawing fails.

The bundled setup.ttf is a subset of Libre Baskerville Regular with the logo in glyph U+E000.
To regenerate it, use fontTools 4.69.1 with Brotli and run
`python3 build/mister_standalone/font.py 'LibreBaskerville-Regular.woff2'` with the
[website font](https://amiga.vision/fonts/LibreBaskerville-Regular.woff2).
The generator verifies the source digest. See LibreBaskerville-OFL.txt for licensing.
For display.arm, put [stb_truetype.h](https://github.com/nothings/stb/blob/master/stb_truetype.h)
in the compiler include path. The tested header SHA-256 is
`428cfe93520f2aed5e413a220b0db5bba5b17e2ebe5a64e4a8efa9eeeb67ec5f`.

The included static ARM helper was built with Zig 0.13.0. Rebuild only
when changing screens.h, display.c or grow.c, from the repository root.

```sh
zig cc -target arm-linux-musleabi -static -Os -s build/mister_standalone/display.c -o build/mister_standalone/display.arm
zig cc -target arm-linux-musleabi -static -Os -s build/mister_standalone/grow.c -o build/mister_standalone/grow.arm
```

The first 128 MiB contain the Mr. Fusion bootloader and a FAT setup partition.
The remainder is an **exFAT** volume labeled `AmigaVision`, populated directly with the final payload. On first
boot only the small MiSTer system archive is unpacked in RAM. The installer adds
missing system files to exFAT without replacing the supplied configs, Main or
core, writes the selected `MiSTer.ini`, unmounts both volumes, and changes the
MBR so that the existing exFAT partition becomes partition 1. Partition 2 stays
at sector 2048 with 8192 sectors and receives the normal MiSTer bootloader.
The HDFs are never moved, formatted, or loaded into RAM during installation.
The unused setup area costs about 123 MiB after installation.

The working image and compressed output coexist during compression.
Allow space for both. The raw image is removed unless --keep-img is set.

First boot expands exFAT to the end of the card, so other systems can use the
remaining space. The builder reserves at least 8 MiB for
the FAT and uses 1 MiB clusters. This reserves room for the FAT and allocation bitmap up
to the MBR limit. Small files each consume at least one cluster. The default
starting image includes 768 MiB of headroom plus the payload. A larger
starting size only changes the minimum card capacity.

After unmounting, grow.c checks both boot regions and the reserved space,
updates the bitmap length, FAT length, cluster count and boot checksums, then
the installer updates the partition table with signature wiping disabled.
The installer uses a custom growth step because stock Mr. Fusion formats
the card. If installation is interrupted, reflash the image.

The splash is a 1920×1080 render of https://amiga.vision/images/amigavision.svg.

Run `bash build/mister_standalone/render.sh` on macOS with ImageMagick to
regenerate the fallback screens. The SVG uses the website header blue (#4182E4).
The installer fits the artwork proportionally and records the boot framebuffer
width and height in AmigaVision/AV-VIDEO.TXT before selecting the core mode.

## Validation and hardware check

The builder checks the partition layout, checks both unmounted
filesystems and verifies the compressed stream. Test on a DE10-Nano before release.

1. Flash to a spare card of sufficient size; boot with Ethernet disconnected.
2. Verify the resolution question on HDMI. Press Down once, wait past 30
   seconds, then press Up and Return. Check that each arrow moves one row
   and that the timer disappears after the first press. On an unattended
   boot, verify the 1080p default. For input issues, check `AV-INPUT.TXT`
   on the AmigaVision volume after setup. It lists input devices, the
   keyboard path, confirmation or timeout, and USB kernel messages.
3. Verify the automatic reboot into AmigaVision, game launch, save and reload.
4. Check `/media/fat` is exFAT and both HDFs and the shared folder are present.
5. Reboot again: installation must not repeat; WiFi and Update All must be in
   Scripts. Connect the network and exercise Update All separately.
6. Repeat with a non-default HDMI profile and verify its actual output timing.

Upstream: [Mr. Fusion](https://github.com/MiSTer-devel/mr-fusion),
[Update All](https://github.com/theypsilon/Update_All_MiSTer), and
[AmigaVision MiSTer setup](https://amiga.vision/docs#mister).
The installer variant is derived from Mr. Fusion and licensed under GPL-3.0;
see [COPYING](COPYING). Its source is `install.sh` in this directory.
