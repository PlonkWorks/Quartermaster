"""Pure transform + pixel helpers for the Whisplay (Pi 5 + Whisplay HAT+) target."""

import pytest
from PIL import Image

from quartermaster.ui.whisplay import (
    detect_order,
    landscape_to_panel,
    to_fb_bytes,
    to_landscape,
)


def _var(bpp, r_off, b_off):
    """A 40-int fb_var_screeninfo tuple with the fields detect_order reads.

    Field indices mirror quartermaster/ui/display.py's _VAR_INFO: bits_per_pixel
    at [6], red.offset at [8], blue.offset at [14].
    """
    var = [0] * 40
    var[6] = bpp
    var[8] = r_off
    var[14] = b_off
    return tuple(var)


def test_to_landscape_cw_corners():
    # panel 480x640 portrait -> logical 640x480 landscape, clockwise
    assert to_landscape(0, 0, "CW") == (0, 479)       # panel TL -> logical BL
    assert to_landscape(0, 639, "CW") == (639, 479)   # panel TR -> logical BR
    assert to_landscape(479, 0, "CW") == (0, 0)       # panel BL -> logical TL
    assert to_landscape(479, 639, "CW") == (639, 0)   # panel BR -> logical TR


def test_to_landscape_ccw_corners():
    assert to_landscape(0, 0, "CCW") == (639, 0)
    assert to_landscape(479, 639, "CCW") == (0, 479)


def test_landscape_to_panel_dims():
    out = landscape_to_panel(Image.new("RGB", (640, 480)), "CW")
    assert out.size == (480, 640)


def test_detect_order_xrgb_vs_bgrx():
    assert detect_order(_var(bpp=32, r_off=16, b_off=0)) == "XRGB"
    assert detect_order(_var(bpp=32, r_off=0, b_off=16)) == "BGRX"


def test_detect_order_rejects_non_32bpp():
    with pytest.raises(OSError):
        detect_order(_var(bpp=16, r_off=11, b_off=0))


def test_to_fb_bytes_pixel_order():
    px = Image.new("RGB", (1, 1), (10, 20, 30))
    assert to_fb_bytes(px, "XRGB")[:4] == bytes((30, 20, 10, 0))   # B,G,R,X
    assert to_fb_bytes(px, "BGRX")[:4] == bytes((10, 20, 30, 0))   # R,G,B,X
