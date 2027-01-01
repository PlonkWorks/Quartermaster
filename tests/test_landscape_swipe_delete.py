"""Task 10 — swipe-left-to-delete: the armed-stream handling in LandscapeUI.touch."""

from quartermaster.ui import screens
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


class FakeDeleteList(screens.Screen):
    title = "DEL"

    def __init__(self, count):
        self.index = 0
        self._entries = [f"item {i}" for i in range(count)]
        self.deleted = []
        self.deleted_values = []

    def hints(self, app):
        return [("D", "Delete")]

    def square(self, ui, c, app):
        ui.rows(c, self._entries, self.index)

    def delete_row(self, i, app):
        self.deleted.append(i)
        self.deleted_values.append(self._entries[i])
        return True


class FakeList(screens.Screen):
    title = "LIST"

    def __init__(self, count):
        self.index = 0
        self._entries = [f"item {i}" for i in range(count)]

    def hints(self, app):
        return [("Esc", "Back")]

    def square(self, ui, c, app):
        ui.rows(c, self._entries, self.index)


def test_swipe_commit_deletes_the_armed_row():
    ui, app = LandscapeUI(), fake_app(screen=FakeDeleteList(count=5))
    ui.render(app, ())
    r = ui.row_rect(2)
    cx, cy = (r[0] + r[2]) // 2, (r[1] + r[3]) // 2
    ui.touch(Gesture("long", cx, cy), app)
    ui.touch(Gesture("armed", cx - 40, cy, -40, 0), app)
    ui.touch(Gesture("armed_commit", cx - 90, cy, -90, 0), app)
    assert app.screen.deleted == [ui.top_row + 2]


def test_swipe_cancel_deletes_nothing():
    ui, app = LandscapeUI(), fake_app(screen=FakeDeleteList(count=5))
    ui.render(app, ())
    r = ui.row_rect(1)
    cx, cy = (r[0] + r[2]) // 2, (r[1] + r[3]) // 2
    ui.touch(Gesture("long", cx, cy), app)
    ui.touch(Gesture("armed_cancel", cx - 5, cy, -5, 0), app)
    assert app.screen.deleted == []


def test_non_delete_screen_ignores_the_armed_stream():
    ui, app = LandscapeUI(), fake_app(screen=FakeList(count=5))   # no delete_row
    ui.render(app, ())
    ui.touch(Gesture("armed_commit", 10, ui.top + 5, -90, 0), app)   # no crash, nothing happens
    assert getattr(app.screen, "deleted", []) == []


def test_long_press_does_not_arm_a_screen_without_delete_row():
    # A delete reveal that can never delete is a lie: only arm rows on screens that can delete.
    ui, app = LandscapeUI(), fake_app(screen=FakeList(count=5))   # no delete_row
    ui.render(app, ())
    r = ui.row_rect(2)
    cx, cy = (r[0] + r[2]) // 2, (r[1] + r[3]) // 2
    ui.touch(Gesture("long", cx, cy), app)
    assert ui._armed_row is None and ui._armed_entry is None


def test_swipe_commit_follows_the_armed_entry_when_the_list_reorders():
    """The armed row is bound to the entry the finger grabbed, not a raw index. If the list
    changes under the finger (e.g. a background refresh reorders it), commit still deletes the
    grabbed entry — never whatever now sits at the old index (the TOCTOU the review flagged)."""
    screen = FakeDeleteList(count=5)
    ui, app = LandscapeUI(), fake_app(screen)
    ui.render(app, ())
    r = ui.row_rect(2)
    cx, cy = (r[0] + r[2]) // 2, (r[1] + r[3]) // 2
    ui.touch(Gesture("long", cx, cy), app)              # arms "item 2"
    screen._entries.insert(0, "brand new")              # the list reorders: "item 2" is now at index 3
    ui.touch(Gesture("armed", cx - 40, cy, -40, 0), app)
    ui.touch(Gesture("armed_commit", cx - 90, cy, -90, 0), app)
    assert screen.deleted_values == ["item 2"]


def test_swipe_commit_is_refused_when_the_armed_entry_vanishes():
    screen = FakeDeleteList(count=5)
    ui, app = LandscapeUI(), fake_app(screen)
    ui.render(app, ())
    r = ui.row_rect(2)
    cx, cy = (r[0] + r[2]) // 2, (r[1] + r[3]) // 2
    ui.touch(Gesture("long", cx, cy), app)              # arms "item 2"
    screen._entries.remove("item 2")                    # the grabbed entry is gone before commit
    ui.touch(Gesture("armed_commit", cx - 90, cy, -90, 0), app)
    assert screen.deleted_values == []
