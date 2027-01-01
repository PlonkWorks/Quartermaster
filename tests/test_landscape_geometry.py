"""Task 1 — shared row geometry for the whisplay LandscapeUI (pure arithmetic)."""

from quartermaster.ui.landscape import LandscapeUI


def test_visible_count_fills_panel():
    ui = LandscapeUI()
    assert ui.visible_count() == (ui.bottom - ui.top) // ui.row


def test_row_rect_is_full_width_and_stacks_by_row_height():
    ui = LandscapeUI()
    x0, y0, x1, y1 = ui.row_rect(0)
    assert (x0, y0) == (ui.edge, ui.top)
    assert x1 == ui.size - ui.edge
    assert ui.row_rect(1)[1] - y0 == ui.row


def test_row_at_maps_point_to_entry_with_scroll():
    ui = LandscapeUI()
    ui.top_row = 3                       # scrolled down 3 entries
    y = ui.top + ui.row + 2              # second visible row
    assert ui.row_at(ui.size // 2, y) == 4


def test_row_at_returns_none_off_the_list():
    ui = LandscapeUI()
    assert ui.row_at(ui.size // 2, ui.top - 5) is None      # above the list
    assert ui.row_at(ui.size // 2, ui.bottom + 5) is None   # below the list
    assert ui.row_at(ui.size - 1, ui.top + 2) is None       # scrollbar gutter
