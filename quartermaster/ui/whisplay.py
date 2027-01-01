"""Pi 5 + Whisplay HAT+ touch target (the ``whisplay`` display profile).

The panel is a 480x640 portrait DSI framebuffer (32bpp); the app renders a 640x480
landscape frame and this module rotates it onto the panel. Touch comes from the Goodix
capacitive controller as a standard evdev device, mapped back into landscape coordinates.
"""

import mmap
import os
import select
import time
import types
from pathlib import Path

from PIL import Image, ImageDraw

from quartermaster.ui import display as _fb
from quartermaster.ui.keys import EVENT as _EVENT  # kernel input_event: struct("llHHi")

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


# --- Touch: evdev stream, gesture recognition -------------------------------

# Linux evdev event types/codes we care about (linux/input-event-codes.h).
_EV_SYN, _EV_KEY, _EV_ABS = 0, 1, 3
_SYN_REPORT = 0
_BTN_TOUCH = 0x14A
_ABS_MT_SLOT = 0x2F
_ABS_MT_POSITION_X, _ABS_MT_POSITION_Y = 0x35, 0x36
_ABS_MT_TRACKING_ID = 0x39

PROC_DEVICES = "/proc/bus/input/devices"
GOODIX_NAME = "goodix"


class Touch:
    """A single contact sample in logical landscape coordinates."""

    __slots__ = ("kind", "x", "y")

    def __init__(self, kind, x, y):
        self.kind = kind  # "down" | "move" | "up"
        self.x = x
        self.y = y

    def __repr__(self):
        return "Touch(%r, %d, %d)" % (self.kind, self.x, self.y)


class Gesture:
    """A recognised gesture in logical landscape coordinates."""

    __slots__ = ("kind", "x", "y", "dx", "dy")

    def __init__(self, kind, x, y, dx=0, dy=0):
        self.kind = kind  # "tap" | "long" | "drag"
        self.x = x
        self.y = y
        self.dx = dx
        self.dy = dy

    def __repr__(self):
        return "Gesture(%r, %d, %d, %d, %d)" % (self.kind, self.x, self.y, self.dx, self.dy)


def find_goodix(proc=PROC_DEVICES):
    """Path of the Goodix touchscreen's event node, found by name (never a hardcoded eventN)."""
    try:
        blocks = Path(proc).read_text(errors="replace").split("\n\n")
    except OSError as exc:
        raise OSError("cannot read %s: %s" % (proc, exc)) from exc
    for block in blocks:
        lines = block.splitlines()
        name = next((ln for ln in lines if ln.startswith("N: Name=")), "")
        handlers = next((ln for ln in lines if ln.startswith("H: Handlers=")), "")
        events = [h for h in handlers.split("=", 1)[-1].split() if h.startswith("event")]
        if events and GOODIX_NAME in name.lower():
            return "/dev/input/" + events[0]
    raise OSError("no Goodix touchscreen found in %s" % proc)


class Gestures:
    """Turn a stream of first-slot Touch samples into tap / long-press / drag gestures.

    Pure and deterministic: ``feed(touch, now)`` takes the current time in seconds and returns
    the gestures that sample completed. Only the first active contact is tracked; a second
    "down" arriving before the first lifts (a ghost or a second finger) is ignored.
    """

    TAP_MAX_MS = 300    # a press shorter than this, within SLOP, is a tap
    LONG_MS = 500       # a press held past this, within SLOP, is a long-press
    SLOP_PX = 10        # movement under this (from the down anchor) is not a drag
    ARM_COMMIT_PX = 60  # horizontal travel from the arm anchor that commits an armed swipe

    def __init__(self):
        self._active = False
        self._x0 = self._y0 = 0
        self._lx = self._ly = 0
        self._t0 = 0.0
        self._dragging = False
        self._long_fired = False
        self._armed = False

    def _end(self):
        self._active = self._dragging = self._long_fired = self._armed = False

    def feed(self, touch, now):
        out = []
        if touch.kind == "down":
            if self._active:
                return out  # ghost / second contact
            self._active = True
            self._x0, self._y0 = touch.x, touch.y
            self._lx, self._ly = touch.x, touch.y
            self._t0 = now
            self._dragging = self._long_fired = False
            return out
        if not self._active:
            return out  # stray move/up with no contact
        moved = max(abs(touch.x - self._x0), abs(touch.y - self._y0))
        if touch.kind == "move":
            if self._armed:
                # Once armed by a long-press, stream the live horizontal offset from the anchor.
                out.append(Gesture("armed", touch.x, touch.y, touch.x - self._x0, touch.y - self._y0))
                return out
            if not self._dragging and moved > self.SLOP_PX:
                self._dragging = True
            if self._dragging:
                out.append(Gesture("drag", touch.x, touch.y, touch.x - self._lx, touch.y - self._ly))
                self._lx, self._ly = touch.x, touch.y
            elif not self._long_fired and (now - self._t0) * 1000.0 >= self.LONG_MS:
                self._long_fired = self._armed = True
                out.append(Gesture("long", self._x0, self._y0))
            return out
        if touch.kind == "up":
            if self._armed:
                dx = touch.x - self._x0
                kind = "armed_commit" if abs(dx) >= self.ARM_COMMIT_PX else "armed_cancel"
                out.append(Gesture(kind, touch.x, touch.y, dx, touch.y - self._y0))
            elif self._dragging or moved > self.SLOP_PX:
                out.append(Gesture("drag", touch.x, touch.y, touch.x - self._lx, touch.y - self._ly))
            elif not self._long_fired and (now - self._t0) * 1000.0 <= self.TAP_MAX_MS:
                out.append(Gesture("tap", self._x0, self._y0))
            self._end()
        return out


