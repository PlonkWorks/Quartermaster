"""WhisplayDisplay: 32bpp framebuffer blit with landscape->panel rotation."""

import types

import pytest
from PIL import Image

from quartermaster.ui.whisplay import WhisplayDisplay


def _fake_probe(w, h, bpp, stride, order, buf=None):
    """Stand in for the opened /dev/fb0: geometry + a bytearray for the mmap."""
    if buf is None:
        buf = bytearray(h * stride)
    return types.SimpleNamespace(w=w, h=h, bpp=bpp, stride=stride, order=order, buf=buf)


def test_show_blits_rotated_32bpp_into_buffer():
    buf = bytearray(480 * 640 * 4)
    d = WhisplayDisplay(_probe=_fake_probe(w=480, h=640, bpp=32, stride=480 * 4, order="XRGB", buf=buf))
    d.show(Image.new("RGB", (640, 480), (10, 20, 30)))
    assert bytes(buf[:4]) == bytes((30, 20, 10, 0))      # pixel written in XRGB (B,G,R,X)
    assert any(buf)                                      # buffer actually filled


def test_show_resizes_wrong_size_frame_to_logical():
    d = WhisplayDisplay(_probe=_fake_probe(w=480, h=640, bpp=32, stride=480 * 4, order="XRGB"))
    d.show(Image.new("RGB", (320, 170)))                 # coerced to 640x480, must not raise


def test_init_rejects_non_32bpp_framebuffer():
    with pytest.raises(OSError):
        WhisplayDisplay(_probe=_fake_probe(w=480, h=640, bpp=16, stride=480 * 2, order="XRGB"))


def test_show_honours_stride_padding():
    stride = 480 * 4 + 64                                 # padded rows
    buf = bytearray(640 * stride)
    d = WhisplayDisplay(_probe=_fake_probe(w=480, h=640, bpp=32, stride=stride, order="BGRX", buf=buf))
    d.show(Image.new("RGB", (640, 480), (1, 2, 3)))      # row writes respect stride, no overflow
    assert any(buf)


def test_dimensions_are_logical_landscape():
    d = WhisplayDisplay(_probe=_fake_probe(w=480, h=640, bpp=32, stride=480 * 4, order="XRGB"))
    assert (d.width, d.height, d.profile) == (640, 480, "whisplay")


def test_close_blanks_the_framebuffer():
    buf = bytearray(b"\xff" * (480 * 640 * 4))
    d = WhisplayDisplay(_probe=_fake_probe(w=480, h=640, bpp=32, stride=480 * 4, order="XRGB", buf=buf))
    d.close()
    assert not any(buf)                                  # framebuffer blanked on close
