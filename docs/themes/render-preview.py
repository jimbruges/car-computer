#!/usr/bin/env python3
"""Build an original LCD design study; Pillow is a documentation-only dependency."""
from html import escape
import json
from pathlib import Path

from PIL import Image, ImageDraw

ROOT = Path(__file__).resolve().parents[2]
OUT = Path(__file__).resolve().parent
PALETTE = json.loads((ROOT / "config/themes/renault-orange.json").read_text())["config"]
# Original 5x7 bitmap alphabet. No font downloads or licensed OEM assets.
FONT = {
    "A": "01110 10001 10001 11111 10001 10001 10001",
    "B": "11110 10001 10001 11110 10001 10001 11110",
    "C": "01111 10000 10000 10000 10000 10000 01111",
    "D": "11110 10001 10001 10001 10001 10001 11110",
    "E": "11111 10000 10000 11110 10000 10000 11111",
    "F": "11111 10000 10000 11110 10000 10000 10000",
    "G": "01111 10000 10000 10111 10001 10001 01111",
    "H": "10001 10001 10001 11111 10001 10001 10001",
    "I": "11111 00100 00100 00100 00100 00100 11111",
    "J": "00111 00010 00010 00010 10010 10010 01100",
    "K": "10001 10010 10100 11000 10100 10010 10001",
    "L": "10000 10000 10000 10000 10000 10000 11111",
    "M": "10001 11011 10101 10101 10001 10001 10001",
    "N": "10001 11001 10101 10011 10001 10001 10001",
    "O": "01110 10001 10001 10001 10001 10001 01110",
    "P": "11110 10001 10001 11110 10000 10000 10000",
    "Q": "01110 10001 10001 10001 10101 10010 01101",
    "R": "11110 10001 10001 11110 10100 10010 10001",
    "S": "01111 10000 10000 01110 00001 00001 11110",
    "T": "11111 00100 00100 00100 00100 00100 00100",
    "U": "10001 10001 10001 10001 10001 10001 01110",
    "V": "10001 10001 10001 10001 10001 01010 00100",
    "W": "10001 10001 10001 10101 10101 10101 01010",
    "X": "10001 10001 01010 00100 01010 10001 10001",
    "Y": "10001 10001 01010 00100 00100 00100 00100",
    "Z": "11111 00001 00010 00100 01000 10000 11111",
    "0": "01110 10001 10011 10101 11001 10001 01110",
    "1": "00100 01100 00100 00100 00100 00100 01110",
    "2": "01110 10001 00001 00010 00100 01000 11111",
    "3": "11110 00001 00001 01110 00001 00001 11110",
    "4": "00010 00110 01010 10010 11111 00010 00010",
    "5": "11111 10000 10000 11110 00001 00001 11110",
    "6": "01110 10000 10000 11110 10001 10001 01110",
    "7": "11111 00001 00010 00100 01000 01000 01000",
    "8": "01110 10001 10001 01110 10001 10001 01110",
    "9": "01110 10001 10001 01111 00001 00001 01110",
    ":": "00000 00100 00100 00000 00100 00100 00000",
    "-": "00000 00000 00000 11111 00000 00000 00000",
    "/": "00001 00001 00010 00100 01000 10000 10000",
    ">": "10000 01000 00100 00010 00100 01000 10000",
    ".": "00000 00000 00000 00000 00000 00100 00100",
    " ": "00000 00000 00000 00000 00000 00000 00000",
}


class Scene:
    def __init__(self):
        self.svg = []
        self.shapes = []
        self.page = None

    def rect(self, x, y, w, h, color="ink", opacity=1):
        self.svg.append(f'<rect x="{x}" y="{y}" width="{w}" height="{h}" '
                        f'fill="var(--{color})" opacity="{opacity}"/>')
        self.shapes.append((self.page, x, y, w, h, color, opacity))

    def text(self, text, x, y, size=3, color="ink", opacity=1):
        paths = []
        dot = max(1, size - 1)
        for index, char in enumerate(text):
            for row, bits in enumerate(FONT[char].split()):
                for col, bit in enumerate(bits):
                    if bit == "1":
                        dx, dy = x + index * size * 6 + col * size, y + row * size
                        paths.append(f'M{dx},{dy}h{dot}v{dot}h-{dot}z')
                        self.shapes.append((self.page, dx, dy, dot, dot, color, opacity))
        self.svg.append(f'<path role="img" aria-label="{escape(text)}" '
                        f'fill="var(--{color})" opacity="{opacity}" d="{"".join(paths)}"/>')

    def begin(self, page):
        self.page = page
        hidden = '' if page == 'audio' else ' style="display:none"'
        self.svg.append(f'<g id="page-{page}"{hidden}>')

    def end(self):
        self.page = None
        self.svg.append('</g>')

    def image(self, mode):
        colors = palette(mode)
        image = Image.new("RGB", (1280, 800), colors["bezel"])
        for page, x, y, w, h, color, opacity in self.shapes:
            if page not in (None, "audio"):
                continue
            draw = ImageDraw.Draw(image, "RGBA")
            rgb = tuple(bytes.fromhex(colors[color][1:]))
            draw.rectangle((x, y, x + w - 1, y + h - 1), fill=(*rgb, round(opacity * 255)))
        return image


