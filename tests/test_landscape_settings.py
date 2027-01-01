"""Task 8 — the native 640 Settings list and tap-to-act, via the shared row widget."""

from quartermaster.ui.landscape import LandscapeUI
from quartermaster.ui.screens.settings import Settings
from quartermaster.ui.whisplay import Gesture


class _HW:
    battery = None


class _TopBoard:
    active = False
    gps_enabled = False


class FakeApp:
    def __init__(self, screen):
        self.screen = screen
        self.hw = _HW()
        self.cfg = {}
        self.square = None
        self.top_board = _TopBoard()
        self.landscape = LandscapeUI()


def fake_app(screen):
    return FakeApp(screen)


class _Settings(Settings):
    """A Settings with injected items and a recording handle(), skipping the config-built __init__."""

    def __init__(self, items):
        self.items = items
        self.index = 0
        self.top = 0
        self.handled = []

    def handle(self, key, app):
        self.handled.append((key.name,))
        return True


def settings_with(items):
    return _Settings(items)


def capture_rows_during_render(ui, app):
    recorded, orig = [], ui.rows

    def spy(c, entries, *a, **k):
        for e in entries:
            recorded.append(e if isinstance(e, str) else (e[0], e[1]))
        return orig(c, entries, *a, **k)

    ui.rows = spy
    ui.render(app, ())
    return recorded


def test_settings_rows_render_with_values():
    ui, app = LandscapeUI(), fake_app(screen=settings_with(items=[("theme", "Theme", None, "")]))
    drawn = capture_rows_during_render(ui, app)
    assert any(label == "Theme" for label, *_ in drawn)


def test_tap_a_setting_triggers_its_action():
    ui, app = LandscapeUI(), fake_app(screen=settings_with(items=[("theme", "Theme", None, "")]))
    ui.render(app, ())
    r = ui.row_rect(0)
    app.screen.touch(Gesture("tap", (r[0] + r[2]) // 2, (r[1] + r[3]) // 2), app)
    assert app.screen.index == 0 and app.screen.handled == [("ENTER",)]
