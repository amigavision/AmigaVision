"""Generate the installer subset from Libre Baskerville and the AmigaVision SVG."""
from pathlib import Path
import hashlib
import sys
import xml.etree.ElementTree as ET
from fontTools import subset
from fontTools.pens.cu2quPen import Cu2QuPen
from fontTools.pens.transformPen import TransformPen
from fontTools.pens.ttGlyphPen import TTGlyphPen
from fontTools.svgLib.path import parse_path
from fontTools.ttLib import TTFont

root = Path(__file__).resolve().parent
source = Path(sys.argv[1])
if hashlib.sha256(source.read_bytes()).hexdigest() != 'dbcc0e48671e24477635ad90429f23e1dc948d3726b0a9487e79ce8e1a9112d5':
    raise ValueError('Expected the pinned Libre Baskerville Regular WOFF2')
font = TTFont(source, recalcTimestamp=False)
font.flavor = None
sub = subset.Subsetter()
sub.populate(unicodes=range(32, 127))
sub.subset(font)
pen = TTGlyphPen(None)
outline = TransformPen(Cu2QuPen(pen, 1), (64, 0, 0, -64, 0, 42*64))
for path in ET.parse(root/'amigavision.svg').iter('{http://www.w3.org/2000/svg}path'):
    parse_path(path.attrib['d'], outline)
font.setGlyphOrder(font.getGlyphOrder()+['logo'])
font['glyf']['logo'] = pen.glyph()
font['hmtx']['logo'] = (412*64, 0)
for table in font['cmap'].tables:
    if table.isUnicode():
        table.cmap[0xe000] = 'logo'
for record in font['name'].names:
    if record.nameID in (1, 3, 4, 6, 16):
        record.string = 'AmigaVisionSetup'.encode(record.getEncoding())
font.save(root/'setup.ttf')
