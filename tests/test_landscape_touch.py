"""Task 5 — touch(gesture, app) dispatch: screen first-refusal, tap-to-act, BACK, drag-scroll."""

from quartermaster.ui import gfx, screens
from quartermaster.ui.keys import Key
from quartermaster.ui.landscape import LandscapeUI
from quartermaster.ui.whisplay import Gesture


class _HW:
    battery = None


class FakeApp:
    def __init__(self, screen):
        self.screen = screen
        self.hw = _HW()


def fake_app(screen):
    return FakeApp(screen)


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


class FakeInterim(screens.Screen):
    """A list-less screen: no .square, renders itself (interim path draws no rows)."""

    title = "INTERIM"

    def __init__(self):
        self.handled = []

    def hints(self, app):
        return []

    def render(self, c, app):
        c.text((10, 10), "not a list", gfx.font("ui", 11))

    def handle(self, key, app):
        self.handled.append((key.name,))
        return True


class FakeBespokeTouch(screens.Screen):
    title = "BESPOKE"

    def __init__(self):
        self.touch_calls = 0
        self.handled = []

    def hints(self, app):
        return []

    def touch(self, event, app):
        self.touch_calls += 1
        return True

    def handle(self, key, app):
        self.handled.append((key.name,))
        return True


class FakeFooterScreen(screens.Screen):
    """A list-less screen whose footer hints use display labels, not key names."""

    title = "FOOT"

    def __init__(self):
        self.handled = []

    def hints(self, app):
        return [("OK", "Select"), ("Esc", "Back")]

    def handle(self, key, app):
        self.handled.append(key.name)
        return True


def test_footer_ok_tap_dispatches_enter_not_the_label():
    # The footer records the hint's display label ("OK"); a tap must dispatch the canonical
    # key name (ENTER), or the button is inert because Key("OK") != "ENTER".
    ui, app = LandscapeUI(), fake_app(FakeFooterScreen())
    ui.render(app, ())                              # draws + records the footer buttons
    rect = next(r for k, r in ui._footer_buttons if k == "OK")
    ui.touch(Gesture("tap", (rect[0] + rect[2]) // 2, (rect[1] + rect[3]) // 2), app)
    assert app.screen.handled == ["ENTER"]


def test_tap_on_row_opens_it_with_index_set():
    ui, app = LandscapeUI(), fake_app(screen=FakeList(count=10))
    ui.render(app, ())                              # establish geometry
    x0, y0, x1, y1 = ui.row_rect(2)
    ui.touch(Gesture("tap", (x0 + x1) // 2, (y0 + y1) // 2), app)
    assert app.screen.index == ui.top_row + 2
    assert app.screen.handled == [("ENTER",)]


def test_tap_on_back_pops():
    ui, app = LandscapeUI(), fake_app(screen=FakeList(count=3))
    bx = ui.back_rect()
    ui.touch(Gesture("tap", (bx[0] + bx[2]) // 2, (bx[1] + bx[3]) // 2), app)
    assert app.screen.handled == [("ESC",)]


def test_vertical_drag_scrolls_not_selects():
    ui, app = LandscapeUI(), fake_app(screen=FakeList(count=50))
    ui.render(app, ())
    ui.touch(Gesture("drag", ui.size // 2, ui.top + 5, 0, -ui.row * 2), app)
    assert ui.top_row == 2
    assert app.screen.handled == []


def test_tap_below_last_entry_selects_nothing():
    # A tap in the list band but past the last drawn row must not act on a phantom index
    # (authorization-target-mismatch: acting on an entry that was never drawn).
    ui, app = LandscapeUI(), fake_app(screen=FakeList(count=3))
    ui.render(app, ())                              # 3 rows drawn; _row_total == 3
    x0, y0, x1, y1 = ui.row_rect(4)                 # the 5th slot — empty, below the list
    ui.touch(Gesture("tap", (x0 + x1) // 2, (y0 + y1) // 2), app)
    assert app.screen.handled == []


def test_screen_touch_gets_first_refusal():
    ui, app = LandscapeUI(), fake_app(screen=FakeBespokeTouch())   # .touch returns True
    ui.touch(Gesture("tap", 10, 10), app)
    assert app.screen.touch_calls == 1 and app.screen.handled == []


def test_tap_in_note_band_of_overflowing_list_selects_nothing():
    # A note band shortens the drawn list; a tap in that band sits below the last
    # drawn row but above the nominal list bottom — it must not select a hidden row.
    ui = LandscapeUI()
    c = ui.canvas()
    entries = [f"r{i}" for i in range(50)]
    ui.listing(c, entries, 0, note="a two-line note long enough to wrap and reserve a band below the list")
    y = ui._row_start + ui._rows_drawn * ui.row + 2      # just past the last drawn row
    assert y < ui.bottom                                 # still inside the nominal band
    assert ui.row_at(ui.size // 2, y) is None


def test_row_at_honors_non_default_draw_start():
    # Drawn from a pushed-down start (a header above the list): a tap in the header gap
    # is not row 0, and the first drawn row maps to entry 0.
    ui = LandscapeUI()
    start = ui.top + 50
    ui.rows(ui.canvas(), [f"r{i}" for i in range(20)], start=start)
    assert ui.row_at(ui.size // 2, ui.top + 5) is None
    assert ui.row_at(ui.size // 2, start + 2) == 0


def test_tap_after_leaving_a_list_screen_selects_nothing():
    # Render a list, then a list-less screen; the stale row geometry must not linger.
    ui = LandscapeUI()
    ui.render(fake_app(FakeList(count=50)), ())
    assert ui._rows_drawn > 0
    bespoke = FakeInterim()
    ui.render(fake_app(bespoke), ())
    assert ui._rows_drawn == 0
    x0, y0, x1, y1 = ui.row_rect(2)                      # where a row used to be
    ui.touch(Gesture("tap", (x0 + x1) // 2, (y0 + y1) // 2), fake_app(bespoke))
    assert bespoke.handled == []
