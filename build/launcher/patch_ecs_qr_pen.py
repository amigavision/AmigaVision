#!/usr/bin/env python3
"""Set the one-plane QR preview pen on the two ECS helpers after QRBUSY02."""
from hashlib import sha256
from pathlib import Path

# PEA pen.w before the QR load_body call. The AGA pens select screenshot
# colours 4 and 12 at depth four. Pen 13 is locked cyan, as in qr_zoom.s.
OFFSET = 32 + 0x459c
CYAN = bytes.fromhex('4878000d')
HELPERS = {
    'avs-ecs': (0xf4, 'ec571876647aac0596b5e8b89beb2f90ee023bfb05cb34fcd1a36386fb2ad333'),
    'avs-ecs-medres': (0xfc, 'b0289b1adb5c192622f3ab69355bddf469d03f4c14e3cbba3f59df55f52a1696'),
}


def remove_patch(data):
    # Restore the exact input before earlier patchers check their hashes.
    if data[OFFSET:OFFSET+4] == CYAN:
        for pen, digest in HELPERS.values():
            original = data[:OFFSET+3] + bytes([pen]) + data[OFFSET+4:]
            if sha256(original).hexdigest() == digest:
                return original
    return data


def patch(data, profile):
    pen, digest = HELPERS[profile]
    original = remove_patch(data)
    if (sha256(original).hexdigest() != digest or
            original[OFFSET:OFFSET+4] != bytes((0x48, 0x78, 0, pen))):
        raise ValueError(f'Unknown {profile} AVSHelper. Recheck the QR pen argument.')
    return original[:OFFSET] + CYAN + original[OFFSET+4:]


if __name__ == '__main__':
    # The stock medium helper is also used by AGA. Only update the ECS copies.
    root = Path(__file__).resolve().parents[2] / 'data'
    updates = {}
    for profile in HELPERS:
        path = root / profile / 'AVSHelper'
        data = path.read_bytes()
        updated = patch(data, profile)
        if updated != data:
            if path.is_symlink() or path.stat().st_nlink != 1:
                raise ValueError(f'Expected a separate ECS copy at {path}')
            updates[path] = updated
    for path, updated in updates.items():
        path.write_bytes(updated)
