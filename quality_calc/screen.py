"""Keeps the window inside the screen it opens on."""

import ctypes
import sys
from ctypes import wintypes

import pygame

SHARE = 0.85  # of the screen the window may fill when it opens
NEAREST = 2  # MONITOR_DEFAULTTONEAREST
KEEP_ORDER = 0x0004 | 0x0010  # SWP_NOZORDER | SWP_NOACTIVATE


def opening_size(design, screen) -> tuple[int, int]:
    """The largest window of the design's shape that suits the screen."""
    scale = min(SHARE * s / d for s, d in zip(screen, design))
    return round(design[0] * scale), round(design[1] * scale)


class _Monitor(ctypes.Structure):
    _fields_ = [("size", wintypes.DWORD), ("full", wintypes.RECT), ("work", wintypes.RECT), ("flags", wintypes.DWORD)]


def fit_to_screen(design):
    """Shrink and centre the window if it is too big for the screen it is on.

    The window is sized for the main screen, but tools such as PowerToys FancyZones can move
    a new window to a smaller one. Whatever hangs off the edge is then left blank.
    """
    if sys.platform != "win32" or pygame.display.get_driver() != "windows":
        return
    user32 = ctypes.WinDLL("user32")
    user32.MonitorFromWindow.restype = wintypes.HMONITOR
    user32.GetMonitorInfoW.argtypes = [wintypes.HMONITOR, ctypes.POINTER(_Monitor)]
    window = wintypes.HWND(pygame.display.get_wm_info()["window"])
    if user32.IsZoomed(window) or user32.IsIconic(window):
        return
    monitor, outer, inner = _Monitor(ctypes.sizeof(_Monitor)), wintypes.RECT(), wintypes.RECT()
    found = user32.GetMonitorInfoW(user32.MonitorFromWindow(window, NEAREST), ctypes.byref(monitor))
    if not (found and user32.GetWindowRect(window, ctypes.byref(outer)) and user32.GetClientRect(window, ctypes.byref(inner))):
        return
    work = monitor.work
    room = work.right - work.left, work.bottom - work.top
    width, height = outer.right - outer.left, outer.bottom - outer.top
    if width <= room[0] and height <= room[1]:
        return
    fitted = opening_size(design, room)
    width, height = fitted[0] + width - inner.right, fitted[1] + height - inner.bottom  # with the title bar and borders
    left, top = work.left + (room[0] - width) // 2, work.top + (room[1] - height) // 2
    user32.SetWindowPos(window, None, left, top, width, height, KEEP_ORDER)
