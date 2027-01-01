"""Task 3 — the shared landscape list widgets (rows / listing / paragraph / empty_state) + scroll."""

from quartermaster.ui.gfx import Canvas
from quartermaster.ui.landscape import LandscapeUI


def capture_rows(ui, entries, via="rows", note=""):
    """Drive the widget and return the entries it actually drew (the visible slice)."""
    c = Canvas((ui.size, ui.height))
    if via == "listing":
        return ui.listing(c, entries, 0, note=note)
    return ui.rows(c, entries)


def test_rows_draws_only_the_visible_slice():
    ui = LandscapeUI()
    drawn = capture_rows(ui, entries=[f"row {i}" for i in range(50)])
    assert len(drawn) == ui.visible_count()


def test_scroll_by_advances_whole_rows_and_clamps():
    # Standard touch model: finger-up (dy<0) reveals later rows (top_row grows).
    ui = LandscapeUI()
    count = 50
    ui.scroll_by(-ui.row * 3, count)          # drag up 3 rows
    assert ui.top_row == 3
    ui.scroll_by(-ui.row * 999, count)        # overscroll down
    assert ui.top_row == count - ui.visible_count()
    ui.scroll_by(ui.row * 999, count)         # overscroll up
    assert ui.top_row == 0


def test_row_at_after_scroll_resolves_absolute_index():
    ui = LandscapeUI()
    ui.scroll_by(-ui.row * 5, 50)
    y = ui.top + 2
    assert ui.row_at(ui.size // 2, y) == 5


def test_sub_row_drag_samples_accumulate_into_a_scroll():
    # Real evdev deltas are a few px per sample, far less than a row. They must accumulate and
    # carry the remainder, or the list never scrolls on glass ((-dy)//row floors to 0 every sample).
    ui = LandscapeUI()
    for _ in range(7):
        ui.scroll_by(-5, 40)          # 7 * 5 = 35 px, just past one 30 px row
    assert ui.top_row == 1
    ui.scroll_by(-5, 40)              # 5 px more: remainder 10 px, no new whole row yet
    assert ui.top_row == 1


def test_a_single_sub_row_sample_does_not_scroll():
    ui = LandscapeUI()
    ui.scroll_by(-10, 40)             # 10 px < one 30 px row
    assert ui.top_row == 0


def test_listing_reserves_a_band_for_the_note():
    ui = LandscapeUI()
    drawn = capture_rows(ui, entries=[f"r{i}" for i in range(50)], via="listing", note="about the selected one")
    assert len(drawn) < ui.visible_count()     # the note band stole height from the list


def test_empty_state_draws_title_and_detail_no_crash():
    ui = LandscapeUI()
    ui.empty_state(Canvas((ui.size, ui.height)), "Nothing yet", "It shows up here once there is some.")
