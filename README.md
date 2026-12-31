# AmigaVision

**The ultimate Amiga games & demo scene collection for MiSTer & Pocket FPGAs, Raspberry Pi + emulators — and Amiga 1200, 4000 & CD32.**

AmigaVision is a carefully curated collection of game and demo configurations for the Amiga computer platform, as well as a minimal Workbench setup with useful utilities and apps, wrapped in a user-friendly launcher.

It aims to balance preservation of the historical and current output of the Amiga games and demo scene as accurately as possible, while still being easy to use for people new to the Amiga computer — making it as easy to use as any game console.

Full details are on the [AmigaVision](https://amiga.vision) web site.


### Resetting first-boot display choices

When packaging detects `AVSLauncherFrequency` or `AVSResolutionSetup` in
`DH0:Prefs/Env-Archive/Prefs`, press Enter at the `[Y/n]` prompt to clear the
saved choices. Close the HDF in any running emulator first. Amiberry runs
automatically on a private copy, which replaces the source HDF after verification.
Answering `n` stops packaging and leaves the image unchanged. Dry runs and
non-interactive builds stop if either preference exists.

### Experimental PiStorm SD image

`make pistorm` packages the existing AGA HDF for PiStorm32-lite (A1200).
`make pistorm-ecs` selects the existing ECS HDF for classic
PiStorm (A500/A600/A2000). Both targets prompt for a release date and output
directory, showing the configured defaults; press Enter to accept them.
Noninteractive builds use the defaults without prompting. Build the corresponding
HDF first. Override
`PISTORM_HDF`, `PISTORM_ROM`, or `PISTORM_OUTPUT` when needed; the ROM must suit
the receiving Amiga. The default ROM is `KICKSTART_ROM` from `.env`.

Both targets use [Emu68 v26.0](https://github.com/michalsc/Emu68/releases/tag/v26.0).
AGA uses `Emu68-pistorm.zip` (Pi 3, Pi 4, CM4 or Zero 2). ECS uses
`Emu68-pistorm-classic.zip`. Pi 5 and CM5 require a separate build.

Keep the supplied `config.txt` and compressed kernel together. Migrate custom
options to overlays in `config.txt` using `overlays/overlays.md` on the boot
partition. Emu68 ignores `cmdline.txt` and no longer needs `total_mem=2048`.

**PiStorm16** uses the ECS image without manual configuration. The ECS boot
partition includes both kernels and the PiStorm16 firmware. It defaults to the
Classic kernel and selects the standard PiStorm16/32-lite kernel when GPIO17
is high.

**FrameThrower capture** starts at 1920×1080 at 50 Hz on both images, with
integer scaling and light scanlines (`sc=3`). Set `sc=4` in `config.txt` to turn
off scanlines. Native Amiga video works without a capture adapter.

- **If your display cannot show 1080p50**, comment out the two HDMI lines and
  three `dtparam` lines immediately after `dtoverlay=unicam,boot` on the SD
  card. This restores automatic HDMI mode and default scaling.
- **To disable capture**, comment out all six lines including the overlay.
- **For C790**, disable those six lines and uncomment
  `dtoverlay=unicam,boot,smooth,type=c790`.

RTG requires
VideoCore.card 1.5 or newer. PiStorm32-lite users with a Mediator must
explicitly load compatible FPGA firmware.

The target downloads checksum-pinned Emu68 v26.0, WHDLoadWrapper 0.20 and
hdf2emu68 source into `data/cache/pistorm`. It requires the normal Pipenv build
environment, Amiberry, a C compiler and `xz`. Amiberry only installs a small
overlay on a private HDF copy. The original HDF remains untouched. The overlay
preserves the original WHDLoad as `C:WHDLoad.ori`, installs the wrapper's supplied
databases and helpers, disables online wrapper updates, and renames the generic
68040/68060/680x0 libraries so Emu68 can supply its compatibility library.

The `.img.xz` and its `.sha256.txt` and `.md5.txt` checksum files appear in `DISTRO_OUT`.
PiStorm filenames use `AmigaVision-PiStormAGA-<date>.img.xz` or
`AmigaVision-PiStormECS-<date>.img.xz`.
All distro packaging targets write these checksum files beside their finished
release archives. Each checksum refers to the archive itself. The image has
a 33 MiB FAT32 boot partition and an embedded Amiga RDB partition. All boot files and the embedded HDF are checked
before compression. Flash the decompressed **whole image** to an SD card.
This erases the destination card.

This prototype uses the Amiga's native video output and the internal WHDSaves
fallback. It does not configure RTG or networking. Hardware testers should report
Amiga model, PiStorm model, Pi model, boot/menu behavior, input, game launch/exit,
and whether saves survive a reboot. Try both ordinary WHDLoad titles and native
(non-WHDLoad) games; the wrapper's compatibility settings apply to WHDLoad games.
The prototype is deliberately excluded from `make distros` until tested.

ECS image builds (`make image-ecs`) default to full rebuilds and remove their
temporary workspace, build cache and retained image-update baseline after success.
Use `make image-ecs ECS_INCREMENTAL=1` to opt back into incremental updates and
cache retention, or `ECS_KEEP_CACHE=1` to retain caches independently. AGA build
settings and caches are unchanged.

ECS selects lower-memory WHDLoad variants within each title family, preserving
language and PAL/NTSC preferences. It checks the slave's declared chip RAM first,
then prefers `512K`/`512KB`, `1MB`, and `LowMem` labels over standard packages.
Curated choices in `configs/ecs-preferred-versions.json` take precedence. Some
low-memory slaves reduce audio quality (including Settlers and Space Quest).

Archive opt-outs belong in `data/db/excluded_archives.txt` as case-insensitive
filename globs. They are skipped by archive downloads, initial downloads and
ingestion. Use this for titles intentionally absent from local storage; the DB's
`redundant` flag only controls automatic build inclusion.
