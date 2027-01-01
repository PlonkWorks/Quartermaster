"""Task 7 — the native 640 Home tile grid and tap-to-open."""

from quartermaster.ui.landscape import LandscapeUI
from quartermaster.ui.screens.home import Home
from quartermaster.ui.whisplay import Gesture


class FakeApp:
    def __init__(self, screen):
        self.screen = screen
        self.landscape = LandscapeUI()
        self.opened = None
        self.wardriving = False

    def open(self, name):
        self.opened = name


def fake_app(screen):
    return FakeApp(screen)


def test_home_draws_eight_tiles_anchored_under_the_status_bar():
    ui, app = LandscapeUI(), fake_app(screen=Home())
    rects = ui.home_tiles()            # the 8 computed tile rects
    assert len(rects) == 8
    assert rects[0][1] >= ui.top and rects[0][1] < ui.bottom - 150   # grid sits high, band reserved below


def test_tap_a_tile_opens_it():
    ui, app = LandscapeUI(), fake_app(screen=Home())
    r = ui.home_tiles()[3]
    Home().touch(Gesture("tap", (r[0] + r[2]) // 2, (r[1] + r[3]) // 2), app)
    assert app.opened == Home.TILES[3][1]
