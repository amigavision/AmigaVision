#!/usr/bin/env python3
"""Render Compo Player's fixed 640x256 UI in AmigaVision colors."""
from pathlib import Path
from PIL import Image, ImageDraw, ImageFont
import iff_ilbm


def render():
    image = Image.new('P', (640, 256), 0)
    # Each even/odd pair is background/text. CoP writes text into bitplane zero.
    palette = [0, 0, 0, 255, 255, 255, 0, 34, 51, 0, 204, 238,
               0, 68, 85, 255, 255, 255, 0, 153, 187, 255, 255, 255] + [0] * 24
    image.putpalette(palette + [0] * (768 - len(palette)))
    draw = ImageDraw.Draw(image)
    draw.rectangle((0, 0, 639, 255), fill=2)
    for box in [(5, 2, 242, 252), (262, 2, 634, 24)]:
        draw.rectangle(box, fill=0, outline=6)
    for x in (261, 357, 453, 549):
        for top, bottom in ((90, 164), (166, 176), (178, 252)):
            draw.rectangle((x, top, x + 85, bottom), fill=0, outline=6)
    font = ImageFont.load_default()
    draw.text((264, 3), 'Name:', fill=6, font=font)
    draw.text((264, 14), 'Size:', fill=6, font=font)
    draw.text((400, 14), 'Format:', fill=6, font=font)
    draw.text((520, 14), 'Time:', fill=6, font=font)
    draw.text((528, 3), 'Pos:', fill=6, font=font)
    # Render the wordmark at twice the bitmap font's native size.
    wordmark = Image.new('P', (100, 14), 2)
    ImageDraw.Draw(wordmark).text((0, 0), 'AMIGAVISION', fill=6, font=font)
    image.paste(wordmark.resize((200, 28), Image.Resampling.NEAREST), (348, 36))
    draw.text((300, 70), 'SPACE: Pause   L: Load   ESC: Return', fill=6, font=font)
    target = Path(__file__).resolve().parents[1] / 'configs/Layers/Base/DH1/Players/CompoPlayer/AmigaVision.ilbm'
    target.write_bytes(iff_ilbm.ilbm(640, 256, image.load(), palette, mode=0x8000))
    return image


if __name__ == '__main__':
    render()
