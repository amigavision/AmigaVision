"""Avoid fixed-color flashes while publishing a faded AGA thumbnail.

BltBitMap updates planes separately. Mixing two image indices below 240 can
temporarily produce 240..255, whose interface colors are deliberately not faded.
Clear bit 7, copy bits 0..6, then publish bit 7 last. Intermediate indices stay
in the faded range; the completed bitmap is identical. Only the thumbnail
publisher is changed, and only while its delayed palette fade is pending.
"""
import hashlib
import struct
from pathlib import Path

BASELINE = 'ec571876647aac0596b5e8b89beb2f90ee023bfb05cb34fcd1a36386fb2ad333'
TAG = b'QRPLAN01'
HOOK = 0x598c
ORIGINAL = bytes.fromhex('61000330')  # bsr.w $5cbe


def remove_patch(data):
    end = 32 + struct.unpack_from('>I', data, 28)[0]*4
    if data[end-12:end-4] != TAG:
        return data
    size = struct.unpack_from('>I', data, end-4)[0]
    out = bytearray(data[:32+size] + data[end:])
    out[32+HOOK:32+HOOK+4] = ORIGINAL
    for offset in (20, 28):
        struct.pack_into('>I', out, offset, size//4)
    if hashlib.sha256(out).hexdigest() != BASELINE:
        raise ValueError('Unknown thumbnail publish baseline')
    return bytes(out)


def patch(data):
    if remove_patch(data) != data:
        return data
    if hashlib.sha256(data).hexdigest() != BASELINE:
        raise ValueError('Unknown helper; revalidate thumbnail publish hook')
    assert data[32+HOOK:32+HOOK+4] == ORIGINAL
    size = struct.unpack_from('>I', data, 28)[0]*4
    end = 32+size
    blob = bytearray.fromhex('48e7fffe4aab001467000000')
    # Save all input coordinates and bitmap pointers. Reload before EACH call:
    # graphics.library is allowed to clobber its scratch registers.
    for minterm, mask in ((0, 0x80), (0xc0, 0x7f), (0xc0, 0x80)):
        blob.extend(bytes.fromhex('4cd77fff2c3c'))
        blob.extend(struct.pack('>I', minterm))
        blob.extend(bytes.fromhex('2e3c'))
        blob.extend(struct.pack('>I', mask))
        blob.extend(bytes.fromhex('95ca2c6cffcc4eaeffe24eaeff1c'))
    blob.extend(bytes.fromhex('4cdf7fff4e75'))
    fallback = len(blob)
    struct.pack_into('>h', blob, 10, fallback-10)
    blob.extend(bytes.fromhex('4cdf7fff6000'))
    blob.extend(struct.pack('>h', 0x5cbe-(size+len(blob))))
    while len(blob) % 4:
        blob.extend(b'\0\0')
    blob.extend(TAG + struct.pack('>I', size))
    out = bytearray(data[:end] + blob + data[end:])
    for offset in (20, 28):
        struct.pack_into('>I', out, offset, (size+len(blob))//4)
    out[32+HOOK:32+HOOK+4] = struct.pack('>Hh', 0x6100, size-HOOK-2)
    return bytes(out)


if __name__ == '__main__':
    import argparse
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('helper', type=Path)
    parser.add_argument('--output', required=True, type=Path)
    args = parser.parse_args()
    args.output.write_bytes(patch(args.helper.read_bytes()))
