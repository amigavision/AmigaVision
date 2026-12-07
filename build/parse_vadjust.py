#!/usr/bin/env python3

# AVSImager: vadjust.dat parsing utility

import argparse
import os
import struct
import sys
from make_vadjust import modes as known_modes

# -----------------------------------------------------------------------------

modes = {mode[0]: mode[1] for mode in known_modes}
modes.update({0x021C8310: 'DBLNTSC High Res No Flicker',
              0x02228310: 'DBLPAL High Res No Flicker'})
interlaced_modes = {mode[0] for mode in known_modes if mode[3]}


def decode_records(data):
    """Decode timing/crop registers, not measured HDMI active dimensions.

    Interlaced timing keys count both fields, but vertical crop registers
    operate on each field. Forced blanking and field alignment can further
    affect capture dimensions; these calculations are nominal only.
    """
    if len(data) != 1024:
        raise ValueError("vadjust must contain 64 16-byte records (1024 bytes)")
    seen = set()
    for mode, hpos, vpos, reserved in struct.iter_unpack('<4I', data):
        if not mode:
            continue
        if mode in seen:
            raise ValueError("duplicate timing key 0x{:08X}".format(mode))
        seen.add(mode)
        def signed12(value):
            value &= 4095
            return value - 4096 if value & 2048 else value
        left, top = signed12(hpos >> 16), signed12(vpos >> 16)
        # End offsets are signed 12-bit values; zero means zero crop.
        def end_crop(value):
            value &= 4095
            return 4096 - value if value & 2048 else -value
        right, bottom = end_crop(hpos), end_crop(vpos)
        width = (mode & 4095) - left - right
        height = ((mode >> 12) & 4095) - (top + bottom) * (
            2 if mode in interlaced_modes else 1)
        yield mode, left, right, top, bottom, width, height

def argparse_is_file(parser, arg):
    if not os.path.isfile(arg):
        parser.error("File %s does not exist" % arg)
    else:
        return arg

def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("file", metavar="FILE", type=lambda x: argparse_is_file(parser, x))
    try:
        args = parser.parse_args()

        with open(args.file, "rb") as f:
            records = list(decode_records(f.read()))
            for mode, h1, h2, v1, v2, width, height in records:
                mode_name = modes[mode] if mode in modes else "unknown"

                r = (mode >> 24) & 0xff
                hs = mode & 0xfff
                vs = (mode >> 12) & 0xfff
                print("Mode: 0x{:08X} {} ({})".format(mode, r, mode_name))
                print("   H: {:4} [{:3} {:2}] => Nominal width = {} clock units".format(hs, h1, h2, width))
                units = "per-field" if mode in interlaced_modes else "per-frame"
                print("   V: {:4} [{:3} {:2}] ({}) => Nominal frame height = {}".format(vs, v1, v2, units, height))
                print()

        print("Crop registers do not select output aspect or integer scaling.")
        print("Verify active dimensions on MiSTer, especially interlaced/unknown timings.")

        return 0

    # except Exception as err:
    except (IOError, ValueError) as err:
        print("error - {}".format(err))
        sys.exit(1)

if __name__ == "__main__":
    sys.exit(main())
