#!/usr/bin/env python3
"""Render approved online composer photos, retaining the downloaded originals."""
import json
from pathlib import Path
from PIL import Image, ImageOps
from ecs_artwork import convert, decode_artwork
from repair_hires_palettes import read_chunks
from render_category_collages import encode


def main():
    manifest = Path('data/img_src/composer/landscape-selections.json')
    selections = json.loads(manifest.read_text())
    config = Path('configs/Lists/Games-Gameographies.yaml')
    text = config.read_text()
    collages = Path('data/img_src/list/category-collages.json')
    collage_data = json.loads(collages.read_text())
    for name, spec in selections.items():
        if not spec.get('approved'):
            continue
        with Image.open(spec['source']) as original:
            source_image = original.convert('RGB')
            if 'crop_bounds' in spec:
                source_image = source_image.crop(tuple(spec['crop_bounds']))
            if spec.get('crop_to_fill', True):
                image = ImageOps.fit(source_image, (404, 280),
                                     Image.Resampling.LANCZOS,
                                     centering=tuple(spec.get('centering', (0.5, 0.5))))
            else:
                image = ImageOps.pad(source_image, (404, 280), Image.Resampling.LANCZOS,
                                     color=(0, 0, 0))
        source = Path(spec['source']).with_name(Path(spec['source']).stem + '-thumbnail.png')
        image.save(source)
        relative_source = source.relative_to('data/img_src').as_posix()
        # Only change this composer's image declaration.
        start = text.index('    - ' + name + ':\n')
        end = text.find('\n    - ', start + 1)
        if end < 0:
            end = len(text)
        section = text[start:end]
        lines = section.splitlines()
        lines = [('      - image: { op: "pi", path: "' + relative_source + '" }')
                 if line.strip().startswith('- image:') else line for line in lines]
        text = text[:start] + '\n'.join(lines) + text[end:]
        relative = Path('Artists & Publishers.avs/By Composer.avs') / (name + '.iff')
        high = Path('data/img_highres') / relative
        high.parent.mkdir(parents=True, exist_ok=True)
        high.write_bytes(encode(image, 0x19004))
        medium = Path('data/img') / relative
        medium.parent.mkdir(parents=True, exist_ok=True)
        med = ImageOps.pad(image, (320, 256), Image.Resampling.LANCZOS).resize((320, 128), Image.Resampling.LANCZOS)
        medium.write_bytes(encode(med, 0x29000))
        convert((high, Path('data/img_ecs') / relative, False))
        for root, size, depth in [('data/img_highres', (404, 280), 8),
                                  ('data/img_ecs', (404, 280), 4),
                                  ('data/img', (320, 128), 8)]:
            chunks = read_chunks(Path(root) / relative)
            decoded, _ = decode_artwork(chunks)
            assert decoded.size == size and chunks[b'BMHD'][8] == depth
        for item in collage_data['By Composer']:
            if item['entry'] == name:
                item['source'] = str(source)
                item['source_url'] = spec['source_url']
                item['source_page'] = spec['source_page']
        print('Rendered ' + name)
    config.write_text(text)
    collages.write_text(json.dumps(collage_data, ensure_ascii=False, indent=2) + '\n')


if __name__ == '__main__':
    main()
