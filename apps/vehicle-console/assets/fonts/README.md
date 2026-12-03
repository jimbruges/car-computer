# Vehicle Console LCD fonts

`vehicle-lcd-matrix.ttf` and `vehicle-lcd-segments.ttf` contain original glyph
artwork made for this project. They are local, offline assets; no Renault font,
logo or OEM artwork is included.

Rebuild on a development computer with Python and `fontTools`:

```sh
python3 scripts/build-console-fonts.py
```

The matrix alphabet extends this repository's original 5×7 LCD design study.
The number font uses seven polygonal segments. Lowercase matrix glyphs have
uppercase shapes; body text uses a normal system font for legibility.
