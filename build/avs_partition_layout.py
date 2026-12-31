"""PFS partition sizing shared by staged and manifest-based image builds."""
import math

DEFAULT_IMAGE_SIZE_BYTES = 17_830_000_000
CYLINDER_BYTES = 512 * 16 * 63


def minimum_cylinders(payload_bytes):
    """Keep the 5% filesystem allowance plus eight cylinders (about 4 MiB)."""
    return math.ceil(1.05 * payload_bytes / CYLINDER_BYTES) + 8


def partition_layout(sizes, image_size_bytes=0, boot_extra_bytes=0):
    layout = [[volume, math.ceil((1.05 * (size + 40 * 1024**2)
                                  + (boot_extra_bytes if volume == 'DH0' else 0))
                                 / CYLINDER_BYTES)]
              for volume, size in sizes.items()]
    if not image_size_bytes:
        return layout
    available = image_size_bytes // CYLINDER_BYTES - 2
    if list(sizes) in (['AVPECS'], ['AVPAGA']) and not boot_extra_bytes:
        volume, size = next(iter(sizes.items()))
        if available < minimum_cylinders(size):
            raise ValueError(f'Payload and partition reserves do not fit the {image_size_bytes}-byte image limit')
        return [[volume, available]]
    if list(sizes) != ['DH0', 'DH1']:
        raise ValueError('Fixed-size images require DH0 and DH1 or a single Portable partition')
    if available - layout[0][1] < layout[1][1]:
        # Reclaim optional boot space before rejecting a fixed-size image.
        # Explicit boot reserves remain mandatory; the filesystem allowance
        # and the same minimum used for incremental updates are never reduced.
        layout[0][1] = minimum_cylinders(sizes['DH0']) + math.ceil(boot_extra_bytes / CYLINDER_BYTES)
        if available - layout[0][1] < minimum_cylinders(sizes['DH1']):
            raise ValueError(f'Payload and partition reserves do not fit the {image_size_bytes}-byte image limit')
    layout[1][1] = available - layout[0][1]
    return layout
