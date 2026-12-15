#!/usr/bin/env python3
"""MiSTer output presets for calibrated capture defaults and PAL game profiles.

Baseline, interlace and DBL captures stay unchanged. avs-vadjust translates
explicit PAL game windows using the saved output group. HDMI PR makes
uniform odd horizontal factors impossible for progressive square pixels.
"""
from dataclasses import dataclass
from fractions import Fraction
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]

@dataclass(frozen=True)
class Output:
    width: int
    height: int
    repetition: int = 1

OUTPUTS = {
    '1200p': Output(1920, 1200),
    '1280p': Output(2048, 1280),
    '1440p': Output(2560, 1440, 2),
    '1600p': Output(2560, 1600, 2),
}

# HDMI capture width, height, equivalent image width, height, interpretation.
CAPTURES = (
    (1600, 270, 400, 270, 'PAL progressive, default / overscale off'),
    (1536, 240, 384, 240, 'PAL full-height-game window (384x240 lowres)'),
    (1280, 216, 320, 216, 'Legacy PAL overscale capture'),
    (1280, 200, 320, 200, 'PAL overscale, 200-line window'),
    (1280, 240, 320, 240, 'PAL overscale, 240-line window'),
    (1280, 180, 320, 180, 'PAL progressive, optional tight window'),
    (1600, 216, 400, 216, 'NTSC progressive / PAL NTSC50 correction'),
    (1600, 540, 800, 540, 'PAL hires interlaced'),
    (1280, 432, 640, 432, 'NTSC hires interlaced'),
    (640, 432, 640, 432, 'DBLPAL / DBLNTSC'),
)

def viewport(output, capture):
    width, height, iw, ih, _ = capture
    if (width, height) == (1600, 216):
        # Exact NTSC 4:5 lowres PAR needs factors 4k by 5k.
        k = min(output.width // (iw*4), output.height // (ih*5))
        return iw*4*k, ih*5*k
    if (width, height) in ((1600, 540), (1280, 432), (640, 432)):
        # User-approved half-step exceptions; not uniform integer pixel grids.
        factor = min(Fraction(output.width, iw), Fraction(output.height, ih))
        factor = Fraction((factor*2).__floor__(), 2)
        return int(iw*factor), int(ih*factor)
    scale = min(output.width // iw, output.height // ih)
    scale -= scale % output.repetition
    return iw*scale, ih*scale


def scaler_window(output, capture, settings):
    """Model Main_MiSTer video_scaling_adjust and Minimig sys_top AR sizing."""
    mode, border, ar = settings
    # Main subtracts the border from the INTERNAL scaler width, before the
    # core converts HSET to physical HDMI pixels with << HDMI_PR.
    scrw, scrh = output.width//output.repetition, output.height
    if mode:
        div = 1 << (mode-1)
        scrh = capture[1] * (scrh*div//capture[1]) // div
    else:
        scrw -= 2*border
        scrh -= 2*border
    scrw *= output.repetition
    # Aspect calculations use integer truncation; HDMI PR halves scaler width.
    vw = min(scrw, scrh*ar.numerator//ar.denominator)
    vh = min(scrh, scrw*ar.denominator//ar.numerator)
    vw = vw//output.repetition*output.repetition
    return vw, vh


def capture_settings(output, capture):
    target = viewport(output, capture)
    ar = Fraction(*target)
    for mode in (1, 2):
        settings = mode, 0, ar
        if scaler_window(output, capture, settings) == target:
            return settings, target
    # Either the vertical or horizontal bound can select the exact viewport.
    preferred_border = (output.height-target[1])//2
    for border in dict.fromkeys((preferred_border, *range(400))):
        if not 0 <= border <= 399:
            continue
        settings = 0, border, ar
        if scaler_window(output, capture, settings) == target:
            return settings, target
    raise ValueError(f'No exact viewport for {output}, {capture}')


def render(name):
    out = OUTPUTS[name]
    lines = [
        f'; AmigaVision {out.width}x{out.height} HDMI output. Merge into MiSTer.ini.',
        '; Choose the matching resolution group in AmigaVision first-boot setup.',
        '; Use Custom 1 in the Amiga core and the updated avs-vadjust command.',
        '; [video=...] matches CORE INPUT dimensions, not HDMI output dimensions.',
        '; These input overrides also affect other cores producing the same dimensions.',
        '; Wider-than-2048 modes require current core/Main support for HDMI pixel repetition.',
        '[Amiga*]',
        f'video_mode_ntsc={out.width},{out.height},60',
        f'video_mode_pal={out.width},{out.height},50',
        'vscale_mode=1', 'vscale_border=0', 'vsync_adjust=1',
        'custom_aspect_ratio_1=40:27', 'bootscreen=0',
    ]
    for capture in CAPTURES:
        (mode, border, ar), (width,height) = capture_settings(out, capture)
        lines += ['', f'; {capture[4]}: {width}x{height} centered viewport.',
                  f'[video={capture[0]}x{capture[1]}]', f'vscale_mode={mode}',
                  f'vscale_border={border}', f'custom_aspect_ratio_1={ar.numerator}:{ar.denominator}']
    return '\n'.join(lines)+'\n'


def main():
    distro = ROOT/'content/distro_mister/AmigaVision Video Profiles'
    distro.mkdir(parents=True, exist_ok=True)
    (distro/'MiSTer-Amiga-1080p.ini').write_bytes((ROOT/'configs/MiSTer-Amiga.ini').read_bytes())
    for name in OUTPUTS:
        data = render(name)
        (ROOT/f'configs/MiSTer-Amiga-{name}.ini').write_text(data)
        (distro/f'MiSTer-Amiga-{name}.ini').write_text(data)

if __name__ == '__main__':
    main()
