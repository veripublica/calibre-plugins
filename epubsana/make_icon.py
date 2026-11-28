#!/usr/bin/env python3
# epubsana for calibre — the plugin icon
# Copyright (C) 2026 Baris Kayadelen
# SPDX-License-Identifier: GPL-3.0-only
# See the LICENSE file at the root of this repository.
"""Write `plugin.png`: a **plus** on calibre's book, in the family's yellow.

    python3 epubsana/make_icon.py

**The container says which program, the glyph says which tool** (the rule
sigil-plugins' `epubsana/icon.py` states). The container is calibre's book,
as on kepubverto for calibre and the epubveri library plugin: a flat yellow
cover, a white page block behind it on the right, a short rule near the top,
measured off calibre's own `add_book.png` in epubveri-plugins' `icon.py`
(`BOOK_*`). The plugin lives only in calibre, so the book carries no ink
outline. The glyph is epubsana for Sigil's plus: two strokes with round
caps, 7 units wide, the weight of the family's tick, so at 16 px a stroke is
about 1.75 px. It says "repaired" where epubveri's tick says "checked" and
kepubverto's k names a format.

stdlib only and deterministic: the same script writes the same bytes, and a
test holds the shipped file to it.
"""

import math
import os
import struct
import zlib

HERE = os.path.dirname(os.path.abspath(__file__))
SIZE = 128
SAMPLES = 6
GRID = 64.0

PAGE = (0xf5, 0xc5, 0x18)          #: the cover, the family's yellow
BOOK_DARK = (0x4a, 0x35, 0x03)     #: the rule and the glyph, calibre-style
BOOK_PAPER = (0xff, 0xff, 0xff)    #: the pages behind the cover

# epubveri-plugins' `icon.py`, unchanged, on its 64 grid.
BOOK_COVER = (8.5, 6.8, 50.0, 63.0)
BOOK_PAGES = (10.6, 4.5, 52.4, 58.4)
BOOK_PAGE_OUTLINE = 2.1
BOOK_RULE = (17.0, 13.4, 41.5, 16.4)
BOOK_RADIUS = 1.2

#: The plus, on the 64 grid. Centred across the cover's open area below the
#: rule. The arms are a little shorter than Sigil's (11), because calibre's
#: cover is 41.5 units wide where Sigil's sheet is 44.
PLUS_CENTRE = (29.25, 40.0)
PLUS_ARM = 10.5
PLUS_WIDTH = 7.0


def _near_segment(x, y, a, b, half):
    """Within `half` of the segment a-b: a stroke with round caps."""
    ax, ay = a
    bx, by = b
    dx, dy = bx - ax, by - ay
    t = ((x - ax) * dx + (y - ay) * dy) / float(dx * dx + dy * dy)
    t = max(0.0, min(1.0, t))
    px, py = ax + t * dx - x, ay + t * dy - y
    return px * px + py * py <= half * half


def _in_plus(x, y):
    cx, cy = PLUS_CENTRE
    half = PLUS_WIDTH / 2.0
    return (_near_segment(x, y, (cx - PLUS_ARM, cy), (cx + PLUS_ARM, cy), half)
            or _near_segment(x, y, (cx, cy - PLUS_ARM), (cx, cy + PLUS_ARM),
                             half))


def _rrect(box, radius, grow=0.0):
    x0, y0, x1, y1 = box
    X0, Y0, X1, Y1 = x0 - grow, y0 - grow, x1 + grow, y1 + grow
    r = max(0.01, radius + grow)

    def at(x, y):
        cx, cy = (X0 + X1) / 2, (Y0 + Y1) / 2
        hx, hy = (X1 - X0) / 2 - r, (Y1 - Y0) / 2 - r
        qx, qy = abs(x - cx) - hx, abs(y - cy) - hy
        if qx <= 0 or qy <= 0:
            return max(qx, qy) <= r
        return math.hypot(qx, qy) <= r

    return at


_COVER = _rrect(BOOK_COVER, BOOK_RADIUS)
_PAGES = _rrect(BOOK_PAGES, BOOK_RADIUS)
_EDGE = _rrect(BOOK_PAGES, BOOK_RADIUS, BOOK_PAGE_OUTLINE)
_RULE = _rrect(BOOK_RULE, 1.0)


def colour_at(x, y):
    """The colour at one point on the 64 grid, or None outside the mark."""
    if _COVER(x, y):
        if _RULE(x, y) or _in_plus(x, y):
            return BOOK_DARK
        return PAGE
    if _PAGES(x, y):
        return BOOK_PAPER
    if _EDGE(x, y):
        return PAGE
    return None


def pixels(size=SIZE):
    """RGBA rows, straight alpha: the colour is the average of what covered."""
    rows = []
    step = GRID / size
    sub = step / SAMPLES
    total = SAMPLES * SAMPLES
    for py in range(size):
        row = bytearray()
        for px in range(size):
            r = g = b = hits = 0
            for sy in range(SAMPLES):
                y = py * step + (sy + 0.5) * sub
                for sx in range(SAMPLES):
                    c = colour_at(px * step + (sx + 0.5) * sub, y)
                    if c is not None:
                        r += c[0]
                        g += c[1]
                        b += c[2]
                        hits += 1
            if hits:
                row += bytes(((r + hits // 2) // hits, (g + hits // 2) // hits,
                              (b + hits // 2) // hits,
                              (255 * hits + total // 2) // total))
            else:
                row += b'\0\0\0\0'
        rows.append(bytes(row))
    return rows


def png(rows):
    def chunk(kind, data):
        body = kind + data
        return (struct.pack('>I', len(data)) + body
                + struct.pack('>I', zlib.crc32(body) & 0xffffffff))
    size = len(rows)
    raw = b''.join(b'\0' + row for row in rows)
    return (b'\x89PNG\r\n\x1a\n'
            + chunk(b'IHDR', struct.pack('>IIBBBBB', size, size, 8, 6, 0, 0, 0))
            + chunk(b'IDAT', zlib.compress(raw, 9))
            + chunk(b'IEND', b''))


def main():
    path = os.path.join(HERE, 'plugin.png')
    with open(path, 'wb') as handle:
        handle.write(png(pixels()))
    return path


if __name__ == '__main__':
    print(main())
