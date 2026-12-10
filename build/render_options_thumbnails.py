#!/usr/bin/env python3
"""Pre-render Options labels with the NSFW card's white display font on black."""
import os
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont
import iff_ilbm
from avs_nsfw import CONTENT_OPTION, PREVIEW_OPTIONS
from ecs_artwork import convert, decode_artwork
from repair_hires_palettes import black_padding_palette, read_chunks

OPTIONS = Path('configs/Layers/Base/DH1/AVS/Options.avs')


def option_labels():
    names = {path.stem for path in OPTIONS.glob('*.run')}
    names.update([CONTENT_OPTION, *PREVIEW_OPTIONS.values()])
    # Option actions occupy column 18; only the setting name is artwork.
    labels = {name: name[:17].strip() for name in sorted(names)}
    return {name: 'Launcher Resolution' if label == 'Launcher Res' else label
            for name, label in labels.items()}


def render_label(label, size, font_path):
    lines = label.split()
    scale = 4
    width, height = size
    image = Image.new('RGB', (width * scale, height * scale))
    draw = ImageDraw.Draw(image)
    # Keep both lines at the same font size, fitting the longest word.
    for point_size in range(100, 15, -1):
        font = ImageFont.truetype(str(font_path), point_size * scale)
        boxes = [draw.textbbox((0, 0), line, font=font) for line in lines]
        line_height = max(box[3] - box[1] for box in boxes)
        gap = 14 * scale
        total = len(lines) * line_height + (len(lines) - 1) * gap
        if max(box[2] - box[0] for box in boxes) <= (width - 44) * scale and total <= (height - 64) * scale:
            break
    top = (height * scale - total) // 2
    for line, box in zip(lines, boxes):
        left = (width * scale - (box[2] - box[0])) // 2 - box[0]
        draw.text((left, top - box[1]), line, font=font, fill='white')
        top += line_height + gap
    return image.resize(size, Image.Resampling.LANCZOS)


def encode(image, mode):
    indexed = black_padding_palette(image.quantize(colors=240, dither=Image.Dither.NONE))
    palette = indexed.getpalette()
    palette += [0] * (768 - len(palette))
    return iff_ilbm.ilbm(*indexed.size, indexed.load(), palette, mode=mode, pack=1)


def main():
    content = Path(os.environ.get('AVSCONTENT', str(Path(__file__).resolve().parents[2] / 'AV-Content')))
    font_path = content / 'fonts/display.otf'
    if not font_path.is_file():
        raise FileNotFoundError(font_path)
    labels = option_labels()
    rendered = {}
    for name, label in labels.items():
        high = Path('data/img_highres/Options.avs') / (name + '.iff')
        ecs = Path('data/img_ecs/Options.avs') / (name + '.iff')
        high.parent.mkdir(parents=True, exist_ok=True)
        if label not in rendered:
            native = render_label(label, (404, 280), font_path)
            medium = render_label(label, (320, 256), font_path).resize((320, 128), Image.Resampling.LANCZOS)
            rendered[label] = encode(native, 0x19004), encode(medium, 0x29000)
        high.write_bytes(rendered[label][0])
        (OPTIONS / (name + '.iff')).write_bytes(rendered[label][1])
        convert((high, ecs, False))
        for path, size, depth in [(high, (404, 280), 8), (ecs, (404, 280), 4),
                                  (OPTIONS / (name + '.iff'), (320, 128), 8)]:
            chunks = read_chunks(path)
            image, _ = decode_artwork(chunks)
            assert image.size == size and chunks[b'BMHD'][8] == depth
            assert chunks[b'BMHD'][10] == 1
    print(f'Rendered {len(labels)} Options entries with {len(rendered)} distinct two-line labels; AGA/ECS/medium formats verified')


if __name__ == '__main__':
    main()