class WhisplayTouch:
    """Read the Goodix capacitive controller as evdev and emit logical-landscape Touch samples."""

    profile = "whisplay"

    def __init__(self, path=None, rotation="CW"):
        self.rotation = rotation
        self._slot = 0
        self._px = self._py = 0
        self._contact = False
        self._fd = os.open(path or find_goodix(), os.O_RDONLY | os.O_NONBLOCK)

    def poll(self, timeout):
        """Touch samples that arrived within `timeout` seconds."""
        if self._fd is None:
            select.select([], [], [], timeout)
            return []
        ready, _, _ = select.select([self._fd], [], [], timeout)
        if not ready:
            return []
        try:
            data = os.read(self._fd, _EVENT.size * 64)
        except BlockingIOError:
            return []
        except OSError:
            data = b""
        touches = []
        btn = None       # frame-local BTN_TOUCH change
        lift = False     # frame-local tracking-id release on slot 0
        for off in range(0, len(data) - _EVENT.size + 1, _EVENT.size):
            _, _, kind, code, value = _EVENT.unpack_from(data, off)
            if kind == _EV_ABS:
                if code == _ABS_MT_SLOT:
                    self._slot = value
                elif self._slot == 0:
                    if code == _ABS_MT_POSITION_X:
                        self._px = value
                    elif code == _ABS_MT_POSITION_Y:
                        self._py = value
                    elif code == _ABS_MT_TRACKING_ID and value == -1:
                        lift = True
            elif kind == _EV_KEY and code == _BTN_TOUCH:
                btn = value
            elif kind == _EV_SYN and code == _SYN_REPORT:
                sample = self._commit(btn, lift)
                if sample is not None:
                    touches.append(sample)
                btn, lift = None, False
        return touches

    def _commit(self, btn, lift):
        if btn == 1 and not self._contact:
            self._contact = True
            kind = "down"
        elif (btn == 0 or lift) and self._contact:
            self._contact = False
            kind = "up"
        elif self._contact:
            kind = "move"
        else:
            return None
        x, y = to_landscape(self._px, self._py, self.rotation)
        return Touch(kind, x, y)

    def flush(self):
        """Discard samples queued while the app could not listen."""
        if self._fd is None:
            return
        try:
            while os.read(self._fd, _EVENT.size * 64):
                pass
        except OSError:
            pass

    def close(self):
        if self._fd is not None:
            try:
                os.close(self._fd)
            except OSError:
                pass
            self._fd = None


class NoKeyboard:
    """Placeholder keyboard for the touch-only whisplay profile: it never reports a key.

    The app loop calls ``keyboard.poll(timeout)`` every step; on whisplay the touch device
    does the waiting, so this returns at once and leaves the loop's pacing to the touch poll.
    """

    profile = "whisplay"

    def poll(self, timeout):
        return []

    def close(self):
        pass


# --- Bring-up diagnostic ----------------------------------------------------

def _selftest_frame(w, h):
    """A labelled landscape test frame: corner markers, title, and an up arrow."""
    img = Image.new("RGB", (w, h), (12, 12, 28))
    d = ImageDraw.Draw(img)
    d.rectangle((1, 1, w - 2, h - 2), outline=(90, 90, 160))
    m = 18
    for cx, cy in ((0, 0), (w - 1, 0), (0, h - 1), (w - 1, h - 1)):
        d.line((max(0, cx - m), cy, min(w - 1, cx + m), cy), fill=(255, 80, 80), width=3)
        d.line((cx, max(0, cy - m), cx, min(h - 1, cy + m)), fill=(255, 80, 80), width=3)
    d.text((w // 2 - 54, h // 2 - 20), "WHISPLAY SELF TEST", fill=(230, 230, 255))
    d.text((w // 2 - 34, h // 2 + 2), "hold to exit", fill=(150, 150, 190))
    ax, ay = w // 2, 40                     # up arrow = top of the landscape frame
    d.line((ax, ay + 22, ax, ay), fill=(120, 220, 120), width=3)
    d.line((ax - 10, ay + 10, ax, ay), fill=(120, 220, 120), width=3)
    d.line((ax + 10, ay + 10, ax, ay), fill=(120, 220, 120), width=3)
    return img


def _overlay(base, touch, label):
    """Copy the base frame and draw a crosshair at the touch point plus a status label."""
    img = base.copy()
    d = ImageDraw.Draw(img)
    x, y = touch.x, touch.y
    d.line((x - 16, y, x + 16, y), fill=(255, 255, 0), width=2)
    d.line((x, y - 16, x, y + 16), fill=(255, 255, 0), width=2)
    d.ellipse((x - 6, y - 6, x + 6, y + 6), outline=(255, 255, 0))
    d.text((8, 8), label, fill=(255, 255, 0))
    return img


def run_selftest(display, touch, clock=time.monotonic):
    """Blit a test frame, then track touch as a crosshair + gesture label; exit on a long-press.

    Confirms framebuffer ownership, rotation direction, and the touch transform on real glass.
    Does not close ``display`` or ``touch`` — the caller owns their lifetimes. ``clock`` is
    injectable so the gesture timing is deterministic under test.
    """
    base = _selftest_frame(display.width, display.height)
    display.show(base)
    gestures = Gestures()
    while True:
        for sample in touch.poll(0.05):
            now = clock()
            label = "%s @ %d,%d" % (sample.kind, sample.x, sample.y)
            done = False
            for g in gestures.feed(sample, now):
                label = "%s @ %d,%d" % (g.kind, g.x, g.y)
                if g.kind == "long":
                    done = True
            display.show(_overlay(base, sample, label))
            if done:
                return
