"""Task 6 — wire LandscapeUI + the touch stream into the app, with zero other-profile regression."""

import pytest

from quartermaster.ui import screens
from quartermaster.ui.landscape import LandscapeUI
from quartermaster.ui.whisplay import Touch
from tests.fakes import Display
from tests.test_ui import make_app

_UI = LandscapeUI()
R = (_UI.size // 2, _UI.top + _UI.row + 2)      # a point on the second list row

DIMS = {"whisplay": (640, 480), "st7735-128": (128, 128), "st7789-240": (240, 240),
        "r36max": (240, 240), "cardputer": (240, 135)}


class FakeTouch:
    profile = "whisplay"

    def __init__(self, samples):
        self._samples = list(samples)

    def poll(self, timeout):
        out, self._samples = self._samples, []
        return out

    def close(self):
        pass


class FakeList(screens.Screen):
    title = "LIST"

    def __init__(self, count):
        self.index = 0
        self.handled = []
        self._entries = [f"item {i}" for i in range(count)]

    def hints(self, app):
        return [("Esc", "Back")]

    def square(self, ui, c, app):
        ui.rows(c, self._entries, self.index)

    def handle(self, key, app):
        self.handled.append((key.name,))
        return True


@pytest.fixture
def build_app(monkeypatch, tmp_path):
    def _build(profile, touch=None):
        w, h = DIMS[profile]
        monkeypatch.setattr(Display, "profile", profile, raising=False)
        monkeypatch.setattr(Display, "width", w, raising=False)
        monkeypatch.setattr(Display, "height", h, raising=False)
        return make_app(tmp_path, touch=touch)
    return _build


def test_whisplay_profile_builds_landscape_and_leaves_square_none(build_app):
    app = build_app(profile="whisplay")
    assert app.landscape is not None and app.square is None


def test_other_profiles_have_no_landscape(build_app):
    for p in ("cardputer", "st7735-128", "st7789-240", "r36max"):
        assert build_app(profile=p).landscape is None


def test_step_routes_a_touch_gesture_to_the_screen(build_app):
    app = build_app(profile="whisplay", touch=FakeTouch([Touch("down", *R), Touch("up", *R)]))
    app._booted = True                              # skip first-boot setup; test the touch seam
    app.stack = [FakeList(count=5)]                 # screen is a read-only property over the stack
    app.step(0.0)
    assert app.screen.handled == [("ENTER",)]       # the tap drove the row


def test_compose_uses_landscape_render_on_whisplay(build_app):
    app = build_app(profile="whisplay")
    assert app.compose().size == (640, 480)
