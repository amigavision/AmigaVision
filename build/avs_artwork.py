"""Shared title artwork rules for all launcher resolutions."""
from pathlib import Path
import re
import shutil
import struct

HIRES_THUMBNAIL_SIZE = (404, 280)
DEFAULT_SCREENSHOT_LIMIT = 4
HIRES_BACKGROUNDS = ('AmigaVisionBG.iff', 'Background-15kHz.iff',
                    'Background-31kHz.iff')


def validate_hires_backgrounds(root):
    """Static background pixels must use the 16 pens locked against title fades."""
    from repair_hires_palettes import read_chunks, decode
    for name in HIRES_BACKGROUNDS:
        path = Path(root) / name
        image, _ = decode(read_chunks(path))
        if min(image.tobytes()) < 240:
            raise ValueError(f"Background {path} uses unlocked palette pens below 240; "
                             "thumbnail palettes can recolor it")


def static_hires_artwork(relative):
    """Resolve navigation artwork, including years from cached med-res menus."""
    source = Path('data/img_highres') / relative
    if not source.is_file():
        from render_hires_years import ensure_year_card
        if not ensure_year_card(relative):
            raise FileNotFoundError(f'Missing static hi-res artwork: {source}')
    return source


def select_title_artwork(images, limit=DEFAULT_SCREENSHOT_LIMIT):
    """Keep the first N existing screenshot slots; retain base, box, title and QR art.

    Sources are never removed. Slots 1 and 2 are box art and title screens;
    slots 3 onward count toward the limit, even when the numbering has gaps.
    Each item is (source, destination suffix).
    """
    images = list(images)
    slots = {int(match[1]) for _, suffix in images
             if (match := re.fullmatch(r'-(\d+)\.iff', suffix, re.I)) and int(match[1]) >= 3}
    keep = set(sorted(slots)[:limit])
    return [(source, suffix) for source, suffix in images
            if not (match := re.fullmatch(r'-(\d+)\.iff', suffix, re.I))
            or int(match[1]) < 3 or int(match[1]) in keep]



def validate_hires_thumbnail_size(size, source):
    if tuple(size) != HIRES_THUMBNAIL_SIZE:
        raise ValueError(f"Invalid hi-res thumbnail {source}: {size[0]}x{size[1]}; required 404x280")


def validate_hires_artwork(root):
    """Reject oversized or incorrectly sized artwork before building the launcher."""
    for path in Path(root).rglob('*.iff'):
        if path.stem.lower().endswith(('-qr', '-qr2')):
            continue  # QR overlays have their own dimensions, separate from thumbnails.
        with path.open('rb') as stream:
            if stream.read(12)[8:] != b'ILBM':
                raise ValueError(f"Not an ILBM thumbnail: {path}")
            while True:
                header = stream.read(8)
                if len(header) != 8:
                    raise ValueError(f"Missing BMHD in thumbnail: {path}")
                tag, length = struct.unpack('>4sI', header)
                if tag == b'BMHD':
                    validate_hires_thumbnail_size(struct.unpack('>HH', stream.read(4)), path)
                    break
                stream.seek(length + length % 2, 1)


def is_nsfw(entry):
    return 'nsfw' in {tag.strip().lower() for tag in (entry.get('subcategory') or '').split(',')}


def install_nsfw_thumbnail(base, profile):
    base = Path(base)
    roots = {'medium': 'data/img', 'hires': 'data/img_highres', 'ecs': 'data/img_ecs'}
    source = Path(roots[profile]) / 'NSFW.iff'
    # Remove all slides and QR artwork, including slots beyond the usual nine.
    for path in base.parent.glob('*.iff'):
        if re.fullmatch(re.escape(base.name) + r'(?:-\d+|-qr)?\.iff', path.name, re.I):
            path.unlink()
    shutil.copyfile(source, str(base) + '.iff')


def nsfw_artwork_plan(collection, profile):
    """Original screenshots, keyed by stable title ID, for the runtime toggle."""
    root = Path({'medium': 'data/img', 'hires': 'data/img_highres', 'ecs': 'data/img_ecs'}[profile])
    plan = {}
    placeholder = (root / 'NSFW.iff').read_bytes()
    for entry_id in set(collection.image_entries.values()):
        entry = collection.by_id.get(entry_id, {})
        if not is_nsfw(entry):
            continue
        artwork_id = entry_id
        if profile == 'ecs' and not any((root / (entry_id + suffix)).is_file()
                                        for suffix in ['.iff'] + [f'-{i}.iff' for i in range(1, 10)]):
            artwork_id = entry.get('_ecs_family', entry_id)
        originals = []
        for suffix in ['.iff'] + [f'-{i}.iff' for i in range(1, 10)]:
            source = root / (artwork_id + suffix)
            if source.is_file() and source.read_bytes() != placeholder:
                originals.append((source, suffix))
        for source, suffix in select_title_artwork(originals):
            plan[entry_id + suffix] = source
        qr = root / 'qr' / (artwork_id + '-qr.iff')
        if not qr.is_file():
            qr = root / (artwork_id + '-qr.iff')
        if qr.is_file():
            plan[entry_id + '-QR.iff'] = qr
        if entry_id + '.iff' not in plan:
            for i in [3, 2, 1, 4, 5, 6, 7, 8, 9]:
                if entry_id + f'-{i}.iff' in plan:
                    plan[entry_id + '.iff'] = plan[entry_id + f'-{i}.iff']
                    break
    return plan
