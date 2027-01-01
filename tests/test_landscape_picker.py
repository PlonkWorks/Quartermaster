"""Phase 2b — Picker modal touch on the landscape (whisplay) UI.

A Picker is a full-screen option list. Rendered through the shared rows() widget, it needs
no new touch code: the generic row-tap path (set index, send ENTER) and drag-scroll already
drive it, and Picker.handle(ENTER) pops then calls on_select(options[index][0]).
"""

from quartermaster.ui import screens
from quartermaster.ui.landscape import LandscapeUI
from quartermaster.ui.whisplay import Gesture


class _HW:
    battery = None


class PickerApp:
    def __init__(self, screen):
        self.screen = screen
        self.hw = _HW()
        self.popped = 0

    def pop(self):
        self.popped += 1


def build(chosen, n=4, current=None):
    options = [(f"v{i}", f"Option {i}", f"d{i}") for i in range(n)]
    return screens.Picker("Choose one", options, current=current, on_select=lambda v: chosen.append(v))


def tap_visible_row(ui, app, visible_i):
    x0, y0, x1, y1 = ui.row_rect(visible_i)
    ui.touch(Gesture("tap", (x0 + x1) // 2, (y0 + y1) // 2), app)


def test_picker_takes_the_picker_render_path():
    ui = LandscapeUI()
    ui.render(PickerApp(build([])))
    assert ui.last_path == "picker"


def test_tapping_an_option_fires_on_select_and_pops():
    ui, chosen = LandscapeUI(), []
    app = PickerApp(build(chosen))
    ui.render(app)
    tap_visible_row(ui, app, 2)          # the 3rd option
    assert chosen == ["v2"]
    assert app.popped == 1


def test_tapping_a_scrolled_option_selects_the_right_absolute_one():
    # After scrolling, a tap on a visible row must resolve to the correct absolute option —
    # proving the row_at -> options[index] mapping holds through top_row for a Picker too.
    ui, chosen = LandscapeUI(), []
    app = PickerApp(build(chosen, n=40))
    ui.render(app)
    ui.touch(Gesture("drag", ui.size // 2, ui.top + 5, 0, -ui.row * 3), app)   # reveal 3 later rows
    ui.render(app)                       # redraw at the new offset so rows() re-records geometry
    tap_visible_row(ui, app, 0)          # first visible row is now option 3
    assert chosen == ["v3"]
    assert app.popped == 1
