# MiSTer output profiles

Merge **one** matching snippet intoMiSTer.ini on the SD card, replacing
the old Amiga section and matching video sections rather than appending
duplicates. Keep unrelated core settings.

These are snippets, *not* replacements for the whole MiSTer.ini.

| Output | INI snippet | First-boot choice | PAL overscale capture | PAL scale / viewport |
|---|---|---|---|---|
| 1920×1080, or 1080p doubled by a 4K display | [MiSTer-Amiga.ini](MiSTer-Amiga.ini) | 1080p/4K | 1280×216 | Existing 5× / 1600×1080 |
| 1920×1200 | [MiSTer-Amiga-1200p.ini](MiSTer-Amiga-1200p.ini) | 1200p/1280p | 1280×200 | 6× / 1920×1200 |
| 2048×1280 | [MiSTer-Amiga-1280p.ini](MiSTer-Amiga-1280p.ini) | 1200p/1280p | 1280×200 | 6× / 1920×1200, centered |
| 2560×1440 | [MiSTer-Amiga-1440p.ini](MiSTer-Amiga-1440p.ini) | 1440p | 1280×240 | 6× / 1920×1440 |
| 2560×1600 | [MiSTer-Amiga-1600p.ini](MiSTer-Amiga-1600p.ini) | 1600p | 1280×200 | 8× / 2560×1600 |

Capture widths are Minimig timing samples: 1280 represents 320 low-res pixels.
A 320×200 game occupies 1920×1200 at 1200p/1280p/1440p and 2560×1600 at 1600p.
The 1440p profile's extra 40 source lines show surrounding content or borders.
The existing 1080p INI and four shipped baseline DAT files are unchanged.

All snippets specify dedicated PAL 50Hz and NTSC 60Hz output timings. The
monitor must accept those timings. 2560-wide outputs require HDMI pixel
repetition and a current MiSTer Main/core; they are not native 2560-pixel
scaler outputs. MiSTer normally supplies 1080p to a 4K display; this is not a
native 3840×2160 output preset.

## What the Amiga choice controls

The one-time dialog follows display visibility setup, including emulator
test boots of the same system image. It saves the output
group in SYS:Prefs/Env-Archive/Prefs/AVSResolutionSetup and restores it to
ENV:AVSResolutionSetup on boot. It does **not** edit the SD card's INI or
switch the HDMI output mode. Both 1200p and 1280p use the same Amiga-side
capture group, but use different INIs for their actual HDMI dimensions.

Left selects 1200p/1280p; right selects Other; up selects 1440p; down
selects 1600p. A controller button, Space or Return selects 1080p/4K. All five
mouse buttons work. With no selection, 1080p/4K is selected and saved after
30 seconds. Held controls must be released before selecting, and
controller inputs are debounced. Other calls the existing overscale-disable
option; a new named choice calls the existing enable option. Later boots
restore the group without overriding subsequent manual overscale changes.
Old HD/OT saved choices remain valid as 1080p/Other.

The launcher Options menu also has Output entries for all five choices.
They apply immediately and save the same preference. Named profiles enable
overscale; Other disables it, using the existing option scripts.

To choose again, delete SYS:Prefs/Env-Archive/Prefs/AVSResolutionSetup and
reboot. New system-image builds remove this preference automatically.

## Crop and pixel rules

The approach follows [AmigaVision overscale](https://amiga.vision/overscale):
scale around the actual gameplay window, accept artwork/border cropping,
and retain curated per-game exceptions. The CSV is unchanged.

The updated avs-vadjust command translates explicit square PAL5/PAL6
windows, including PAL60, and promotes explicit PAL4 games in the shared
1200p/1280p group. It first applies the original per-game shift
clamps, then centers the new window on the old one. It clamps the window
inside the source frame with a negative relative end register. Existing
horizontal offsets remain additive and unchanged. Missing/unknown output
groups use the original 1080p behavior.

1200p/1280p and 1600p reduce the PAL5 window from 216 to 200 lines: normally
another eight lines at each edge. These additional crops are intentional,
but games whose HUD/platforms use the old edge lines need hardware checks.
1440p expands that window to 240 lines without removing existing coverage.
The optional PAL6 180-line crop becomes 200 lines at 1200p/1280p/1600p, and
stays 180 at 1440p (an exact 8× grid). Title screens, intermissions, overscan
and in-game resolution changes may expose different edges than gameplay.

No-argument resets and overscale-off defaults retain their 1600×270 capture.
Explicit PAL4 games use a centered **1536×240** capture in the shared
1200p/1280p group: 384×240 low-res pixels at 5× produce a 1920×1200 viewport.
The existing per-game horizontal/vertical offsets and their original clamps
are retained. Trimming 32 timing samples at each side and 15 lines at each
end preserves the old capture center. A full-height 256-line picture is
cropped to 240 lines; this is the accepted overscale trade-off.

At 1080p/1440p/1600p, explicit PAL4 games retain the existing 4×4 low-res grid.
At 1440p/1600p, a 5× square grid would require uniform five-pixel columns;
HDMI pixel repetition only supplies pairs, so those profiles retain 4×.
No new scaler or CSV changes are required.

NTSC and NTSC50 with NTSC/JS correction retain their 1600×216 capture and
4×5 low-res grid (4:5 PAR). Their new INI exceptions limit vertical growth,
so a larger output does not silently become a fractional horizontal grid.

Interlace and DBL capture boundaries are unchanged. Their allowed half-step
viewports are:

| Mode | 1200p / 1280p | 1440p | 1600p |
|---|---|---|---|
| PAL hires interlace, 1600×540 capture | 1600×1080 (2×) | 2000×1350 (2.5×) | 2000×1350 (2.5×) |
| NTSC hires interlace, 1280×432 capture | 1600×1080 (2.5×) | 1920×1296 (3×) | 2240×1512 (3.5×) |
| DBLPAL / DBLNTSC, 640×432 capture | 1600×1080 (2.5×) | 1920×1296 (3×) | 2240×1512 (3.5×) |

Half-step output and HDMI pixel repetition can produce alternating pixel
widths; these exceptions do not promise the uniform integer checkerboard
required for progressive PAL/NTSC. NTSC lace's square-pixel compromise is
retained. The 31kHz visibility dialog retains Workbench colors and uses Small
at size 14; global Workbench font preferences are unchanged.

The INI video sections match **scaler input dimensions**, not HDMI output
resolution, and also affect other cores emitting those same dimensions.
Merge only one output profile at a time. The snippets include old capture
sizes for safe transitions; translated PAL windows use 200/240-line entries.
