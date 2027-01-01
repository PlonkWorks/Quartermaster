"""Phase 2b — Confirm modal touch on the landscape (whisplay) UI.

Quartermaster modals are full-screen (square.py wipes the canvas then draws the dialog),
so the landscape port needs no overlay machinery: render() dispatches a confirm() that lays
every choice out as its own big button, and a tap on a button reuses Confirm.handle's exact
pop+fire semantics (set choice, send ENTER) instead of forking the action path.
"""

from quartermaster.ui import screens
from quartermaster.ui.landscape import LandscapeUI
from quartermaster.ui.whisplay import Gesture


class _HW:
    battery = None


class ConfirmApp:
    """Minimal app: a current screen, hw for the status bar, and pop() (Confirm.handle pops)."""

    def __init__(self, screen):
        self.screen = screen
        self.hw = _HW()
        self.popped = 0

    def pop(self):
        self.popped += 1


def build(fired, *, extra=False, danger=False, default=0):
    return screens.Confirm(
        "Stop the wardrive?", "The log so far is kept.", "Stop + save",
        lambda: fired.append("action"), danger=danger, default=default,
        extra=("Stop, don't save", lambda: fired.append("extra"), "The log is discarded.") if extra else None,
    )


def tap_button(ui, app, i):
    _, (x0, y0, x1, y1) = ui._confirm_buttons[i]
    ui.touch(Gesture("tap", (x0 + x1) // 2, (y0 + y1) // 2), app)


def test_confirm_takes_the_confirm_render_path():
    ui = LandscapeUI()
    ui.render(ConfirmApp(build([])))
    assert ui.last_path == "confirm"


def test_every_choice_is_its_own_button():
    # The wide panel lays all three choices out at once — no Cardputer collapse-to-one-cap.
    ui = LandscapeUI()
    ui.render(ConfirmApp(build([], extra=True)))
    assert [i for i, _ in ui._confirm_buttons] == [0, 1, 2]


def test_tapping_the_action_fires_the_callback_and_pops():
    ui, fired = LandscapeUI(), []
    app = ConfirmApp(build(fired))
    ui.render(app)
    tap_button(ui, app, 1)
    assert fired == ["action"]
    assert app.popped == 1


def test_tapping_cancel_pops_without_firing():
    ui, fired = LandscapeUI(), []
    app = ConfirmApp(build(fired))
    ui.render(app)
    tap_button(ui, app, 0)
    assert fired == []
    assert app.popped == 1


def test_confirm_is_a_centered_card_not_full_bleed():
    # A modal reads as a card floating over the UI, inset from every edge — not a screen takeover.
    ui = LandscapeUI()
    ui.render(ConfirmApp(build([], extra=True)))
    cx0, cy0, cx1, cy1 = ui._confirm_card
    assert cx0 > ui.edge and cx1 < ui.size - ui.edge      # inset left/right
    assert cy0 > ui.top and cy1 < ui.bottom               # inset top/bottom (inside the chrome)
    for _, (bx0, by0, bx1, by1) in ui._confirm_buttons:   # every button lives inside the card
        assert cx0 <= bx0 and bx1 <= cx1 and cy0 <= by0 and by1 <= cy1


def test_tapping_the_risky_extra_fires_extra_not_the_action():
    ui, fired = LandscapeUI(), []
    app = ConfirmApp(build(fired, extra=True))
    ui.render(app)
    tap_button(ui, app, 2)
    assert fired == ["extra"]
    assert app.popped == 1
