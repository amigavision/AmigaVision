#!/usr/bin/env python3
"""Generate Minimig capture records for 1080p,40:27,integer scaling with DBL/interlace half-step exceptions.

Default records reproduce the hardware-verified checkerboard profile.
Explicit game profiles retain square PAL5x/PAL60 and optional6x framing;
PAL4x and NTSC-corrected5x use the confirmed integer horizontal grid.
DBL records survive every profile generation. Offsets count capture samples,
not HDMI pixels; standard hires has two samples/pixel, DBL has one.
"""
import argparse
import struct

VSHIFT_MIN = -16
VSHIFT_MAX = 96
VADJUST_LEN = 1024
STANDARD_H_OFFSET = 12  # Capture moves right; standard-mode picture moves left.

modes = [
    (0x000F25E4, "NTSC LowRes", True, False),
    (0x000F15E4, "NTSC LowRes--", True, False),
    (0x010F25E4, "NTSC HiRes", True, False),
    (0x010F15E4, "NTSC HiRes--", True, False),
    (0x020F25E4, "NTSC SuperHiRes", True, False),
    (0x020F15E4, "NTSC SuperHiRes--", True, False),
    (0x001E35E4, "NTSC LowRes Laced", True, True),
    (0x001E25E4, "NTSC LowRes Laced--", True, True),
    (0x011E35E4, "NTSC HiRes Laced", True, True),
    (0x011E25E4, "NTSC HiRes Laced--", True, True),
    (0x021E35E4, "NTSC SuperHiRes Laced", True, True),
    (0x021E25E4, "NTSC SuperHiRes Laced--", True, True),
    (0x0011F5E4, "PAL LowRes", False, False),
    (0x0011E5E4, "PAL LowRes--", False, False),
    (0x0111F5E4, "PAL HiRes", False, False),
    (0x0111E5E4, "PAL HiRes--", False, False),
    (0x0211F5E4, "PAL SuperHiRes", False, False),
    (0x0211E5E4, "PAL SuperHiRes--", False, False),
    (0x0023D5E4, "PAL LowRes Laced", False, True),
    (0x0023C5E4, "PAL LowRes Laced--", False, True),
    (0x0123D5E4, "PAL HiRes Laced", False, True),
    (0x0123C5E4, "PAL HiRes Laced--", False, True),
    (0x0223D5E4, "PAL SuperHiRes Laced", False, True),
    (0x0223C5E4, "PAL SuperHiRes Laced--", False, True)
 ]


DBL_RECORDS = (
    (0x021C8310, 145, 1, 12, -12),  # 456 - 12 - 12 = 432
    (0x02228310, 145, 1, 63, -57),  # Verified full 640x432 artwork, including all four edges
)


def crop_values(key, mode_ntsc, lace, scale=0, ntsc=False):
    """Return signed left/end/top/end registers before game shifts."""
    raw_height = (key >> 12) & 4095
    if lace:
        # Interlaced screen geometry is independent of progressive overscale.
        if mode_ntsc:
            left, end = (96, -132) if (key >> 24) == 1 else (152, -76)
            return left, end, 16, -9
        return -64, 28, 11, -5
    top = 16 if mode_ntsc else 11
    default = scale == 0 and not ntsc
    sf = 5 if ntsc else max(5 if mode_ntsc else 4, min(6, scale))
    if default or ntsc or (not mode_ntsc and sf == 4):
        left, end = -64, 28
    else:
        left, end = 152, -76
    height = 216 if sf == 5 else 180 if sf == 6 else 270
    return left, end, top, -(raw_height - top - height)


def output_height(profile, old_height):
    if profile in ('1200', '1280', '1200/1280', '1600'):
        return 200
    if profile == '1440':
        return 180 if old_height == 180 else 240
    return old_height


def make_vadjust(scale=0, v_shift=0, ntsc=False, h_shift=0, output_profile='1080'):
    out = bytearray(VADJUST_LEN)
    for i, (key, name, mode_ntsc, lace) in enumerate(modes):
        left, end, top, bottom = crop_values(key, mode_ntsc, lace, scale, ntsc)
        # Align the square PAL5x/PAL60 grid with both output edges.
        offset = 2 if not mode_ntsc and not lace and not ntsc and scale == 5 else STANDARD_H_OFFSET
        left += offset
        end += offset
        # Retain native vertical-shift limits: crop start cannot be negative,
        # and encoded bottom must not cross zero into absolute-line semantics.
        vertical = max(-top, min(-bottom - 1, v_shift))
        top += vertical
        bottom += vertical
        horizontal = max(-2048 - min(left, end),
                         min(2047 - max(left, end), h_shift))
        full_pal5 = (not mode_ntsc and scale == 4 and
                     output_profile in ('1200','1280','1200/1280'))
        if not lace and not ntsc and (scale in (5, 6) or full_pal5):
            raw_height = (key >> 12) & 4095
            old_height = raw_height - top + bottom
            height = 240 if full_pal5 else output_height(output_profile, old_height)
            if full_pal5:
                left += 32
                end -= 32
            top = max(0, min(raw_height-height-1, top+(old_height-height)//2))
            bottom = top+height-raw_height
        struct.pack_into('<4I', out, i * 16, key,
                         (((left + horizontal) & 4095) << 16) | ((end + horizontal) & 4095),
                         (top << 16) | (bottom & 4095), 0)
    for i, (key, left, end, top, bottom) in enumerate(DBL_RECORDS, len(modes)):
        struct.pack_into('<4I', out, i * 16, key,
                         (left << 16) | (end & 4095),
                         (top << 16) | (bottom & 4095), 0)
    return bytes(out)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('-o', '--out', type=argparse.FileType('wb'), required=True)
    parser.add_argument('--scale', type=int, default=0)
    parser.add_argument('--vshift', type=int, default=0)
    parser.add_argument('--hshift', type=int, default=0)
    parser.add_argument('--ntsc', action='store_true', help='4:5 lowres pixel correction at5x')
    parser.add_argument('--output-profile', choices=('1080','1200','1280','1440','1600'), default='1080')
    args = parser.parse_args()
    with args.out:
        args.out.write(make_vadjust(args.scale, args.vshift, args.ntsc, args.hshift, args.output_profile))


if __name__ == '__main__':
    main()
