"""Task 2 — whisplay chrome: tappable footer buttons and a BACK target, with hit-tests."""

from quartermaster.ui.gfx import Canvas
from quartermaster.ui.landscape import LandscapeUI


class FakeScreen:
    title = "TEST"

    def __init__(self, hints):
        self._hints = hints

    def hints(self, app):
        return self._hints


def fake_app():
    return object()


def test_footer_buttons_map_back_to_their_verb():
    ui, app = LandscapeUI(), fake_app()
    screen = FakeScreen(hints=[("A", "Add"), ("U", "Upload")])
    c = Canvas((ui.size, ui.height))
    buttons = ui.footer(c, app, screen)
    key, rect = buttons[0]
    cx, cy = (rect[0] + rect[2]) // 2, (rect[1] + rect[3]) // 2
    assert ui.footer_at(cx, cy) == key


def test_footer_buttons_stay_within_the_panel():
    ui, app = LandscapeUI(), fake_app()
    screen = FakeScreen(hints=[("A", "Add"), ("U", "Upload"), ("S", "Start"), ("D", "Remove"), ("X", "Actions")])
    buttons = ui.footer(Canvas((ui.size, ui.height)), app, screen)
    assert all(rect[2] <= ui.size for _, rect in buttons)


def test_back_target_hit_test():
    ui = LandscapeUI()
    x0, y0, x1, y1 = ui.back_rect()
    assert ui.back_at((x0 + x1) // 2, (y0 + y1) // 2) is True
    assert ui.back_at(ui.size // 2, ui.height // 2) is False
