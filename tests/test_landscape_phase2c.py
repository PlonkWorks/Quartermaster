"""Phase 2c — native 640x480 layouts for the core bespoke screens (whisplay landscape UI).

Each screen gets a dedicated LandscapeUI method + an isinstance branch in render() (its own
last_path), faithful to the screen's landscape layout. Tap wiring is inherited from the generic
row/footer/back path (Hardware adds its own touch()). These tests use the real screen classes
(so render() routes by isinstance) with a light FakeApp that stubs only the data methods each
screen's landscape path reads.
"""

from quartermaster.ui import screens
from quartermaster.ui.landscape import LandscapeUI
from quartermaster.ui.screens.dialogs import TextInput
from quartermaster.ui.screens.logs import Logs, LogDetail
from quartermaster.ui.screens.uploads import Keys, PhoneSetup
from quartermaster.ui.sky_screens import Captures
from quartermaster.ui.whisplay import Gesture


class _HW:
    battery = None

    def addresses(self):
        return []


class _Uploader:
    def __init__(self, marks=None):
        self._marks = marks or {}

    def marks(self, name, accounts):
        return dict(self._marks)


class FakeApp:
    """A stand-in exposing only the data methods a screen's landscape path touches."""

    square = None

    def __init__(self, screen, **kw):
        self.screen = screen
        self.hw = _HW()
        self.pushed = []
        self.popped = 0
        self._log_files = kw.get("log_files", [])
        self.uploader = _Uploader(kw.get("marks"))
        self._accounts = kw.get("accounts", {})

    def log_files(self):
        return self._log_files

    def accounts(self):
        return self._accounts

    def upload_status(self):
        return {"next_try": 0, "current": None, "auto": True}

    def push(self, screen):
        self.pushed.append(screen)

    def pop(self):
        self.popped += 1


def tap_row(ui, app, visible_i):
    x0, y0, x1, y1 = ui.row_rect(visible_i)
    ui.touch(Gesture("tap", (x0 + x1) // 2, (y0 + y1) // 2), app)


# --------------------------------------------------------------------------- #
# Task A1: Logs (the Group-A template)
# --------------------------------------------------------------------------- #

def mk_log(epoch, *, active=False, size=1024, name=None, **flags):
    entry = {"epoch": epoch, "active": active, "size": size,
             "name": name or ("quartermaster_%08d-000000" % epoch),
             "path": name or ("/logs/q_%d" % epoch)}
    entry.update(flags)
    return entry


def build_logs(files):
    return FakeApp(Logs(), log_files=files), LandscapeUI()


def test_logs_renders_native_list_path():
    app, ui = build_logs([mk_log(1), mk_log(2)])
    ui.render(app)
    assert ui.last_path == "logs"


def test_logs_tap_row_opens_that_log():
    app, ui = build_logs([mk_log(1), mk_log(2)])
    ui.render(app)
    tap_row(ui, app, 1)
    assert app.screen.index == 1
    assert len(app.pushed) == 1 and isinstance(app.pushed[0], LogDetail)


def test_logs_empty_shows_empty_state_not_crash():
    app, ui = build_logs([])
    ui.render(app)
    assert ui.last_path == "logs"


# --------------------------------------------------------------------------- #
# Task A2: Keys
# --------------------------------------------------------------------------- #

def build_keys(accounts=None):
    return FakeApp(Keys(), accounts=accounts or {}), LandscapeUI()


def test_keys_renders_native_list_path():
    app, ui = build_keys()
    ui.render(app)
    assert ui.last_path == "keys"


def test_keys_tap_phone_row_opens_phone_setup():
    app, ui = build_keys()
    ui.render(app)
    tap_row(ui, app, 0)
    assert app.screen.index == 0
    assert len(app.pushed) == 1 and isinstance(app.pushed[0], PhoneSetup)


def test_keys_tap_field_row_opens_text_input():
    app, ui = build_keys()
    ui.render(app)
    tap_row(ui, app, 1)
    assert app.screen.index == 1
    assert len(app.pushed) == 1 and isinstance(app.pushed[0], TextInput)


# --------------------------------------------------------------------------- #
# Task A3: Captures
# --------------------------------------------------------------------------- #

class _FakeViewer:
    folder = "/aircraft"


def mk_capture(epoch, *, size=2048, track=True, frames=False):
    return {"epoch": epoch, "size": size, "track": track, "frames": frames, "stem": "cap%d" % epoch}


def build_captures():
    return FakeApp(Captures(_FakeViewer())), LandscapeUI()


def test_captures_renders_native_list_path(monkeypatch):
    from quartermaster.aircraft import skyview
    monkeypatch.setattr(skyview, "captures", lambda folder: [mk_capture(1), mk_capture(2)])
    app, ui = build_captures()
    ui.render(app)
    assert ui.last_path == "captures"


def test_captures_empty_shows_empty_state_not_crash(monkeypatch):
    from quartermaster.aircraft import skyview
    monkeypatch.setattr(skyview, "captures", lambda folder: [])
    app, ui = build_captures()
    ui.render(app)
    assert ui.last_path == "captures"
