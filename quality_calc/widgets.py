"""Keys and text fields, drawn and wired up afresh on every frame.

Drawing a widget also registers where it is, so what you see is what you can click.
"""

from dataclasses import dataclass, field
from typing import Callable

import pygame

from .theme import MD, XS, Canvas

FIELD_HEIGHT = 44  # label and box


@dataclass
class Zone:
    rect: pygame.Rect
    click: Callable[[], None] | None = None
    drag: Callable[[int], None] | None = None  # given the pixels moved down since the press
    field: str | None = None


@dataclass
class Widgets:
    canvas: Canvas
    values: dict[str, str]  # text in each field
    changed: Callable[[], None]
    zones: dict[str, Zone] = field(default_factory=dict)
    order: list[str] = field(default_factory=list)  # fields on screen, for Tab
    focus: str | None = None
    caret: int = 0
    all_selected: bool = False
    pressed: str | None = None
    press_y: int = 0
    mouse: tuple[int, int] = (-1, -1)
    caret_on: bool = True
    _text_left: dict[str, int] = field(default_factory=dict)

    def begin(self):
        self.zones.clear()
        self.order.clear()

    def end(self):
        if self.focus and self.focus not in self.order:
            self.focus = None

    def _hover(self, rect):
        return rect.collidepoint(self.mouse)

    # --- drawing ---
    def key(self, id, x, y, w, h, label, click, active=None, swatch=None, enabled=True):
        """A calculator key. `active` True/False shows a lit/unlit LED; None shows no LED."""
        c = self.canvas
        rect = c.to_rect(x, y, w, h)
        hover = enabled and self._hover(rect)
        down = bool(active) or (self.pressed == id and hover)
        top, edge = (2, 1) if down else (0, 3)
        c.rect(x, y + top, w, h - top, fill="edge")
        c.rect(x, y + top, w, h - top - edge + 1, fill="surface2" if active else "key", border="dim" if hover else "strong")

        colour = "fg" if enabled else "strong"
        mid = y + top + (h - top - edge + 1) / 2
        parts = (12 if active is not None else 0) + (14 if swatch else 0)
        text = label.upper()
        width = c.width(text, XS, spacing=0.1) if text else -4
        left = x + (w - parts - width) / 2 + 0.5
        if active is not None:
            c.rect(left, mid - 3, 6, 6, fill="orange" if active else "strong")
            left += 12
        if swatch:
            c.rect(left, mid - 4.5, 9, 9, fill=swatch)
            left += 14
        c.text(left, mid, text, XS, colour, spacing=0.1)
        if enabled:
            self.zones[id] = Zone(rect, click=click)

    def field(self, id, x, y, w, label, unit="", error=False):
        c = self.canvas
        c.label(x, y + 6, label)
        box_y, box_h = y + 16, FIELD_HEIGHT - 16
        focused = self.focus == id
        border = "pink" if error else "orange" if focused else "line"
        rect = c.rect(x, box_y, w, box_h, fill="surface2", border=border)
        mid = box_y + box_h / 2
        text = self.values[id]
        if unit:
            c.text(x + w - 8, mid, unit, XS, "dim", align="right")
        clip = c.surface.get_clip()
        c.surface.set_clip(c.to_rect(x + 1, box_y + 1, w - 14 - (c.width(unit, XS) if unit else 0), box_h - 2))
        if focused and self.all_selected and text:
            c.rect(x + 8, box_y + 5, c.width(text), box_h - 10, fill="orange")
            c.text(x + 8, mid, text, MD, "black")
        else:
            c.text(x + 8, mid, text, MD, "pink" if error else "fg")
            if focused and self.caret_on:
                c.rect(x + 8 + c.width(text[:self.caret]), box_y + 6, 1.2, box_h - 12, fill="orange")
        c.surface.set_clip(clip)
        self._text_left[id] = c.px(x + 8)
        self.order.append(id)
        self.zones[id] = Zone(rect, field=id)

    # --- input ---
    def _focus(self, id, select=True):
        self.focus = id
        self.caret = len(self.values[id]) if id else 0
        self.all_selected = bool(select and id)
        self.caret_on = True

    def handle(self, event) -> bool:
        """True if the event was used."""
        if event.type == pygame.MOUSEMOTION:
            self.mouse = event.pos
            zone = self.zones.get(self.pressed)
            if zone and zone.drag:
                zone.drag(event.pos[1] - self.press_y)
            return True
        if event.type == pygame.MOUSEBUTTONDOWN and event.button == 1:
            self.mouse = event.pos
            self.pressed = next((i for i, z in reversed(self.zones.items()) if z.rect.collidepoint(event.pos)), None)
            self.press_y = event.pos[1]
            zone = self.zones.get(self.pressed)
            if zone and zone.field:
                already = self.focus == zone.field
                self._focus(zone.field, select=not already)
                if already:
                    self.caret = self._caret_at(zone.field, event.pos[0])
            else:
                self._focus(None)
            return True
        if event.type == pygame.MOUSEBUTTONUP and event.button == 1:
            self.mouse = event.pos
            zone = self.zones.get(self.pressed)
            self.pressed = None
            if zone and zone.click and zone.rect.collidepoint(event.pos):
                zone.click()
            return True
        if event.type == pygame.KEYDOWN:
            return self._key(event)
        if event.type == pygame.TEXTINPUT and self.focus:
            self._insert(event.text)
            return True
        return False

    def _caret_at(self, id, mouse_x):
        text = self.values[id]
        offset = (mouse_x - self._text_left[id]) / self.canvas.scale
        return min(range(len(text) + 1), key=lambda i: abs(self.canvas.width(text[:i]) - offset))

    def _set(self, text, caret):
        self.values[self.focus] = text
        self.caret = caret
        self.all_selected = False
        self.caret_on = True
        self.changed()

    def _insert(self, new):
        new = "".join(ch for ch in new if ch.isprintable())
        text = "" if self.all_selected else self.values[self.focus]
        caret = 0 if self.all_selected else self.caret
        if new and len(text) + len(new) <= 12:
            self._set(text[:caret] + new + text[caret:], caret + len(new))

    def _key(self, event):
        if event.key == pygame.K_TAB and self.order:
            step = -1 if event.mod & pygame.KMOD_SHIFT else 1
            if self.focus in self.order:
                at = (self.order.index(self.focus) + step) % len(self.order)
            else:
                at = 0 if step == 1 else -1
            self._focus(self.order[at])
            return True
        if not self.focus:
            return False

        text, caret = self.values[self.focus], self.caret
        ctrl = event.mod & (pygame.KMOD_CTRL | pygame.KMOD_META)
        if ctrl and event.key == pygame.K_a:
            self.all_selected = True
        elif ctrl and event.key in (pygame.K_c, pygame.K_x):
            if self.all_selected:
                pygame.scrap.put_text(text)
                if event.key == pygame.K_x:
                    self._set("", 0)
        elif ctrl and event.key == pygame.K_v:
            self._insert(pygame.scrap.get_text().strip())
        elif event.key in (pygame.K_RETURN, pygame.K_KP_ENTER, pygame.K_ESCAPE):
            self._focus(None)
        elif event.key in (pygame.K_BACKSPACE, pygame.K_DELETE):
            if self.all_selected:
                self._set("", 0)
            elif event.key == pygame.K_BACKSPACE and caret:
                self._set(text[:caret - 1] + text[caret:], caret - 1)
            elif event.key == pygame.K_DELETE:
                self._set(text[:caret] + text[caret + 1:], caret)
        elif event.key in (pygame.K_LEFT, pygame.K_HOME):
            self.caret = 0 if event.key == pygame.K_HOME or self.all_selected else max(0, caret - 1)
            self.all_selected = False
        elif event.key in (pygame.K_RIGHT, pygame.K_END):
            end = len(text)
            self.caret = end if event.key == pygame.K_END or self.all_selected else min(end, caret + 1)
            self.all_selected = False
        else:
            return False
        self.caret_on = True
        return True
