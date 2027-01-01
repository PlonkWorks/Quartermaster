"""Task 4 — render() dispatch: one details widget, reuse of widget-pure .square() bodies, interim."""

from quartermaster.ui import gfx, screens
from quartermaster.ui.landscape import LandscapeUI


class _HW:
    battery = None


class FakeApp:
    def __init__(self, screen):
        self.screen = screen
        self.hw = _HW()


def fake_app(screen):
    return FakeApp(screen)


class FakeDetails(screens.Details):
    def __init__(self, rows=None):
        super().__init__("DETAILS")
        self._rows = rows or [("A", "1")]

    def rows(self, app):
        return self._rows


class FakeSquareScreen(screens.Screen):
    title = "SQ"

    def __init__(self):
        self.drew = False

    def hints(self, app):
        return [("Esc", "Back")]

    def square(self, ui, c, app):
        self.drew = True
        ui.rows(c, ["one", "two"])
        return "OK select"


class FakeBespoke(screens.Screen):
    title = "BESPOKE"

    def hints(self, app):
        return [("Esc", "Back")]

    def render(self, c, app):
        c.text((10, 10), "bespoke", gfx.font("ui", 11))


def capture_rows_during_render(ui, app):
    """Record (label, value) of every row the render drew through the shared widget."""
    recorded, orig = [], ui.rows

    def spy(c, entries, *a, **k):
        for e in entries:
            recorded.append(e if isinstance(e, str) else (e[0], e[1]))
        return orig(c, entries, *a, **k)

    ui.rows = spy
    ui.render(app, ())
    return recorded


def test_render_returns_native_panel_size():
    ui, app = LandscapeUI(), fake_app(FakeDetails())
    assert ui.render(app, banners=()).size == (640, 480)


def test_every_details_subclass_rides_one_widget():
    ui, app = LandscapeUI(), fake_app(FakeDetails(rows=[("Name", "Zeus"), ("Band", "2.4")]))
    drawn = capture_rows_during_render(ui, app)
    assert ("Name", "Zeus") in drawn and ui.last_path == "details"


def test_widget_pure_screen_reuses_its_own_square_body():
    screen = FakeSquareScreen()
    ui, app = LandscapeUI(), fake_app(screen)
    img = ui.render(app, banners=())
    assert img.size == (640, 480) and ui.last_path == "square" and screen.drew is True


def test_bespoke_screen_uses_the_interim_fallback_not_blank():
    ui, app = LandscapeUI(), fake_app(FakeBespoke())
    assert ui.render(app, banners=()).size == (640, 480) and ui.last_path == "interim"


def test_notice_returns_a_panel_image():
    ui = LandscapeUI()
    assert ui.notice("please wait").size == (640, 480)
