"""Task 5 — touch(gesture, app) dispatch: screen first-refusal, tap-to-act, BACK, drag-scroll."""

from quartermaster.ui import screens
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
