#!/usr/bin/env python3
"""Build original LCD fonts. fontTools is a build dependency, never a board dependency."""
import ast
from pathlib import Path

from fontTools.fontBuilder import FontBuilder
from fontTools.pens.ttGlyphPen import TTGlyphPen

ROOT = Path(__file__).resolve().parents[1]
OUTPUT = ROOT / 'apps/vehicle-console/assets/fonts'


def bitmap_alphabet():
    # Reuse this project's original alphabet without importing Pillow/render code.
    tree = ast.parse((ROOT / 'docs/themes/render-preview.py').read_text())
    alphabet = next(ast.literal_eval(node.value) for node in tree.body if isinstance(node, ast.Assign)
                    and any(isinstance(target, ast.Name) and target.id == 'FONT' for target in node.targets))
    alphabet.update({
        '+': '00000 00100 00100 11111 00100 00100 00000',
        '%': '11001 11010 00100 01000 10110 00110 00000',
        '°': '01100 10010 10010 01100 00000 00000 00000',
        '(': '00010 00100 01000 01000 01000 00100 00010',
        ')': '01000 00100 00010 00010 00010 00100 01000',
        '?': '01110 10001 00001 00010 00100 00000 00100',
        '←': '00000 00100 01000 11111 01000 00100 00000',
        '↑': '00100 01110 10101 00100 00100 00100 00000',
        '↗': '00111 00011 00101 01000 10000 00000 00000',
        '▾': '00000 00000 11111 01110 00100 00000 00000',
        '−': alphabet['-'],
    })
    alphabet.update({char.lower(): rows for char, rows in list(alphabet.items()) if char.isalpha()})
    return alphabet


def polygon(pen, points):
    pen.moveTo(points[0])
    for point in points[1:]: pen.lineTo(point)
    pen.closePath()


def dot_glyph(rows):
    pen = TTGlyphPen(None)
    for row, bits in enumerate(rows.split()):
        for col, bit in enumerate(bits):
            if bit == '1':
                x, y = col * 100 + 11, (6 - row) * 100 + 11
                polygon(pen, [(x,y), (x,y+78), (x+78,y+78), (x+78,y)])
    return pen.glyph()


SEGMENTS = {'0':'ab cdef'.replace(' ',''), '1':'bc', '2':'abdeg', '3':'abcdg',
            '4':'bcfg', '5':'acdfg', '6':'acdefg', '7':'abc', '8':'abcdefg', '9':'abcdfg', '-':'g', '−':'g'}


def segment_glyph(char):
    pen = TTGlyphPen(None)
    def horizontal(y):
        polygon(pen, [(64,y+38), (96,y+76), (426,y+76), (464,y+38), (426,y), (96,y)])
    def vertical(x, y):
        polygon(pen, [(x,y+38), (x+38,y), (x+76,y+38), (x+76,y+272), (x+38,y+310), (x,y+272)])
    for segment in SEGMENTS.get(char, ''):
        if segment == 'a': horizontal(644)
        elif segment == 'g': horizontal(322)
        elif segment == 'd': horizontal(0)
        elif segment == 'f': vertical(0,377)
        elif segment == 'b': vertical(454,377)
        elif segment == 'e': vertical(0,55)
        elif segment == 'c': vertical(454,55)
    if char == '.': polygon(pen, [(480,0),(480,68),(548,68),(548,0)])
    if char == ':':
        for y in [178,458]: polygon(pen, [(233,y),(233,y+68),(301,y+68),(301,y)])
    return pen.glyph()


def build(family, alphabet, glyph, filename):
    names = {char: f'uni{ord(char):04X}' for char in alphabet}
    builder = FontBuilder(1000, isTTF=True)
    order = ['.notdef'] + list(names.values())
    builder.setupGlyphOrder(order)
    builder.setupCharacterMap({ord(char): name for char, name in names.items()})
    glyphs = {'.notdef': dot_glyph('11111 10001 10101 10001 10101 10001 11111')}
    glyphs.update({name: glyph(char, alphabet[char]) for char, name in names.items()})
    builder.setupGlyf(glyphs)
    builder.setupHorizontalMetrics({name:(600,0) for name in order})
    builder.setupHorizontalHeader(ascent=850, descent=-150)
    builder.setupNameTable({'familyName':family, 'styleName':'Regular', 'uniqueFontIdentifier':family+'-1.0',
                           'fullName':family, 'psName':family.replace(' ',''), 'version':'Version 1.0',
                           'copyright':'Original glyph artwork for UNO Q Vehicle Console, 2026.'})
    builder.setupOS2(sTypoAscender=850, sTypoDescender=-150, usWinAscent=850, usWinDescent=150)
    builder.setupPost(isFixedPitch=1)
    builder.setupMaxp()
    builder.save(OUTPUT / filename)


def main():
    OUTPUT.mkdir(parents=True, exist_ok=True)
    build('Vehicle LCD Matrix', bitmap_alphabet(), lambda char, rows: dot_glyph(rows), 'vehicle-lcd-matrix.ttf')
    build('Vehicle LCD Segments', {char: '' for char in '0123456789.-−: '},
          lambda char, _: segment_glyph(char), 'vehicle-lcd-segments.ttf')
    print('Built original matrix and segmented fonts in', OUTPUT)


if __name__ == '__main__': main()
