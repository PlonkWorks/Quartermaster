"""Gesture recogniser + Goodix evdev touch backend for the whisplay profile."""

import os
import struct
import tempfile

import pytest

from quartermaster.ui.whisplay import (
    Gestures,
    Touch,
    WhisplayTouch,
    find_goodix,
)

# Mirror the kernel input_event struct keys.EVENT uses, to synthesise a raw stream.
_EV = struct.Struct("llHHi")
_EV_SYN, _EV_KEY, _EV_ABS = 0, 1, 3
_SYN_REPORT = 0
_BTN_TOUCH = 0x14A
_ABS_MT_POSITION_X, _ABS_MT_POSITION_Y = 0x35, 0x36


def _abs_down(px, py):
    """Raw evdev bytes for a single-contact touch-down at panel (px, py)."""
    return b"".join(
        _EV.pack(0, 0, kind, code, value)
        for kind, code, value in (
            (_EV_ABS, _ABS_MT_POSITION_X, px),
            (_EV_ABS, _ABS_MT_POSITION_Y, py),
            (_EV_KEY, _BTN_TOUCH, 1),
            (_EV_SYN, _SYN_REPORT, 0),
        )
    )


def _fifo_with(data):
    """Write raw event bytes to a temp file and return its path (a seekable stand-in)."""
    fd, path = tempfile.mkstemp(prefix="whisplay-touch-")
    os.write(fd, data)
    os.close(fd)
    return path


# ---- Gestures recogniser (pure) --------------------------------------------

def test_gestures_quick_press_release_is_tap():
    g = Gestures()
    assert g.feed(Touch("down", 100, 100), now=0.00) == []
    out = g.feed(Touch("up", 101, 101), now=0.05)
    assert [x.kind for x in out] == ["tap"] and (out[0].x, out[0].y) == (100, 100)


def test_gestures_held_contact_is_long():
    g = Gestures()
    g.feed(Touch("down", 50, 50), now=0.0)
    assert [x.kind for x in g.feed(Touch("move", 50, 51), now=0.7)] == ["long"]


def test_gestures_movement_beyond_slop_is_drag_not_tap():
    g = Gestures()
    g.feed(Touch("down", 0, 100), now=0.0)
    g.feed(Touch("move", 0, 140), now=0.05)
    out = g.feed(Touch("up", 0, 160), now=0.10)
    assert "drag" in [x.kind for x in out] and "tap" not in [x.kind for x in out]


def test_gestures_second_contact_during_tap_ignored():
    g = Gestures()
    g.feed(Touch("down", 100, 100), now=0.0)             # first slot
    g.feed(Touch("down", 300, 300), now=0.01)            # ghost/2nd slot — ignored
    assert [x.kind for x in g.feed(Touch("up", 100, 100), now=0.04)] == ["tap"]


def test_long_press_then_horizontal_streams_armed_offsets():
    g = Gestures()
    g.feed(Touch("down", 100, 50), 0.0)
    out = g.feed(Touch("move", 100, 50), 0.6)        # held past LONG_MS, no move → long
    assert any(e.kind == "long" for e in out)
    out = g.feed(Touch("move", 70, 50), 0.7)         # now drag left
    assert out and out[-1].kind == "armed" and out[-1].dx < 0


def test_release_past_threshold_commits_else_cancels():
    g = Gestures()
    g.feed(Touch("down", 100, 50), 0.0); g.feed(Touch("move", 100, 50), 0.6)
    g.feed(Touch("move", 100 - Gestures.ARM_COMMIT_PX - 5, 50), 0.7)
    assert g.feed(Touch("up", 100 - Gestures.ARM_COMMIT_PX - 5, 50), 0.8)[-1].kind == "armed_commit"
    g2 = Gestures()
    g2.feed(Touch("down", 100, 50), 0.0); g2.feed(Touch("move", 100, 50), 0.6)
    g2.feed(Touch("move", 95, 50), 0.7)
    assert g2.feed(Touch("up", 95, 50), 0.8)[-1].kind == "armed_cancel"


def test_vertical_drag_never_arms():
    g = Gestures()
    g.feed(Touch("down", 100, 50), 0.0)
    out = g.feed(Touch("move", 100, 90), 0.1)        # moved before LONG_MS, vertically
    assert out and out[0].kind == "drag" and all(e.kind != "armed" for e in out)


# ---- WhisplayTouch evdev backend -------------------------------------------

def test_touch_parses_evdev_abs_stream_to_logical():
    t = WhisplayTouch(path=_fifo_with(_abs_down(px=0, py=639)), rotation="CW")
    try:
        evs = t.poll(0.01)
    finally:
        t.close()
    assert evs and evs[0].kind == "down" and (evs[0].x, evs[0].y) == (639, 479)


def test_touch_absent_device_raises_oserror():
    with pytest.raises(OSError):
        WhisplayTouch(path="/dev/input/does-not-exist")


_PROC_WITH_GOODIX = (
    'I: Bus=0011 Vendor=0001 Product=0001 Version=ab41\n'
    'N: Name="AT Translated Set 2 keyboard"\n'
    'H: Handlers=sysrq kbd event0 \n'
    '\n'
    'I: Bus=0018 Vendor=0416 Product=1001 Version=0100\n'
    'N: Name="Goodix Capacitive TouchScreen"\n'
    'H: Handlers=mouse0 event5 \n'
)
_PROC_NO_GOODIX = (
    'I: Bus=0011 Vendor=0001 Product=0001 Version=ab41\n'
    'N: Name="AT Translated Set 2 keyboard"\n'
    'H: Handlers=sysrq kbd event0 \n'
)


def test_find_goodix_by_name_not_hardcoded_event():
    proc = _fifo_with(_PROC_WITH_GOODIX.encode())
    assert find_goodix(proc=proc) == "/dev/input/event5"   # the Goodix, not event0


def test_find_goodix_absent_raises_oserror():
    proc = _fifo_with(_PROC_NO_GOODIX.encode())
    with pytest.raises(OSError):
        find_goodix(proc=proc)