def palette(mode):
    suffix = "Dark" if mode == "dark" else "Light"
    return {"bezel": "#191918", "muted": "#878782", "label": "#D0D0C7",
            "lcd": PALETTE[f"backgroundColor{suffix}"],
            "ink": PALETTE[f"textColor{suffix}"]}


def build():
    s = Scene()
    s.rect(0, 0, 1280, 800, "bezel")
    s.text("ORANGE / 01", 64, 35, 3, "label")
    s.text("INTERFACE STUDY", 924, 35, 3, "muted")
    s.rect(51, 92, 1178, 572, "ink", .18)
    s.rect(56, 97, 1168, 562, "lcd")
    s.text("UNO Q", 94, 127, 3)
    s.text("20:06", 540, 120, 5)
    s.text("BT  /  OBD --", 950, 127, 3)
    s.rect(94, 174, 1092, 2, opacity=.35)

    s.begin("audio")
    s.text("SOURCE  /  PHONE", 96, 213, 3, opacity=.7)
    s.text("ANDROID AUTO", 94, 264, 9)
    s.text("WIRELESS PROJECTION", 96, 360, 4, opacity=.8)
    s.rect(94, 419, 1092, 2, opacity=.35)
    s.text("AUDIO OUTPUT", 96, 452, 3, opacity=.7)
    s.text("DISPLAY SPEAKERS", 96, 491, 5)
    s.text("OPEN", 988, 298, 4)
    s.text(">", 1132, 295, 5)
    s.end()

    s.begin("vehicle")
    s.text("VEHICLE  /  OBD-II", 96, 213, 3, opacity=.7)
    for x, title, unit in ((96, "SPEED", "KM/H"), (440, "ENGINE", "RPM"), (846, "COOLANT", "C")):
        s.text(title, x, 276, 3)
        s.text("--", x, 324, 12)
        s.text(unit, x, 428, 3, opacity=.7)
    s.rect(94, 480, 1092, 2, opacity=.35)
    s.text("WAITING FOR OBD ADAPTER", 96, 517, 4)
    s.end()

    s.begin("settings")
    s.text("SETTINGS  /  APPEARANCE", 96, 213, 3, opacity=.7)
    s.text("ORANGE LCD", 96, 277, 7)
    s.text("COLOUR PRESET: AVAILABLE", 96, 381, 4)
    s.text("THIS LCD LAYOUT: CONCEPT", 96, 445, 4)
    s.text("PHONE UI: PHONE RENDERED", 96, 509, 3, opacity=.7)
    s.end()

    s.rect(94, 590, 1092, 2, opacity=.35)
    s.text("UNO Q  /  ORANGE LCD", 96, 616, 3, opacity=.65)
    s.text("CONCEPT", 1032, 616, 3, opacity=.65)
    for x, page, label in ((56, "audio", "1 AUDIO"), (456, "vehicle", "2 VEHICLE"),
                            (856, "settings", "3 SETTINGS")):
        s.svg.append(f'<g data-page="{page}" role="button" tabindex="0" '
                     f'aria-label="Preview {page} page" style="cursor:pointer">')
        s.rect(x, 692, 368, 62, "label", .07)
        s.text(label, x + 28, 714, 3, "label")
        s.svg.append('</g>')
    s.text("DESIGN CONCEPT - NOT A BOARD SCREENSHOT", 56, 777, 2, "muted")
    return s


def svg(scene, mode):
    variables = ';'.join(f'--{key}:{value}' for key, value in palette(mode).items())
    return ('<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 1280 800" '
            f'style="{variables}" aria-labelledby="lcd-title">'
            '<title id="lcd-title">Original Renault-era orange LCD interface concept</title>'
            + ''.join(scene.svg) + '</svg>')


def main():
    scene = build()
    for mode in ("dark", "light"):
        (OUT / f"renault-{mode}.svg").write_text(svg(scene, mode))
        scene.image(mode).save(OUT / f"renault-{mode}.png", optimize=True)
    template = (OUT / "preview.template.html").read_text()
    html = template.replace("<!-- LCD_SCENE -->", svg(scene, "dark"))
    html = html.replace("/* LCD_PALETTES */", json.dumps({mode: palette(mode) for mode in ("dark", "light")}))
    (OUT / "preview.html").write_text(html)
    print("Built LCD concepts and interactive preview (sample state only).")


if __name__ == "__main__":
    main()
