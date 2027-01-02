# AmigaVision

Amiga HDF image builder using WHDL or custom installs, using the AVS launcher as a front-end.

## Dependencies

- Python 3.11
- `pipenv`
- ImageMagick
- `make`

The final step in the build process uses [Amiberry](https://github.com/BlitterStudio/amiberry) by default to copy all files to a PFS3-formatted HDF image. This is not an ideal setup, but as far as we know, no library exists that supports manipulation of PFS3 volumes without a bunch of dependencies (like C#). As a consequence the entire file tree to be copied first needs to be created on the host filesystem.

## Prerequisites
- The AV-Base checkout alongside AmigaVision (or set `AVSBASE` to its location). Its root is the DH0 payload, including UAE `.uaem` metadata sidecars. Git files are excluded from staging; build layers replace the base startup files as usual.
- WHDLoad archives (LhA compressed) in `$AVSCONTENT/titles/game` and `$AVSCONTENT/titles/demo` (all subdirectories are scanned)
- An [Amiberry](https://github.com/BlitterStudio/amiberry) binary at the path defined in `$AMIBERRYBIN`.

## Standard Release Flow

Copy `.env.example` to `.env`, then edit the path variables in `.env` as needed.

The normal end-to-end release process is:

1. `make env`
   Set up the Python environment used by the build tools.
2. `make update`
   Pull archives from the configured source, promote newer manual-downloads archives into the canonical tree, re-index the content database, and run the preferred image sync pipeline.
3. `make image`
   Create the main `AmigaVision.hdf` image using the standard Amiberry-based clone process.
4. `make distros`
   Prompt once for the release version (default: today's date) and output directory, then package the supported platform releases without further prompts. Mini is included in the full distro run. Reuse existing main, ECS, and Mini images from their configured locations, or from a previous distro run's `.build/images` directory. Build missing images automatically in the configured AVS locations. Existing images are reused regardless of age; run those targets explicitly when you want fresh images. Press Enter at either prompt to keep its default. The selected directory holds finished packages and a temporary `.build` subdirectory for packaging caches and working files. This packaging workspace is removed when the run exits, including on failure; configured image-build workspaces and reusable caches follow their normal per-target retention settings.

Full distro runs create compressed releases without asking about compression. Standalone distro targets ask whether to create the compressed version (default: no); declining keeps the release folder or raw `.img`. Noninteractive standalone runs default to uncompressed output. Noninteractive runs use `DISTRO_DATE` and `DISTRO_OUT` directly.

Full distro runs also build PiStorm AGA (PiStorm32 Lite, from the main HDF) and PiStorm ECS (classic PiStorm, from the ECS HDF). Both use `PISTORM_ROM` and `AMIBERRYBIN` and write dated `.img.xz` files to the selected output directory. Full runs share downloads and the compiled converter in a temporary run-local cache.

Image generation prioritizes speed by keeping source HDFs in `AVSDEST`, staging
in `AVSTEMP` (or the configured ECS/Mini workspace), and reusable caches in
`AVSCACHE_ROOT` or the normal default cache location. A distro run does not
redirect these paths or disable the image targets' normal caching behavior.
The main imager receives an explicit `--temp-dir` so command-line Make overrides
survive `.env` loading.

Packaging uses the supplied output directory for platform staging, temporary
RPi images, private PiStorm HDF copies, CD32 payload generation, shared compressed
blocks, download caches, and compressor scratch files. The output-side `.build`
cleanup does not remove configured source images or persistent image-build caches.

Both real Amiga archives are included: `AmigaVision-Amiga-<date>.img.xz` from the main HDF and `AmigaVision-Amiga-ECS-<date>.img.xz` from the ECS HDF.

Amiga/ECS compression defaults to xz preset 1. Use `make distros AMIGA_XZ_PRESET=6` to restore the previous compression setting, or choose any preset from 0 to 9. PiStorm and RPi continue to use preset 1. Portable disks use `.hdf.xz`. Other disk images use `.img.xz`.

Full runs include Portable AGA and ECS (each a compressed HDF and matching
LHA overlay) and the flashable MiSTer Standalone image alongside regular MiSTer.
To build just these five archives, run
`make distros DISTRO_PACKAGES=portable-aga,portable-ecs,mister-standalone`.
Use a macOS output drive with hard-link and symlink support for Portable.
Allow space for the release archives, a raw image and temporary content.

When both stock and Portable images are missing, `image-portable` and
`image-ecs-portable` share each edition's preparation. If the stock HDF
already exists, the driver builds Portable separately from current inputs.
Existing dated archives are skipped. Distro staging is temporary, so rerun
`make distros` to retry missing releases.

After these builds the packaging order is Amiga, RPi, PiStorm AGA, Amiga ECS,
PiStorm ECS, MiSTer, Emulators, CD32, then Mini. The large temporary RPi/PiStorm
images are created and removed before the other release archives accumulate;
each required Amiga xz seed is still built before its consumers. This reduces
peak storage pressure while preserving compressed-block reuse.
At preset 1, SHA-256 hashes of each 3 MiB HDF block are recorded while those
exact bytes are supplied to xz. The small manifests live only in the run's
temporary workspace and are removed on exit. RPi and PiStorm reuse matching
compressed blocks directly from these finished archives without decompressing
the seed. Changed HDF blocks and other image data are compressed normally.
Each assembled output remains one standard XZ stream with CRC64 checks.

RPi looks up `roms/commodore_ami/AmigaVision.hdf` in the detached image's exFAT
directory and preserves every byte before and after that file. Unsupported or
fragmented layouts, missing/stale manifests, and incompatible seeds use ordinary
compression instead. Standalone targets likewise use ordinary compression when
no seed was generated in the current run. Preset overrides other than 1 retain
their previous compression behavior and do not generate reuse manifests.

Both reused RPi and PiStorm outputs are fully decompressed before publication;
their byte counts and SHA-256 hashes must match the complete intended image.
Corrupt compressed data, verification failures, disk errors, or input changes
abort the package and preserve any existing archive. Verification is retained
for PiStorm and newly applies to the RPi reuse path. Use `make distros XZ_REUSE=0`
to compare against ordinary compression.

For a smaller shared-seed test, run
`make distros DISTRO_PACKAGES=pi,pistorm-aga`. This builds the Amiga seed once,
then packages only RPi and PiStorm AGA; it skips ECS, MiSTer, Emulators, CD32,
and listings. If seed creation fails, the selected dependent packages are
skipped rather than spending time on ordinary-compression fallbacks.

Progress appears every 15 seconds during seed compression, reuse assembly,
and verification. Timings report seed compression with hashes, file-location
lookup, assembly, verification, reused/changed block counts, and zero decoded
seed bytes. Check these stages separately when comparing runs; package order
has changed and destination-drive conditions can affect timings.

`make distros` writes all dated release archives directly into the selected output directory, without platform subdirectories or checksum sidecar files. Selected-package distro runs use the same flat layout. Individual platform targets retain their dedicated directories and checksum files; uncompressed emulator releases live under `AmigaVision-Emulators/` in their dated release folder. Internal block hashes, CRCs, and full-image verification remain part of the build.

`make image` writes `listings/games.txt` and `listings/demos.txt` beside the main HDF before removing the temporary build tree. MiSTer and emulator packaging reuse both files. If either file is missing, empty, or older than the HDF, packaging regenerates both from the current checkout.

MiSTer templates live in `content/distro_mister/`; external MiSTer payloads live in `$AVSCONTENT/distro_mister/`. Packaging combines those sources with the main HDF and generated listings, rather than copying miscellaneous build outputs. Emulator templates remain in `content/distro_emulators/`, with the external Visuals payload in `$AVSCONTENT/distro_emulators/Amiberry/Visuals/`. MiSTer sources no longer contain emulator Visuals or UAE launcher configurations.

`make pi` discovers a `RePlayOS*.img.zst` blank base in `REPLAYOS_BASE_IMG` (a file or directory). Fast zstd level 1 is used for the blank at rest: its mostly empty filesystem compresses well and unpacks quickly. Raw `.img` and gzip-compressed bases are also accepted. The prepared blank's `replay` filesystem must already fit the HDF plus at least 100 MiB of free space after copying support files; increasing only the raw container size does not resize that filesystem. The enlarged AmigaVision base has a 16.25 GiB replay partition and a 22.37 GB raw size, requiring a 32 GB or larger card.

Pi packaging unpacks a temporary image on the selected output storage, mounts and populates its replay partition, unmounts and detaches it, then writes `AmigaVision-RPi-<date>.img.xz` with multithreaded xz at preset 1, matching the existing release compression. The temporary raw image is removed after compression, including on failure, and the compressed blank base remains unchanged for the next run. Allow room on the output storage for both the raw working image and the compressed release.

Packaging stages payloads and writes compressed artifacts on the selected output storage. Compressor scratch files use its `.build/tmp` directory, including an explicit 7z working-directory setting. CD32 ZIP staging and emulator installer staging use the output storage as well. Full distro runs retain their shared workspace until all seed consumers finish and remove it on exit; only the finished archives remain. Individual targets remove their platform `.build` directory after packaging, on success or failure.

Full runs compress the main and saves HDFs once into independent 7z blocks at level 3. Each platform compresses only its smaller support files. The assembler writes the shared compressed blocks, platform blocks, and combined metadata directly into each final archive in one pass, without copying and repeatedly updating a large archive. It preserves filenames, CRCs, permissions, and timestamps; its inputs must use the non-solid, plain-header layout generated by these scripts. This shared seed is created lazily when MiSTer starts, after the disk-image builds have finished, and deleted after Emulators finishes.

PiStorm generates a small MBR/FAT boot prefix and streams it, the patched HDF, and partition padding into xz. It no longer writes a second full raw SD image. The prefix's partition layout and every FAT boot file are validated first. Before publication, the compressed result is independently decompressed and its complete byte count and SHA-256 are compared with the supplied image bytes. Existing releases remain intact if assembly or verification fails.

PiStorm compression reports input supplied, compressed output size, and elapsed time every 15 seconds, including while xz finishes buffered work. Input reaching 100% means all image bytes have been supplied; compression can still be running. Verification reports bytes checked separately.

Stage timing messages distinguish shared compression, platform-file compression, single-pass archive assembly, and PiStorm prefix creation/streaming/verification. Individual targets also time checksum-file generation. RPi reports unpacking, attachment, mounting, support/BIOS copying, HDF copying, metadata cleanup, flushing, unmounting, and detachment separately.

For full-file compression measurements without retaining extra large archives, run the following with the images closed:

```sh
pipenv run python build/benchmark_xz_presets.py \
  "$HOME/Developer/AV-Output/AmigaVision.hdf" \
  "$HOME/Developer/AV-Output/AmigaVision-ECS.hdf" \
  --presets 1 3 --report /tmp/amigavision-xz-benchmark.json
```

The benchmark counts compressed output bytes and discards them; results exclude output-drive writes. Each completed measurement is saved immediately. A source change during a measurement is rejected.

See [the 2026-10-31 measurements](benchmark-results-2026-10-31.md) for the default-preset comparison and its limits.

Mini builds default to full rebuilds with `--no-build-cache`: menu trees and archives are built directly in the workspace without reading or saving reusable build trees. After success, the separate temporary workspace, any older Mini build cache, and retained image-update data are removed. The finished Mini image remains available for packaging and reuse. For repeated development builds, use `make mini-image MINI_INCREMENTAL=1` to enable and retain the build and image-update caches.

## Title video modes

The `ntsc` field in `data/db/titles.csv` controls the title's video mode and pixel proportions:

| Value | Mode | Pixel proportions |
|---|---|---|
| `0` or blank | PAL, 50Hz | Square lowres pixels at 4× and 5× |
| `1` | NTSC, 60Hz | 4:5 at 5×, using the `avs-vadjust` `NTSC` correction |
| `2` | PAL60, 60Hz | Explicit square 5× crop without `NTSC` |
| `3` | NTSC50, 50Hz | PAL timing with 4:5 at 5×, using the `avs-vadjust` `NTSC` correction |

Both `1` and `2` select NTSC timing in generated launch scripts. NTSC and NTSC50 always use 5× with the NTSC pixel-aspect correction, regardless of the `scale` field. The launcher metadata distinguishes NTSC from PAL60. The MiSTer Overscale toggle and Force PAL/NTSC options continue to override the generated crop or timing as before.

For NTSC50, set the spreadsheet's `ntsc` field to `3`. This suits titles that need PAL speed with tall pixels, such as some Atari ST and DOS ports. The scale is fixed at 5×, including when the spreadsheet specifies `6`. Vertical shifting uses the PAL ranges (−11…59 at 5×). The generated script combines PAL timing with `avs-vadjust s=5 NTSC`; use the rebuilt command and capture defaults described below.

The field was migrated from the previous numbering: old `4` becomes `1`, old PAL60 `1` becomes `2`, and old World/standard NTSC `2`/`3` are consolidated into NTSC `1`. The new `3` value means NTSC50 only in the current numbering. Use `0`, `1`, `2`, or `3` for new entries.

### Force NTSC50 for testing

Select **Options → Video Mode → Force NTSC50** to run titles at PAL speed
with the 5× NTSC crop, without changing their spreadsheet entries. The override
is saved across reboots, keeps each title's vertical/horizontal offsets, and
resets the crop after the game exits. Choose **Default** to restore per-title
settings; **Force PAL** and **Force NTSC** also clear the NTSC50 override.
MiSTer Overscale must be enabled for crop control. The pixel-aspect correction
is MiSTer-specific; other platforms still receive PAL timing.

This requires regenerated game launch scripts as well as the new option.
It covers WHDLoad and native launch scripts in full/ECS builds; Mini builds
retain their existing PAL/NTSC-only display handling.

### MiSTer capture defaults

For other output sizes and the one-time resolution selector, see
[MiSTer output profiles](../configs/MiSTer-Video-Profiles.md). The following
settings describe the unchanged 1080p baseline.

The shipped `Amiga_vadjust.dat` files and the no-argument `avs-vadjust` reset
use the hardware-verified profile, including the standard-mode positioning
and the separate square PAL 5× edge alignment. Keep the Amiga core on custom
aspect **40:27**, use **`vscale_mode=1`** as the default, and use 1080p output.
Add `[video=640x432]` and `[video=1280x432]` sections with **`vscale_mode=2`**
to retain the DBL and NTSC hires-interlace half-step scaling. These sections
match scaler input dimensions, not the display resolution; they apply to any
core producing those dimensions. No aspect-ratio overrides are required. A recommended section is in
[`configs/MiSTer-Amiga.ini`](../configs/MiSTer-Amiga.ini); merge it into an existing
section rather than replacing the user's INI.

| Mode | Capture reported in testing | Picture pixel scaling | Pixel aspect |
|---|---|---|---|
| PAL lowres / hires, progressive | 1600×270 capture samples | 4×4 / 2×4 | 1:1 lowres-equivalent |
| NTSC lowres / hires, progressive | 1600×216 capture samples | 4×5 / 2×5 | 4:5 lowres-equivalent |
| PAL hires interlaced | 1600×540 capture samples | 2×2 | 1:1 |
| NTSC hires interlaced | 1280×432 capture samples | 2.5×2.5 at 1080p | 1:1 |
| DBLPAL No Flicker | 640×432 nominal launcher capture | 2.5× at 1080p; all 640×432 artwork pixels verified | 1:1 |
| DBLNTSC No Flicker | 640×432 nominal launcher capture | 2.5× checkerboard verified; screen-edge coverage depends on the Amiga screen | 1:1 |

Standard hires uses two capture samples per picture pixel; DBL uses one.
Both DBL modes are center-cropped to the 640×432 launcher image. DBLNTSC
uses top 12/end −12; DBLPAL uses left 145/end +1 and top 63/end −57,
retaining the tested 640×432 capture. At 1080p, half-step scaling gives a 1600×1080 launcher picture.
DBLPAL's launcher screen is positioned four scanlines below the queried
viewport center to balance the outer navigation panel and Now Playing text
descenders. This positioning is implemented in the hi-res `AVSMenu`; keep
the capture fixed while testing it. Startup runs `avs-vadjust` before
`AVS:AVS`, so its embedded records must match the shipped DATs.
The two video exceptions retain 2.5× for the 640×432 DBL launcher and
1280×432 NTSC hires-interlaced capture. PAL interlaced still fits exactly
at 2×. Progressive overscale captures remain 270/216/180 lines, retaining
4×/5×/6× vertical scaling at 1080p with the integer-only default.

Overscale is a PAL game-framing choice. At the default 1080p output, enabled
PAL 5× profiles use a manually positioned 1280×216 capture, independent of
the core's larger reported frame; existing per-game 4×/6× exceptions remain.
Disabling overscale restores the existing calibrated baseline table: PAL
1600×270 capture for 4×4 lowres pixels, rather than an empty table that lets
the core's blanking margins reduce the picture to 3×. Disable Overscale and
startup both run `avs-vadjust` without arguments to generate this baseline;
there is no separate disabled preset. The saved preference only suppresses
per-game overscale overrides.

NTSC keeps its 1600×216 capture and 4×5 lowres pixels (4:5 PAR) in either
state. Interlace and DBLPAL/DBLNTSC are independent of this toggle: they keep
their calibrated captures and half-step exceptions. The 432-line launcher
therefore remains 2.5× at 1080p even with PAL overscale disabled.

These baseline capture envelopes are optimized for 1080p. For other outputs,
use the dedicated INI and saved resolution group described above; the updated
command translates explicit PAL5/PAL6 game windows and promotes PAL4 games
to 5× in the 1200p/1280p group, preserving the baseline and existing shifts. Mode 0 fits the available height without
an integer constraint, so it is not the integer-scaling default. The 40:27
aspect setting is unchanged.
These DBL capture dimensions are register-derived: verify all four launcher
edges and the footer on MiSTer. DBLPAL’s 640×432 background and complete footer were checked against a
hardware screenshot after correcting its capture position. DBLNTSC and NTSC
hires interlace also show the requested 2.5× checkerboard grid; a Workbench
checkerboard without an outer boundary does not prove the entire screen is
uncropped. Half-step scaling produces alternating pixel sizes.
Raw saved timing keys can imply one more row than the scaler reports; do not
change a timing key based on the scaler's height. NTSC lowres/superhires
interlaced retain their original crop widths; the square interlaced change
was verified for hires only.

Amiga Overscan/ScreenMode preferences remain user-controlled and are not
installed or modified by this change. The default capture positions preserve
the tested grid; those preferences can still affect visible centering.

Explicit game profiles retain `S`, `V`, `H`, `NTSC` and the upstream `JS` alias.
PAL 4× uses the new 1600-wide capture; PAL 5× and PAL60 retain 1280-wide framing
for square 5× lowres pixels. NTSC/NTSC50 correction uses 1600-wide framing for
4×5 lowres pixels. The optional 6× profile remains supported but is not a new
checkerboard-verified default. Interlaced crops remain on the confirmed
default geometry, independent of progressive game scale. Game shifts move
both capture boundaries together. Standard PAL/NTSC records include the
12-sample left shift, except square PAL 5×/PAL60 captures, which use a
2-sample shift to align the 5× pixel grid with both output edges. Their 1280×216 capture size is unchanged.
DBL modes use the launcher crops above.
Existing per-game `H` values remain additive and the CSV is unchanged.
The two Arkanoid entries with `H=36` require manual edge/capture-width checks
on the wider grid; they are not silently clamped or retuned.
Every generated profile includes the fixed
DBL records, so game launches and resets cannot erase them.

Regenerate the four shipped tables with `build/make_vadjust.py -o FILE`.
The checked-in `configs/Layers/Base/DH0/C/avs-vadjust` binary implements the
same defaults and game-profile calculations. The targeted native updates are
reproducible with `build/patch_vadjust_dbl.py` and `build/patch_vadjust_pal5.py`,
each taking the `configs/Layers/Base/DH0/C/avs-vadjust` binary as its argument.
The output-profile hook is applied last with `build/patch_vadjust_output.py`;
its source is `build/vadjust_output.s`. Original command rebuild tooling is
otherwise handled separately. Check the generator and shipped tables with:

```sh
python -m unittest discover -s build -p test_vadjust.py
```

## Screenshot artwork

The current AGA launcher uses a 404×280 screenshot canvas at (236, 3).
Do not use the older 360×288 AGA size: its extra rows overlap the frame below
the screenshot. Fit the entire source with preserved aspect ratio and black
padding; native arcade pixels can be centered without enlargement. Number
gameplay slides from `-3`, reserving `-1` for cover art and `-2` for a title screen.

Use at most 240 colors, reserving indices 240–255 for the launcher. Color zero
must be black because the bitmap's word-aligned padding is also displayed.
Encode high-resolution artwork with ByteRun1 RLE. Validate decoded pixels,
reserved palette indices, and black padding; dimension checks alone do not catch
palette or padding conflicts.

ECS builds copy the checked-in `data/img_ecs` and `data/avs-ecs` artwork directly.
After changing AGA masters, run `make ecs-artwork` explicitly when those changes
should also update ECS. Conversion checksums live under
`$AVSCACHE_ROOT/ecs-artwork/` (default `~/Library/Caches/AmigaVision/ecs-artwork/`),
not in the repository. They only speed up conversion; image builds do not require
them. Deleting this local cache makes the next explicit conversion regenerate the
artwork. ECS preserves the canonical AGA 404×280 thumbnail geometry, using 13
graphics colors and three locked UI entries (cyan 13, black 14, white/Copper text 15). Its
4-bit RGB palette conversion lives in `ecs_artwork.py` and `ecs_palette.py`;
do not copy AGA bitmaps directly into the ECS launcher. The monochrome ECS
background remains separately maintained.

Standard artwork remains 320×128, prepared at 320×256 before half-height
resampling.

## Other Useful Targets

Standalone packaging targets ask whether to create the compressed version. `make distros` skips this question and compresses every release. Use `DISTRO_ARCHIVE=0` or `DISTRO_ARCHIVE=1` to choose without the prompt.

If you only need a specific packaged output instead of the full release set, use:

- `make amiga`
  Package the real-Amiga hardware release artifact.
- `make emulators`
  Package the reusable Amiberry, Copperline and WinUAE distribution, including
  the Windows installer checked into `content/distro_emulators`.
  Amiberry holds the canonical HDFs and ROM; Copperline uses the same assets.
  Copperline includes `configs/AmigaVision.toml` with relative media paths,
  while the UAE emulators include `Configurations/default.uae` and
  `Configurations/AmigaVision.uae`. Each emulator has an `INSTALL.txt`.
  The installer can keep the existing emulator startup config or install
  AmigaVision as the default, backing up replaced configs. Interactive
  runs ask whether to create the 7z archive (default: no). Press Enter to keep
  `AmigaVision-Emulators-<date>/Amiberry`, `Copperline` and `WinUAE` in the selected output
  directory. Use `make emulators EMULATORS_ARCHIVE=0` to skip compression without
  the archive prompt, or `EMULATORS_ARCHIVE=1` to create the archive without
  that prompt. Noninteractive runs also skip the archive by default.
  Existing uncompressed output folders are preserved; choose a different output
  directory or date when rebuilding.
  On macOS, packaging stages files using native copy-on-write clones when the
  source and staging directory are on the same supporting filesystem (APFS).
  Other filesystems and cross-volume copies fall back to independent full copies.
- `make mister`
  Package the MiSTer release artifact.
- `make cd32`
  Build one native MiSTer CD32 package for SD, USB and NAS.
- `make pi`
  Build the Raspberry Pi / RePlayOS `.img.xz` package from the configured compressed blank base image.

For all other targets and maintenance tasks, run:

- `make`

[Arcade Game Selector]:https://github.com/MagerValp/ArcadeGameSelector

## Native base source

Builds use the root of the sibling `AV-Base` checkout by default. Set `AVSBASE`
in `.env` or pass `--base-dir DIR` to use another checkout. Keep all `.uaem`
sidecars, `.info` icons, and escaped filenames unchanged. Git control files and
host bookkeeping are excluded from the staged Amiga volume.

Native source caching hashes file contents and metadata sidecars, rather than
host timestamps. Staging uses copy-on-write clones or independent copies, never
source hardlinks. Build layers can safely replace startup files in the staged
copy. The final image remains PFS3 and uses the existing Amiberry cloner.

Run `make test-image` for the smaller test build. To keep its files separate:

```sh
mkdir -p /tmp/av-native-test/output /tmp/av-native-test/stage
make test-image AVSDEST=/tmp/av-native-test/output AVSTEMP=/tmp/av-native-test/stage
```

For a legacy HDF comparison, override the source explicitly:
`BASE_IMAGE_ARGS='--base-hdf /path/to/base.hdf'`.
`build/compare_base_builds.py --base-hdf FILE --base-dir DIR --work-dir NEW_DIR`
prints an isolated preparation comparison plan; add `--run` to prepare both
sources. Amiberry and amitools use different metadata serialization and filename
escaping, so raw staging differences require interpretation. A PFS round trip
through Amiberry verified all 10,052 manually copied base files, protection flags,
and comments; timestamps were ignored. The rebuilt base also booted to Workbench.

## Incremental PFS image updates

Run `make invalidate-build-cache` between builds to select a fresh preparation
cache and delete obsolete default generations, including the legacy `current`
directory. Named ECS/comparison caches and incremental image baselines are
preserved. Use `make clean-temp` to remove the main and ECS staging workspaces.

`make image` (and the Amiberry Mini, ECS, and test image targets) now updates an
existing image when it has a matching successful-build manifest. Preparation
still stages the desired complete filesystem on the Mac. The final clone hashes
payload contents and compares protection flags and comments, ignoring timestamps.
It copies only added/changed files and directories and removes deleted paths.
Only the startup sequence and selected early launcher and display setup files
listed in `BOOT_FILES` in `build/avs_image_update.py` trigger a fresh HDF by name.
Other files in `DH0:C` and `DH0:S`, including `S:avs-add-games.rexx`, update
incrementally when the image is otherwise eligible for reuse.
If nothing changed, Amiberry is skipped entirely. Incremental preparation skips
partition-size scans and reuses the existing boundaries. Capacity checks use the
content manifest already collected for comparison; a full rebuild derives its
layout from that same manifest without another filesystem walk.

The manifest and build lock live under
`~/Library/Caches/AmigaVision/image-updates/<output-path-hash>/`, outside the
per-generation build caches. The output directory contains only the image.
Each output path has its own cache entry, even when image filenames match.
Existing adjacent manifests and lock files migrate automatically.

Before staging, the imager checks free space for the expected build type.
A full build budgets the configured image size, while an incremental macOS
build assumes a copy-on-write clone. Both allow 512 MiB for working files
and 1 GiB for warm staging. A cold stock build budgets 18 GiB for staging
and caches, bringing the full estimate to 35.11 GiB on a shared volume.
These are estimates. For a fixed-size full build with warm caches, a shortfall confined
to the staging allowance produces a warning. The image and working reserve
must still fit. The check uses filesystem free space, which may be lower than
Finder’s available space. The updater checks again before cloning using the actual partition
layout or changed file sizes. Uncapped builds get their image size check
once the layout is known. A failed check reports the shortfall and leaves
the existing HDF in place.

On macOS, a failed space check also looks for local Time Machine snapshots
on the affected volume group. If it finds any, it prints an optional command
to delete the oldest one. This removes local restore points with the same
timestamp on all mounted disks. The build never deletes snapshots itself.

On APFS, the updater keeps a clean copy-on-write clone named `baseline.hdf`
beside the cached manifest. If the output was deleted or modified, the next
build uses the clean baseline and replaces the output, discarding local edits.
If the payload is unchanged, restoration skips Amiberry. Without a valid
baseline, incremental builds require a matching output. Moving to a new
output path or losing the manifest requires a full build.

`make image` retains the main staging workspace for
reuse. Run `make clean-temp` to clear staging without deleting the baseline.

Updates use a disposable copy-on-write image on APFS, with a normal copy fallback.
The public HDF is replaced only after the emulator confirms success and PFS has
had time to flush writes. Failed or interrupted clones preserve the previous
public image and manifest. A lock prevents concurrent clones to the same output.

Main and ECS images are capped at **17,830,000,000 bytes (17.83 GB decimal)**,
rounded down to whole cylinders. For PiStorm, use a 32 GB or larger SD card
to accommodate the image and boot partitions.

DH0 normally receives a **40 MiB free-space reserve**, plus the 5% filesystem
overhead allowance. If the fixed image cannot accommodate the
usual reserves, a full rebuild reduces DH0 to the payload plus 5% and eight
cylinders (about 4 MiB), giving the reclaimed space to DH1. DH1 must also retain
at least the payload plus 5% and eight cylinders. No extra boot reserve is added
by default; `--boot-extra-bytes` requests an additional mandatory reserve that
is never reclaimed. DH1 gets the rest of the image.
The Mini keeps its existing payload-sized allocation for FAT32 compatibility.

Once an image is built, its partition boundaries stay fixed during incremental
updates. Added files consume the existing free space; they do not resize DH0 or
DH1. If a partition no longer fits, a full rebuild can repartition within the same
17.83 GB cap. A payload that cannot fit that cap fails without replacing the working
image. Changes to the size cap, configuration profile, or PFS filesystem binary
also trigger a full rebuild. Shell-sensitive deletion paths that cannot be safely
represented in an AmigaDOS script fall back to a full rebuild.

To force a complete transactional rebuild:

```sh
make image IMAGE_CLONE_ARGS=--full
```

Direct `build/avs_imager.py` calls prepare a full image unless `--incremental` is passed;
with `--incremental`, image allocation is deferred until `clone-amiberry` runs.
Do not launch the generated config directly for an incremental workspace.

Planning and transaction regression tests:

```sh
pipenv run python build/test_avs_image_update.py
```

## Warm-build work reuse

Unchanged staged hi-res launchers are validated and retained in place. Cached
output is restored only when staging is missing or has changed; changed inputs
still rebuild the launcher cache. This preserves staged file identities between
warm builds instead of deleting and recreating the screenshot tree.

Incremental cloner setup skips full-payload progress-statistics scans because the
updater generates its own clone script. Legacy backends compute their summary
once and share it between both progress outputs. Finder cleanup for incremental
builds happens inside the payload comparison rather than a separate tree walk.

The image cache also stores `scan-cache.json`. File hashes are reused only when
device, inode, size, modification time, and change time all match. UAE sidecars
are checked independently, so protection/comment changes are still detected.
Every scan discovers additions and deletions. A missing or incompatible scan
cache triggers content reads; it does not invalidate the output HDF or
require a full disk clone. The first comparison populates this cache, and later
warm comparisons report how many file hashes were reused.

Run the cache invalidation and launcher reuse tests with:

```sh
pipenv run python -m unittest discover -s build -p 'test_*cache.py'
```

Missing-archive auditing checks each distinct archive path once. Menu aliases are
matched using the existing SQLite lookup rules against missing rows only, rather
than repeatedly searching the complete title database. The `audit missing
archives` timing row makes this verification visible even on cached builds.

## Launcher naming

The launcher uses `AVS:`, `AVS`, `AVSMenu`, `AVSHelper`, `AVS.conf`, and `.avs`
menu directories. Launcher assets live in `data/avs`, `data/avs-highres`, and
`data/avs-ecs`; Python build modules use the `avs_` prefix. Local environment
variables use `AVSCONTENT`, `AVSDEST`, `AVSTEMP`, `AVSBASE`, and `AVSCACHEGEN`.

Older AV-Base launcher commands, fonts, and scripts are renamed in the staged
copy. The original base checkout is preserved. MiSTer's core-owned `ags_boot`
and `ags_current` protocol filenames remain compatible with existing cores.

The bundled launcher executables use the new paths, menu extension, and helper
port name. Their names were patched in place with zero padding for shorter
strings, preserving executable sizes, hunk layout, and relocation offsets.

### Non-selectable menu dividers

Menus with `ordering: declared` follow YAML declaration order after expanding
`!include` files. Configured folders, entries and dividers appear first; generated
or layered entries not listed in the YAML follow in their existing sort order.
No per-entry ranks are needed. This setting applies only to that menu, so title
collections keep their existing alphabetical, release, or numbered ordering.
The main AmigaVision menu and its Demo Scene submenu enable this mode.

```yaml
- ordering: declared
- About:
    informational: true
    note: About this collection.
- Games:
    divider: true
- !include Lists/Games-HallOfFame.yaml
- Spacer after games:
    divider: true
    label: ""
- "Demo Scene":
  - ordering: declared
  - !include Lists/Demos.yaml
  - !include Lists/Demos-Curated.yaml
```

A menu item with `divider: true` produces a non-selectable row without a
directory, launch script, screenshot, or metadata panel. Labels render as
`Games` exactly as written; brackets are never added automatically. An optional
`label: ""` creates a completely blank row. Spacer names only identify their marker files. In declared-order menus, repeated
spacer names are supported because their positions distinguish the files. In
legacy menus, give repeated names distinct ranks. Labels must fit the
30-character menu width. Supported divider options are `divider`, `label`, and
`rank`. Legacy menus without `ordering: declared` still support explicit ranks;
in declared mode these ranks are assigned automatically from the YAML order.

### Literal directories and actions

Menu keys are the actual directory or script names. An empty list reserves a
folder's position and lets the generator or base layer populate it:

```yaml
- ordering: declared
- Favorites:
    favorites: true
- By Title: []
- By Year: []
- Other Languages: []
- Demo Scene:
  - ordering: declared
  - !include Lists/Demos.yaml
- Options: []
- Random Game:
    file: true
- Exit to Workbench:
    exit: true
```

`By Title` is `By Title.avs` on disk, `Options` is `Options.avs`, and `Random Game`
uses `Random Game.run`. Folder labels can be shortened without changing their
literal target names:

```yaml
- Demos - By Year:
  - label: By Year
- Music Disks - By Year:
  - label: By Year
```

Both display “By Year”, while keeping separate directories and artwork.
The optional `label` is direct folder metadata, not a reference identifier.
`file: true` lists an existing `.run` script; a missing script is a build error.
Favorites uses its configured path in AVS.conf. Exit uses the launcher's existing
missing-run-file exit behavior. Explicit Favorites and Exit entries replace their
default automatic positions.

Small `.menuitem` files record these action types and their generated sort order
through cached builds. They contain only a type character; their filenames are
the literal menu names. The generated `.dir` uses ordinary `D`/`F` rows, `V` for
Favorites, and `S` for dividers. Labeled directories use an `A` row containing
the actual filename, a TAB, and its display label. A `.avs.label` sidecar carries
this metadata through cached builds. The launcher keeps the real name for paths
and artwork, and uses the label only for drawing and letter shortcuts.

The generator stores a small `.divider` marker file and emits an `S` row in the
menu's `.dir` cache. Blank rows contain a single space after `S`; a zero-length
label would leave the previous label unchanged in the Amiga E parser. This needs the updated AVSMenu binaries in all three profiles;
old binaries treat unknown prefixes as directories. Divider rows use the existing
font and Copper gradient. Navigation skips them in both directions, when paging,
when jumping by initial character, and when initializing/restoring selection.
Consecutive dividers and leading/trailing dividers are supported. A menu containing
only dividers has no highlighted or actionable row.

Hi-res navigation combines the saved skin and one-bit text mask directly into
the visible bitmap, writing each completed word without an intermediate clear
or full-color staging copy. Constant background planes are left untouched.
Selection text uses bitmap OR/clear blits, preserving pixels outside the glyph
mask. This keeps edge scrolling responsive without exposing a cleared list.

Medium-resolution and ECS navigation redraws compose the background, text and selection in a reusable
off-screen Chip RAM bitmap. A completed viewport is copied to the visible
RastPort without an extra frame wait; paging and scrolling no longer
expose the intermediate background restore. The buffer is seeded from the screen
only once; partial selection redraws copy only the dirty rows to the screen.
The buffer uses one screen-sized
bitmap, is freed before screen closure,
and falls back to native drawing if allocation fails.

`build/launcher/dividers.s` holds the 68000 wrappers and
`build/launcher/patch_dividers.py` appends them to the recognized launcher versions
without altering existing relocation records. The patcher requires vasm, validates
known input hashes and hook instructions, and leaves already patched binaries
unchanged. For example:

```sh
python3 build/launcher/patch_dividers.py data/avs-highres/AVSMenu \
  --assembler /path/to/vasmm68k_mot --output /tmp/AVSMenu
```

The committed binaries already include the patch; ordinary image builds do not
need vasm. Python integration checks are in `build/test_menu_dividers.py`. The
additional `build/launcher/test_dividers_68k.py` checks execute the wrappers with
machine68k and vasm; `AVS_TEST_MENU` can select any of the three binary paths.

### Mini size budget

`make mini-image` builds a hi-res-only launcher at `Data:AVS`, keeps
only one numbered screenshot per title (slot 3, with a fallback when absent),
and QR images. The launcher BGM folder is omitted. Mini includes `Jan Reinert Karlsen (Interphace) - To the Beach.mod` directly
in `Music/`. It applies
`configs/Lists/Mini-Exclusions.yaml`.
The exclusion list removes four particularly large games and twenty large demos
while keeping the regular Worms Director's Cut. Both the build target and Mini
packaging reject HDF files exceeding FAT32's 4,294,967,295-byte file limit.
Launcher BGM is disabled by default. Full Mini builds verify that the standalone
root Music module exists after waiting for PFS delayed writes, before accepting the image.
Recheck the finished image after changing shared curated lists or artwork.


Title galleries include up to **four screenshots per entry** by default, using
existing slots from `-3` onward in numeric order. Base thumbnails, box art (`-1`),
title screens (`-2`), and QR images do not count toward this limit. The same rule
applies to medium-resolution, AGA, ECS, and saved NSFW restoration artwork;
Mini's single-image mode still uses one screenshot. Additional source images
remain in the repository and are omitted only from generated launcher trees.
The default is `DEFAULT_SCREENSHOT_LIMIT` in `build/avs_artwork.py`.

### Personal preferences

Stock startup and Portable both run `Data:AVS/avs-load-prefs` before
selecting a launcher. Options use `AVSPrefs:` for launcher music, splash
delay, start menu, parent directory visibility, quit key and High/Medium.
Startup accepts only the values offered by Options. Refresh, scaling,
forced video modes and calibration stay local to the installation.

- Stock uses `Saves:AVS/` and imports the old `Saves:AVSLauncherStart`
  and `Saves:AVSLauncherResolution` files when the new choices are absent.
  Without a saves volume it uses `ENVARC:AVS/`.
- Portable temporarily assigns `AVSPrefs:` to `Data:AVS-Prefs/`, independent
  of the host's save mappings. Back up that drawer when replacing the card.
  Portable saves the affected host ENV values in its RAM lock drawer and
  restores them on orderly exit.

Portable defaults to music off. Both launchers apply a saved music-on
choice only after `C:CPU CHECK 68010` succeeds. On a 68000 or when CPU
detection is unavailable, the saved choice stays intact for other machines.

### Startup menu

The Options menu offers `Start With       Favorites` and `Start With       Main Menu`.
The choice takes effect on the next restart; the main menu remains the default.
The start menu is stored in `AVSPrefs:AVSLauncherStart`.
After assigning WHDSaves: and selecting the launcher profile, startup executes
`S:avs-launcher-start`. Favorites startup creates the directory if needed and
seeds the native `T:AVS.pos` text format with `WHDSaves:Favorites/`, depth 1,
scroll offset 0, and selected row 0. The launcher consumes this file normally,
so Back returns to the main menu and returning from a game retains the current
menu position. This also supports an empty Favorites list and all launcher profiles.

### Portable ECS and AGA

To try Portable, boot an existing AmigaOS 3.x installation with active
NTSC modes. Mount a writable test copy of the matching content. Either
mount the Portable HDF or extract its matching LHA at the stock DH1 root
with native LhA 2.15 and protection bits preserved. Open **AmigaVision
Portable** in Workbench. Try a title, return to the menu, then exit to
Workbench. The DEBUG icon records the session in RAM:AmigaVision-Portable.log.
See [ReadMe.txt](portable/ReadMe.txt) and [AV-Portable.guide](portable/AV-Portable.guide)
for prerequisites, save mappings, display options and recovery. Always
pair the overlay and content from the same edition and build.

Use the normal build environment and a populated native AV-Base. Supply
matching content, Music, licensed Kickstarts and RTBs, plus C/Wait and
native C/lha in the boot tree. Set AMIBERRYBIN and KICKSTART_ROM for the
cloner. Keep AVSTEMP, ECS_TEMP, build inputs, caches and Portable output
separate. Use a local output filesystem with hard-link support for
exclusive publication. Run one build at a time per stock workspace.

| Make command | Preparation |
| --- | --- |
| `make portable-ecs` | Fresh ECS stage, without a boot disk |
| `make portable-aga` | Fresh AGA stage, without a boot disk |
| `make image-ecs-portable` | Build the stock ECS image and Portable ECS together |
| `make image-portable` | Build the stock AGA image and Portable AGA together |

Use `make image` or `make image-ecs` for ordinary builds.
The combined targets run the stock build even if its HDF already exists.
Portable uses the staged DH1 content and selected DH0 runtime files to
create a separate HDF and LHA overlay before cleanup. A unique ID ties
the packager to that invocation. The incremental path checks the
successful image manifest. A full clone uses checked commands and waits
for the matching guest completion message. The packager checks both
launcher profiles and reads DH1 through a read-only Amiberry mount.
Separate native copies install stock content and the complete runtime
on the new disk. The stock stage never receives the overlay.

PORTABLE_OUT defaults to AVSDEST/portable. Keep it and PORTABLE_TEMP
outside the content and base inputs, stock workspaces and caches.
The default cache is ~/Library/Caches/AmigaVision unless AVSCACHE_ROOT
is set. Portable checks both paths before preparation and again when
packaging or retrying. This prevents ECS cleanup from deleting a
successful build.

Each edition produces
`AmigaVision-Portable-<edition>-<DISTRO_DATE>.hdf` and a matching
`.lha`, MD5 and SHA-256 sidecars and a final `.hdf.build.json` with
the providers, inventory, attributes and checksums. PORTABLE_XZ=1 adds
an XZ copy of the HDF using AMIGA_XZ_PRESET. Mount the writable PFS3 disk
as secondary storage. Portable uses the same whole-image size as the stock build (currently
17.83 GB). Its single AVPECS or AVPAGA partition mounts
automatically and cannot boot. Names longer than 95 bytes or conflicting
Amiga names fail preflight under the stock filenamesize=96 setting.
Both outputs include the seven Kickstart ROMs and their RTBs from DH0.
Keep the HDF, LHA and staging private unless you have permission to
redistribute all included files.

#### Failure and retry

PORTABLE_TEMP defaults to PORTABLE_OUT/work. Successful builds remove
private scratch and follow normal stock cleanup. PORTABLE_KEEP_WORKSPACE=1
retains the preparation and cloner files for inspection. A failed
Portable step stops Make before ECS cleanup. Keep the stock image and
stage together. Inspect the console, the retained cloner directory,
`amiberry.log` and `image-update-command.log` if created.

`make portable-retry` reuses the prepared DH0 and DH1 without extracting
the content again. If packaging ran out of disk space, free some space
and run the printed retry command. If an output already exists, choose
a new PORTABLE_OUT or DISTRO_DATE. Use the same build environment and
reapply any compression flags. Use the exact receipt path printed by
the packager, for example

```sh
make portable-retry PORTABLE_RECEIPT=/path/to/job/retry.json PORTABLE_OUT=/path/to/new-output
```

Retry checks the stage, Git commit, runtime inventory, catalogue and any
stock image against the receipt. The Git commit alone cannot detect
uncommitted edits. Rerun the original build target if you changed the
sources, inputs or stage, or if the stock build failed or its completion
record is missing.

For example, if `DH0/C/pickfile` is missing, restore `C/pickfile` in
AV-Base and start a fresh build. Retry does not refresh DH0 from AV-Base.
Editing the prepared DH0 invalidates the receipt.

A successful retry removes its own scratch by default and leaves the
earlier failure and its preparation available for inspection.
After verification, remove only the private directories you no longer
need. Keep the ordinary AGA workspace for incremental builds. Treat an
output set without its final build report as incomplete.

#### Runtime inventory and verification

In `build/portable-runtime.tsv`, resolve `portable/` under `build/`, `repo/`
at the repository root and `DH0/` within the staged boot tree. Match
Amiga names case-insensitively and reject ambiguity. For WHDLoad try
`C/WHDLoad.ori`, then `C/WHDLoad`, taking the first with a WHDLoad
version signature. Use that edition's preferences.

The HDF also carries a root `.backdrop` file. The build keeps existing
desktop entries and adds `:AmigaVision Portable` once. Workbench shows
the normal launcher on the desktop. The LHA omits `.backdrop` so it can
be extracted into any matching content drawer without changing the
destination volume's desktop.

Both outputs use all 42 rows. A missing ROM or RTB stops packaging
before disk creation. Preserve Amiga comments and TSV protection
bits, checking provider .uaem metadata where present and requiring it
for DH0 command scripts with the script bit. Compare the complete path
set, SHA-256 per file, protection and comments against a native LhA
extraction. Keep the bundled notices. Builders supply licensed ROMs.

The Workbench script calls stock avs-launcher-start once after choosing
saves and profile. It borrows host providers and removes its own additions
on exit. The separate StubS fallback lets High call the frequency script
without exposing Runtime/S/WHDLoad.prefs. Stock Options can still change
preferences or remove the volatile adjustment guard. Neither fallback
configures video. Leave filesystem settings to the host.

Portable skips platform detection and leaves the current title alone at
startup. Stock title scripts still call `avs-notify` on launch and return.
It checks for a `MiSTer:` mapping before accessing `MiSTer:ags_current`.
Use the full AmigaVision image for automatic per-title scaling.

The stubs use the stock `SKIP DONE` / `LAB DONE` exit. On Workbench 3.1
`QUIT 0` in a nested command ended the calling script too. Test the next
caller command as well as the return code when changing these helpers.

Run the focused Linux or macOS checks from the repository root with
`pipenv run python -m unittest discover -s build -p test_package_portable.py`.
For a native check, inspect the RDB, mount the formatted disk, compare
the 42 runtime files and both stock profiles with the stage, and
independently extract and compare the 42 LhA members. Check dates,
comments, the six script bits and all seven ROM and RTB pairs. Confirm
that both icons launch, title return works and host mappings survive exit.
Cold-boot with the HDF mounted, launch from the desktop and check the
icon again after exit. Verify Icons > Put Away on a writable test copy.
