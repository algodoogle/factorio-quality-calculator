"""The Workspace app's look: colours from its tokens.css, and drawing helpers.

Square corners, 1px lines, no shadows, Consolas, letter-spaced capitals for labels.
Everything is placed in logical units; `Canvas.scale` turns them into pixels.
"""

import pygame

MONO = "consolas,cascadiamono,jetbrainsmono,menlo,dejavusansmono"

XS, SM, MD, LG, XL = 11, 12, 13, 16, 22
CAPS = 0.12  # letter spacing for labels, in ems


def _hex(value: str) -> tuple[int, int, int]:
    return tuple(int(value[i:i + 2], 16) for i in (0, 2, 4))


def _palette(**colours):
    return {name: _hex(value) for name, value in colours.items()}


_SHARED = dict(orange="ff4f00", orange_edge="9e3100", black="111111")

DARK = _palette(
    **_SHARED, bg="111111", surface="272822", surface2="1c1c19", fg="f8f8f2", dim="a8a89c",
    line="3b3b36", strong="57574f", key="2f2f2b", edge="0a0a0a",
    green="a6e22e", yellow="e6db74", cyan="66d9ef", pink="f92672",
)
LIGHT = _palette(
    **_SHARED, bg="f4f4f0", surface="ffffff", surface2="ebebe6", fg="111111", dim="5c5c55",
    line="c9c9c3", strong="8f8f88", key="fbfbf8", edge="9a9a93",
    green="5a8a00", yellow="9a8a00", cyan="0f8aa6", pink="d1105a",
)


class Canvas:
    def __init__(self):
        self.surface: pygame.Surface | None = None
        self.scale = 1.0
        self.colours = DARK
        self._fonts = {}
        self._texts = {}

    def begin(self, surface, scale):
        if scale != self.scale:
            self._fonts.clear()
            self._texts.clear()
        if len(self._texts) > 2000:
            self._texts.clear()
        self.surface, self.scale = surface, scale
        surface.fill(self.colours["bg"])

    def px(self, value) -> int:
        return round(value * self.scale)

    def to_rect(self, x, y, w, h) -> pygame.Rect:
        left, top = self.px(x), self.px(y)
        return pygame.Rect(left, top, self.px(x + w) - left, self.px(y + h) - top)

    # --- shapes ---
    def rect(self, x, y, w, h, fill=None, border=None) -> pygame.Rect:
        r = self.to_rect(x, y, w, h)
        if fill:
            self.surface.fill(self.colours.get(fill, fill), r)
        if border:
            pygame.draw.rect(self.surface, self.colours[border], r, max(1, int(self.scale)))
        return r

    def path(self, points, colour, arrow=True):
        """Straight segments, ending in an arrowhead."""
        colour = self.colours[colour]
        width = max(1, round(1.5 * self.scale))
        pts = [(self.px(x), self.px(y)) for x, y in points]
        (x1, y1), (x2, y2) = pts[-2], pts[-1]
        dx, dy = (x2 > x1) - (x2 < x1), (y2 > y1) - (y2 < y1)
        size = self.px(6)
        if arrow:
            base = (x2 - dx * size, y2 - dy * size)
            half = self.px(4)
            pygame.draw.polygon(self.surface, colour, [
                (x2, y2), (base[0] + dy * half, base[1] + dx * half), (base[0] - dy * half, base[1] - dx * half)])
            pts[-1] = base
        pygame.draw.lines(self.surface, colour, False, pts, width)

    # --- text ---
    def font(self, size, bold=False) -> pygame.font.Font:
        key = (size, bold)
        if key not in self._fonts:
            self._fonts[key] = pygame.font.SysFont(MONO, max(6, self.px(size)), bold=bold)
        return self._fonts[key]

    def _render(self, text, size, colour, bold, spacing) -> pygame.Surface:
        key = (text, size, colour, bold, spacing)
        if key not in self._texts:
            font = self.font(size, bold)
            if not spacing:
                image = font.render(text, True, colour)
            else:
                gap = spacing * size * self.scale
                glyphs = [font.render(ch, True, colour) for ch in text]
                width = sum(g.get_width() for g in glyphs) + gap * len(glyphs)
                image = pygame.Surface((max(1, round(width)), font.get_height()), pygame.SRCALPHA)
                x = 0.0
                for glyph in glyphs:
                    image.blit(glyph, (round(x), 0))
                    x += glyph.get_width() + gap
            self._texts[key] = image
        return self._texts[key]

    def width(self, text, size=MD, bold=False, spacing=0) -> float:
        return (self.font(size, bold).size(text)[0] + spacing * size * self.scale * len(text)) / self.scale

    def text(self, x, y, text, size=MD, colour="fg", bold=False, spacing=0, align="left"):
        """Draw text whose vertical middle is at y. Returns its width."""
        if not text:
            return 0
        image = self._render(text, size, self.colours[colour], bold, spacing)
        width = image.get_width()
        left = self.px(x) - {"left": 0, "centre": width // 2, "right": width}[align]
        self.surface.blit(image, (left, self.px(y) - image.get_height() // 2))
        return width / self.scale

    def label(self, x, y, text, colour="dim", size=XS, align="left", bold=False):
        """Small letter-spaced capitals."""
        return self.text(x, y, text.upper(), size, colour, bold, CAPS, align)
