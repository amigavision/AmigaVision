#!/usr/bin/env python3
"""Render fixed random selections as category collages in AGA, ECS and med-res."""
import json
import random
import sqlite3
from pathlib import Path

from PIL import Image, ImageOps
import avs_query as query
import avs_util as util
import iff_ilbm
from ecs_artwork import convert, decode_artwork
from repair_hires_palettes import black_padding_palette, read_chunks

MANIFEST = Path('data/img_src/list/category-collages.json')
CATEGORIES = {
    'By Composer': 'Artists & Publishers.avs/By Composer',
    'Checkerboard Challenge': 'Demo Scene.avs/Curated Demos.avs/Coding Challenges.avs/Checkerboard Challenge',
    'Rubber Cube Challenge': 'Demo Scene.avs/Curated Demos.avs/Coding Challenges.avs/Rubber Cube Challenge',
    'Widescreen': 'Demo Scene.avs/Curated Demos.avs/Widescreen',
}


def categories(rows):
    result = {}
    for row in rows:
        if isinstance(row, list):
            result.update(categories(row))
        elif isinstance(row, dict):
            for name, value in row.items():
                if isinstance(value, list):
                    if name in CATEGORIES:
                        result[name] = value
                    result.update(categories(value))
    return result


def select_sources():
    db = sqlite3.connect('data/db/titles.sqlite3')
    db.row_factory = sqlite3.Row
    selections = {}
    for name, rows in categories(util.yaml_load('configs/AmigaVision.yaml')).items():
        candidates = []
        for row in rows:
            if name == 'By Composer':
                if not isinstance(row, dict):
                    continue
                for composer, children in row.items():
                    if not isinstance(children, list):
                        continue
                    for child in children:
                        if isinstance(child, dict) and 'image' in child:
                            candidates.append({'entry': composer, 'source': 'data/img_src/' + child['image']['path']})
            else:
                key = row if isinstance(row, str) else next(iter(row))
                if key in ('note', 'rank', 'image'):
                    continue
                matches = list(query.iter_matching_rows(db, key))
                for match in matches:
                    source = Path('data/img_highres') / (match['id'] + '.iff')
                    if source.is_file():
                        candidates.append({'entry': key, 'source': str(source)})
                        break
        if len(candidates) < 4:
            raise ValueError(f'{name}: only {len(candidates)} illustrated entries')
        selections[name] = random.sample(candidates, 4)
    db.close()
    return selections


def encode(image, mode):
    indexed = black_padding_palette(image.quantize(colors=240, method=Image.Quantize.MEDIANCUT,
                                                  dither=Image.Dither.NONE))
    palette = indexed.getpalette()
    palette += [0] * (768 - len(palette))
    return iff_ilbm.ilbm(*indexed.size, indexed.load(), palette, mode=mode, pack=1)


def main():
    selections = json.loads(MANIFEST.read_text()) if MANIFEST.exists() else select_sources()
    MANIFEST.parent.mkdir(parents=True, exist_ok=True)
    MANIFEST.write_text(json.dumps(selections, ensure_ascii=False, indent=2) + '\n')
    for name, sources in selections.items():
        canvas = Image.new('RGB', (404, 280))
        for i, item in enumerate(sources):
            source = Path(item['source'])
            image = decode_artwork(read_chunks(source))[0] if source.suffix == '.iff' else Image.open(source)
            # Fit the whole source in each quadrant; preserve aspect ratio.
            tile = ImageOps.contain(image.convert('RGB'), (200, 138), Image.Resampling.LANCZOS)
            x, y = (i % 2) * 204, (i // 2) * 142
            canvas.paste(tile, (x + (200 - tile.width)//2, y + (138 - tile.height)//2))
        slug = name.lower().replace(' ', '-') + '-collage.png'
        canvas.save(Path('data/img_src/list') / slug)
        relative = CATEGORIES[name] + '.iff'
        high = Path('data/img_highres') / relative
        high.parent.mkdir(parents=True, exist_ok=True)
        high.write_bytes(encode(canvas, 0x19004))
        medium = Path('data/img') / relative
        medium.parent.mkdir(parents=True, exist_ok=True)
        medium.write_bytes(encode(ImageOps.pad(canvas, (320, 256), Image.Resampling.LANCZOS).resize((320, 128), Image.Resampling.LANCZOS), 0x29000))
        convert((high, Path('data/img_ecs') / relative, False))
        for root, size, depth in [('data/img_highres', (404, 280), 8),
                                  ('data/img_ecs', (404, 280), 4),
                                  ('data/img', (320, 128), 8)]:
            chunks = read_chunks(Path(root) / relative)
            image, _ = decode_artwork(chunks)
            assert image.size == size and chunks[b'BMHD'][8] == depth
        print(name + ': ' + ', '.join(item['entry'] for item in sources))


if __name__ == '__main__':
    main()
