"""Pi 5 + Whisplay HAT+ touch target (the ``whisplay`` display profile).

The panel is a 480x640 portrait DSI framebuffer (32bpp); the app renders a 640x480
landscape frame and this module rotates it onto the panel. Touch comes from the Goodix
capacitive controller as a standard evdev device, mapped back into landscape coordinates.
"""

import mmap
import os
import types

from PIL import Image

from quartermaster.ui import display as _fb

# The panel's native framebuffer is portrait; the app renders landscape and rotates to it.
PANEL_W, PANEL_H = 480, 640       # native framebuffer size (portrait)
LOGICAL_W, LOGICAL_H = 640, 480   # what the app draws (landscape)


def to_landscape(px, py, rotation="CW"):
    """Map a panel touch point (0..479, 0..639) to logical landscape (0..639, 0..479)."""
    if rotation == "CW":
        return (py, (PANEL_W - 1) - px)
    if rotation == "CCW":
        return ((PANEL_H - 1) - py, px)
    raise ValueError("rotation must be 'CW' or 'CCW'")


def landscape_to_panel(img, rotation="CW"):
    """Rotate a 640x480 landscape frame to the panel's 480x640 portrait orientation."""
    if rotation == "CW":
        return img.transpose(Image.Transpose.ROTATE_270)
    if rotation == "CCW":
        return img.transpose(Image.Transpose.ROTATE_90)
    raise ValueError("rotation must be 'CW' or 'CCW'")


def detect_order(var):
    """Return ``"XRGB"`` or ``"BGRX"`` from a parsed ``fb_var_screeninfo`` tuple.

    Raises ``OSError`` if the framebuffer is not 32bpp true-colour. Field indices match
    ``quartermaster/ui/display.py``'s ``_VAR_INFO``: bits_per_pixel at [6], red.offset at
    [8], blue.offset at [14].
    """
    bpp = var[6]
    if bpp != 32:
        raise OSError("Expected a 32-bit framebuffer, got %d bpp" % bpp)
    red_off, blue_off = var[8], var[14]
    if red_off == 16 and blue_off == 0:
        return "XRGB"
    if red_off == 0 and blue_off == 16:
        return "BGRX"
    raise OSError("Unsupported 32bpp channel order: red@%d blue@%d" % (red_off, blue_off))


def to_fb_bytes(img, order):
    """Pack a panel-oriented image into little-endian 32bpp bytes in ``order``.

    ``order`` is ``"XRGB"`` (memory bytes B,G,R,X) or ``"BGRX"`` (memory bytes R,G,B,X).
    Pure Pillow; never imports numpy (which the alert tones load on another thread).
    """
    r, g, b = img.convert("RGB").split()
    pad = Image.new("L", img.size, 0)
    if order == "XRGB":
        return Image.merge("RGBA", (b, g, r, pad)).tobytes()
    if order == "BGRX":
        return Image.merge("RGBA", (r, g, b, pad)).tobytes()
    raise ValueError("order must be 'XRGB' or 'BGRX'")


def _open(device):
    """Open a real 32bpp framebuffer and return its geometry + a writable mmap."""
    fd = os.open(device, os.O_RDWR)
    try:
        var = _fb._VAR_INFO.unpack_from(_fb._screen_info(fd, _fb.FBIOGET_VSCREENINFO, _fb._VAR_INFO.size))
        order = detect_order(var)  # raises OSError unless 32bpp XRGB/BGRX
        layout = _fb._fixed_layout()
        fix = layout.unpack_from(_fb._screen_info(fd, _fb.FBIOGET_FSCREENINFO, layout.size))
        size, stride = fix[2], fix[9]
        mp = mmap.mmap(fd, size, mmap.MAP_SHARED, mmap.PROT_READ | mmap.PROT_WRITE)
        return types.SimpleNamespace(w=var[0], h=var[1], bpp=var[6], stride=stride, order=order, buf=mp, fd=fd)
    except BaseException:
        os.close(fd)
        raise


class WhisplayDisplay:
    """Blit a 640x480 landscape PIL frame onto the Whisplay's 480x640 32bpp DSI panel.

    The frame is rotated to the panel's portrait orientation (``rotation`` ``"CW"`` or
    ``"CCW"`` — confirmed on glass), packed to the framebuffer's byte order, and written
    row by row honouring the hardware stride.
    """

    profile = "whisplay"

    def __init__(self, device=None, rotation="CW", _probe=None):
        if _probe is None:
            _probe = _open(device or os.environ.get("APPLAUNCH_LINUX_FBDEV_DEVICE", "/dev/fb0"))
        try:
            if _probe.bpp != 32:
                raise OSError("Expected a 32-bit framebuffer, got %d bpp" % _probe.bpp)
            if len(_probe.buf) < _probe.h * _probe.stride:
                raise OSError("Framebuffer memory is smaller than its reported geometry")
            self.panel_w, self.panel_h = _probe.w, _probe.h
            self.stride, self.order = _probe.stride, _probe.order
            self._map = _probe.buf
            self._fd = getattr(_probe, "fd", None)
            self.width, self.height = LOGICAL_W, LOGICAL_H
            self.rotation = rotation
        except BaseException:
            fd = getattr(_probe, "fd", None)
            if fd is not None:
                os.close(fd)
            raise

    def show(self, img):
        if self._map is None:
            raise OSError("Framebuffer is closed")
        if img.size != (self.width, self.height):
            img = img.resize((self.width, self.height))
        data = to_fb_bytes(landscape_to_panel(img, self.rotation), self.order)
        row = self.panel_w * 4
        for y in range(self.panel_h):
            off = y * self.stride
            self._map[off:off + row] = data[y * row:(y + 1) * row]

    def close(self):
        mp, fd = self._map, self._fd
        self._map, self._fd = None, None
        try:
            if mp is not None:
                blank = b"\x00" * (self.panel_w * 4)
                for y in range(self.panel_h):
                    off = y * self.stride
                    mp[off:off + len(blank)] = blank
                if hasattr(mp, "close"):
                    mp.close()
        finally:
            if fd is not None:
                os.close(fd)
