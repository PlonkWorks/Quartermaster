"""Phase 2c — native 640x480 layouts for the core bespoke screens (whisplay landscape UI).

Each screen gets a dedicated LandscapeUI method + an isinstance branch in render() (its own
last_path), faithful to the screen's landscape layout. Tap wiring is inherited from the generic
row/footer/back path (Hardware adds its own touch()). These tests use the real screen classes
(so render() routes by isinstance) with a light FakeApp that stubs only the data methods each
screen's landscape path reads.
"""

from quartermaster.alerts import recon as recon_mod
from quartermaster.ui import screens
from quartermaster.ui.landscape import LandscapeUI
from quartermaster.ui.recon_screens import Recon, ReconDetail
from quartermaster.ui.screens.dialogs import TextInput
from quartermaster.ui.screens.logs import Logs, LogDetail
from quartermaster.ui.screens.uploads import Keys, PhoneSetup, Uploads
from quartermaster.ui.screens.wardrive import Summary
from quartermaster.ui.sky_screens import AircraftDetail, AircraftList, Captures
from quartermaster.ui.whisplay import Gesture


class _HW:
    battery = None
    adapters = []

    def addresses(self):
        return []


class _Gps:
    def snapshot(self):
        return {"valid": True, "satellites": 7}


class _Cfg:
    def __init__(self, data=None):
        self._data = data or {}

    def get(self, key, default=None):
        return self._data.get(key, default)


class _Recon:
    CATEGORIES = recon_mod.CATEGORIES

    def __init__(self, devices=(), summary=None):
        self.unseen_alerts = 0
        self.errors = {}
        self._devices = list(devices)
        self._summary = summary or {"flagged": 1, "strong": 0, "wifi": 2, "ble": 3}

    def display_min(self):
        return recon_mod.LOW

    def alert_min(self):
        return recon_mod.LOW

    def summary(self):
        return self._summary

    def device_list(self, show_all, sort):
        return self._devices

    def clock(self):
        return 0.0

    def elapsed(self):
        return 0.0


class _Uploader:
    def __init__(self, marks=None):
        self._marks = marks or {}

    def marks(self, name, accounts):
        return dict(self._marks)

    def clock(self):
        return 0.0


class FakeApp:
    """A stand-in exposing only the data methods a screen's landscape path touches."""

    square = None
    landscape = None

    def __init__(self, screen, **kw):
        self.screen = screen
        self.hw = _HW()
        self.pushed = []
        self.popped = 0
        self._log_files = kw.get("log_files", [])
        self.uploader = _Uploader(kw.get("marks"))
        self._accounts = kw.get("accounts", {})
        self._sky_viewer = kw.get("sky_viewer")
        self._upload_status = kw.get("upload_status")
        self.recon = kw.get("recon")
        self.recon_running = kw.get("recon_running", False)
        self.cfg = kw.get("cfg") or _Cfg()
        self.gps = kw.get("gps") or _Gps()
        self.drive = kw.get("drive")
        self.tests = {}

    def log_files(self):
        return self._log_files

    def accounts(self):
        return self._accounts

    def upload_status(self):
        return self._upload_status or {"next_try": 0, "current": None, "auto": True, "services": {}}

    def push(self, screen):
        self.pushed.append(screen)

    def pop(self):
        self.popped += 1

    def sky_open(self):
        return self._sky_viewer

    def sky_close(self):
        pass

    def toast(self, *a, **k):
        pass


def tap_row(ui, app, visible_i):
    x0, y0, x1, y1 = ui.row_rect(visible_i)
    ui.touch(Gesture("tap", (x0 + x1) // 2, (y0 + y1) // 2), app)


def tap_listed_row(ui, app, visible_i):
    """Tap the i-th row where rows() actually drew it (lists that start below a header band)."""
    y = ui._row_start + visible_i * ui.row + ui.row // 2
    ui.touch(Gesture("tap", ui.size // 2, y), app)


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


# --------------------------------------------------------------------------- #
# Task A4: AircraftList
# --------------------------------------------------------------------------- #

class _Plane:
    def __init__(self, hexid, name, altitude=35000, gs=450.0, last=0.0):
        self.hex = hexid
        self.name = name
        self.altitude = altitude
        self.gs = gs
        self.last = last
        self.flight = name


class _SkyViewer:
    note = ""
    capture = None

    def __init__(self, planes):
        self._planes = planes

    def status(self):
        return {"capture": None, "listening": True, "detail": "", "raw": True}

    def planes(self, order, here):
        return self._planes

    def here(self):
        return None

    def mono(self):
        return 100.0


def build_aircraft(planes):
    viewer = _SkyViewer(planes)
    app = FakeApp(None, sky_viewer=viewer)
    app.screen = AircraftList(app)           # __init__ calls app.sky_open()
    ui = LandscapeUI()
    app.landscape = ui                       # a screen's touch() hit-tests via app.landscape
    return app, ui


def two_planes():
    return [(_Plane("abc123", "UAL1"), 12.0, 90.0), (_Plane("def456", "DAL2"), 3.4, 270.0)]


def test_aircraft_renders_native_list_path():
    app, ui = build_aircraft(two_planes())
    ui.render(app)
    assert ui.last_path == "aircraft"


def test_aircraft_empty_shows_empty_state_not_crash():
    app, ui = build_aircraft([])
    ui.render(app)
    assert ui.last_path == "aircraft"


def test_aircraft_tap_row_opens_that_aircraft():
    app, ui = build_aircraft(two_planes())
    ui.render(app)
    tap_row(ui, app, 1)
    assert app.screen.index == 1
    assert len(app.pushed) == 1
    assert isinstance(app.pushed[0], AircraftDetail)
    assert app.pushed[0].code == "def456"


# --------------------------------------------------------------------------- #
# Task A5: Summary (wardrive end card — read-only k/v)
# --------------------------------------------------------------------------- #

def build_summary(**over):
    status = {"log": "", "failed": "", "wifi": 3, "ble": 5, "bands": {"2.4": 2, "5": 1, "6": 0},
              "rows": 10, "local_rows": 0, "elapsed": 120, "files": 1}
    status.update(over)
    return FakeApp(Summary(status)), LandscapeUI()


def test_summary_renders_native_card_path():
    app, ui = build_summary()
    ui.render(app)
    assert ui.last_path == "summary"


def test_summary_failed_drive_shows_card_not_crash():
    app, ui = build_summary(failed="No GPS device found")
    ui.render(app)
    assert ui.last_path == "summary"


def test_summary_draws_no_tappable_rows():
    app, ui = build_summary()
    ui.render(app)
    # A read-only card records no list geometry, so a body tap hits nothing.
    assert ui.row_at(ui.size // 2, (ui.top + ui.bottom) // 2) is None


# --------------------------------------------------------------------------- #
# Task A6: Recon (config card before start; device list while running)
# --------------------------------------------------------------------------- #

def mk_device(address, name, transport="wifi", rssi=-55):
    return {"transport": transport, "address": address, "name": name, "rssi": rssi, "last_seen": 0.0}


def build_recon(*, running=False, devices=()):
    recon = _Recon(devices=devices)
    app = FakeApp(Recon(), recon=recon, recon_running=running)
    ui = LandscapeUI()
    app.landscape = ui
    return app, ui


def test_recon_ready_card_path():
    app, ui = build_recon(running=False)
    ui.render(app)
    assert ui.last_path == "recon"


def test_recon_live_list_path():
    app, ui = build_recon(running=True, devices=[mk_device("aa:bb", "AP-one"), mk_device("cc:dd", "AP-two")])
    ui.render(app)
    assert ui.last_path == "recon"


def test_recon_live_no_devices_not_crash():
    app, ui = build_recon(running=True, devices=[])
    ui.render(app)
    assert ui.last_path == "recon"


def test_recon_tap_device_opens_detail():
    devices = [mk_device("aa:bb", "AP-one"), mk_device("cc:dd", "AP-two")]
    app, ui = build_recon(running=True, devices=devices)
    ui.render(app)
    tap_listed_row(ui, app, 1)
    assert app.screen.index == 1
    assert app.screen.chosen == ("wifi", "cc:dd")
    assert len(app.pushed) == 1 and isinstance(app.pushed[0], ReconDetail)


def test_recon_ready_card_not_tappable():
    app, ui = build_recon(running=False)
    ui.render(app)
    assert ui.row_at(ui.size // 2, (ui.top + ui.bottom) // 2) is None


# --------------------------------------------------------------------------- #
# Task A7: DriveAlerts
# --------------------------------------------------------------------------- #

class _Watch:
    def __init__(self, alerts):
        self._alerts = alerts

    def alert_list(self):
        return self._alerts

    def quiet_left(self):
        return 0


class _Drive:
    def __init__(self, alerts):
        self.watch = _Watch(alerts)


def mk_alert(address, *, category="flock", rssi=-50, flood=False):
    return {"time": 0.0, "category": category, "confidence": recon_mod.STRONG, "count": 1,
            "rssi": rssi, "flood": flood, "address": address}


def build_drivealerts(alerts=None):
    from quartermaster.ui.recon_screens import DriveAlerts
    app = FakeApp(DriveAlerts(), drive=_Drive(alerts) if alerts is not None else None)
    ui = LandscapeUI()
    app.landscape = ui
    return app, ui


def test_drivealerts_renders_native_list_path():
    app, ui = build_drivealerts([mk_alert("aa:bb"), mk_alert("cc:dd")])
    ui.render(app)
    assert ui.last_path == "drivealerts"


def test_drivealerts_empty_shows_empty_state():
    app, ui = build_drivealerts([])
    ui.render(app)
    assert ui.last_path == "drivealerts"


def test_drivealerts_no_drive_not_crash():
    app, ui = build_drivealerts(None)
    ui.render(app)
    assert ui.last_path == "drivealerts"


def test_drivealerts_tap_row_opens_detail():
    from quartermaster.ui.recon_screens import DriveAlertDetail
    alerts = [mk_alert("aa:bb"), mk_alert("cc:dd")]
    app, ui = build_drivealerts(alerts)
    ui.render(app)
    tap_listed_row(ui, app, 1)
    assert app.screen.index == 1
    assert app.screen.chosen is alerts[1]
    assert len(app.pushed) == 1 and isinstance(app.pushed[0], DriveAlertDetail)


# --------------------------------------------------------------------------- #
# Task A8: Uploads (read-only per-service cards)
# --------------------------------------------------------------------------- #

def upload_status_full(**over):
    from quartermaster.online import uploads as uploads_mod
    services = {s: {"name": s.title(), "configured": True, "blocked": False, "last_state": "",
                    "sent": 1, "waiting": 0, "refused": 0, "last": "OK"} for s in uploads_mod.SERVICES}
    status = {"current": None, "queue_error": False, "keys": True, "files": True,
              "waiting": 0, "next_try": 0, "auto": True, "services": services}
    status.update(over)
    return status


def build_uploads(**over):
    app = FakeApp(Uploads(), upload_status=upload_status_full(**over))
    return app, LandscapeUI()


def test_uploads_renders_native_card_path():
    app, ui = build_uploads()
    ui.render(app)
    assert ui.last_path == "uploads"


def test_uploads_no_keys_still_renders():
    app, ui = build_uploads(keys=False)
    ui.render(app)
    assert ui.last_path == "uploads"


def test_uploads_draws_no_tappable_rows():
    app, ui = build_uploads()
    ui.render(app)
    assert ui.row_at(ui.size // 2, (ui.top + ui.bottom) // 2) is None


# --------------------------------------------------------------------------- #
# Task A9: Hardware (D1 — tap a card to act). Real App (cards(app) is data-heavy).
# --------------------------------------------------------------------------- #

def build_hardware(tmp_path, **settings):
    from tests.test_ui import make_app
    from quartermaster.ui.screens.hardware import Hardware
    app = make_app(tmp_path, **settings)
    app.push(Hardware())
    ui = LandscapeUI()
    app.landscape = ui
    return app, ui


def test_hardware_renders_native_card_path(tmp_path):
    app, ui = build_hardware(tmp_path)
    ui.render(app)
    assert ui.last_path == "hardware"


def test_hardware_tap_non_radio_card_selects_it(tmp_path):
    app, ui = build_hardware(tmp_path)
    ui.render(app)
    cards = app.screen.cards(app)
    i = next(k for k, card in enumerate(cards) if not card.get("radio") and not card.get("switch_cap"))
    screen = app.screen
    tap_listed_row(ui, app, i)
    assert app.screen is screen          # no navigation off Hardware
    assert screen.top == i               # but the card is now selected (band shows its detail)


def test_hardware_tap_radio_card_invokes_choose_radio(tmp_path, monkeypatch):
    # D1 wiring: tapping a radio card selects it and routes to choose_radio with that radio.
    # (choose_radio's own outcome — picker vs. toast — depends on a radio_id the fake lacks.)
    app, ui = build_hardware(tmp_path)
    ui.render(app)
    cards = app.screen.cards(app)
    radios = [k for k, card in enumerate(cards) if card.get("radio")]
    if not radios:
        import pytest
        pytest.skip("fake hardware exposes no assignable radio")
    called = []
    from quartermaster.ui.screens import radio_assignments
    monkeypatch.setattr(radio_assignments, "choose_radio", lambda a, r: called.append(r))
    tap_listed_row(ui, app, radios[0])
    assert app.screen.top == radios[0]
    assert len(called) == 1 and called[0] is cards[radios[0]]["radio"]


# --------------------------------------------------------------------------- #
# Task B1: PhoneSetup (QR / PIN page)
# --------------------------------------------------------------------------- #

class _SetupServer:
    port = 8080
    pin = "135790"
    locked = False
    saves = 0
    visits = 0

    def start(self):
        return self

    def stop(self):
        pass


def build_phonesetup(on_network=False):
    app = FakeApp(None)
    if on_network:
        app.hw.addresses = lambda: ["192.168.1.5"]
        app.setup_server = lambda: _SetupServer()
    app.screen = PhoneSetup(app)        # __init__ calls check() -> app.hw.addresses()/setup_server()
    ui = LandscapeUI()
    app.landscape = ui
    return app, ui


def test_phonesetup_no_network_shows_empty_state():
    app, ui = build_phonesetup(on_network=False)
    ui.render(app)
    assert ui.last_path == "phonesetup"
    assert app.screen.server is None


def test_phonesetup_on_network_renders_qr_and_pin():
    app, ui = build_phonesetup(on_network=True)
    ui.render(app)
    assert ui.last_path == "phonesetup"
    assert app.screen.server is not None
    # The QR link was computed for the running server (PIN embedded).
    assert app.screen.code[0] == "http://192.168.1.5:8080/#135790"


# --------------------------------------------------------------------------- #
# Task B2: Updates / About / SystemClock (read-only info cards, real App)
# --------------------------------------------------------------------------- #

def _push_render(tmp_path, screen):
    from tests.test_ui import make_app
    app = make_app(tmp_path)
    app.push(screen)
    ui = LandscapeUI()
    app.landscape = ui
    ui.render(app)
    return app, ui


def test_updates_renders_native_card_path(tmp_path):
    from quartermaster.ui.screens.about import Updates
    app, ui = _push_render(tmp_path, Updates())
    assert ui.last_path == "updates"


def test_about_renders_native_card_path(tmp_path):
    from quartermaster.ui.screens.about import About
    app, ui = _push_render(tmp_path, About())
    assert ui.last_path == "about"


def test_systemclock_renders_native_card_path(tmp_path):
    from quartermaster.ui.screens.system_clock import SystemClock
    app, ui = _push_render(tmp_path, SystemClock())
    assert ui.last_path == "systemclock"


def test_b2_cards_draw_no_tappable_rows(tmp_path):
    from quartermaster.ui.screens.about import About
    app, ui = _push_render(tmp_path, About())
    assert ui.row_at(ui.size // 2, (ui.top + ui.bottom) // 2) is None


# --------------------------------------------------------------------------- #
# Task C1: Wardrive (D2 — prominent STOP + restored banners)
# --------------------------------------------------------------------------- #

def build_wardrive(tmp_path):
    """A real running wardrive (press W from Home) + a LandscapeUI. A real drive gives a full
    status() and working notices()/warning(), which a hand fake cannot cheaply reproduce."""
    from tests.test_ui import make_app, press
    from quartermaster.ui.screens.wardrive import Wardrive
    app = make_app(tmp_path)
    press(app, "W")                          # start a real wardrive; app.screen -> Wardrive
    assert isinstance(app.screen, Wardrive)
    ui = LandscapeUI()
    app.landscape = ui
    return app, ui


def test_wardrive_path_and_counters(tmp_path):
    app, ui = build_wardrive(tmp_path)
    ui.render(app)
    assert ui.last_path == "wardrive"


def test_wardrive_waiting_for_fix_branch(tmp_path):
    app, ui = build_wardrive(tmp_path)
    real = app.drive.status()
    app.drive.status = lambda: dict(real, waiting_for_fix=True)   # flip one key; keep the rest
    ui.render(app)                                                # "Waiting for GPS fix", no crash
    assert ui.last_path == "wardrive"


def test_wardrive_stop_is_the_footer_ok_button(tmp_path):
    # D2: Stop needs no bespoke button — the chrome draws "OK Stop + save" and FOOTER_KEYS maps
    # OK -> ENTER -> Wardrive.handle -> ask_stop_wardrive.
    app, ui = build_wardrive(tmp_path)
    ui.render(app)
    called = []
    app.ask_stop_wardrive = lambda: called.append(True)
    ok = next(rect for key, rect in ui._footer_buttons if key == "OK")
    x0, y0, x1, y1 = ok
    ui.touch(Gesture("tap", (x0 + x1) // 2, (y0 + y1) // 2), app)
    assert called == [True]


def test_wardrive_banner_is_drawn_and_reserves_space(tmp_path, monkeypatch):
    app, ui = build_wardrive(tmp_path)
    from quartermaster.ui import recon_screens
    monkeypatch.setattr(recon_screens, "drive_alert",
                        lambda a: {"alert": {"category": None, "label": "Device X"}})
    ui.render(app, banners=("drive",))
    assert ui.last_path == "wardrive"
    assert ui.last_banner_box is not None                        # the banner strip was reserved + drawn


def test_wardrive_tab_footer_button_cycles_the_live_filter(tmp_path):
    # Review finding: the "Tab" footer hint was inert on touch (FOOTER_KEYS lacked it), so the
    # All/Wi-Fi/BT live filter (and Logs type-filter, AircraftList order) was unreachable by touch.
    app, ui = build_wardrive(tmp_path)
    ui.render(app)
    before = app.screen.filter
    tab = next(rect for key, rect in ui._footer_buttons if key == "Tab")
    ui.touch(Gesture("tap", (tab[0] + tab[2]) // 2, (tab[1] + tab[3]) // 2), app)
    assert app.screen.filter != before        # "Tab" reached Wardrive.handle -> NEXT filter


def test_restored_toast_banner_is_drawn_on_other_screens(tmp_path, drawn):
    # D2: the landscape UI used to drop toasts/banners entirely; notice_strip restores them.
    import time as _time
    from tests.test_ui import make_app
    from quartermaster.ui.gfx import AMBER
    app = make_app(tmp_path)                 # app.screen is Home
    ui = LandscapeUI()
    app.landscape = ui
    app.toast_text, app.toast_color, app.toast_until = "Key saved", AMBER, _time.monotonic() + 10
    ui.render(app)
    assert ui.last_path != "wardrive"
    assert any("Key saved" in text for text in drawn)


# --------------------------------------------------------------------------- #
# Task C2: FoxHunt signal meter (the shared fox_meter template)
# --------------------------------------------------------------------------- #

class _Fox:
    """A fox-hunt engine just real enough to render the faithful composite: snapshot() plus the
    radios() the trace footer counts."""
    def __init__(self, reading):
        self._r = reading

    def snapshot(self):
        return self._r

    def radios(self):
        return [("wlan1", "monitor", 2.0, None)]


def fox_reading(**kw):
    base = dict(state="live", level=3, smoothed=-55, trend=1, peak=-40,
                history=[(0.0, -62), (1.0, -58), (2.0, -55)], now=3.0, within=0.5,
                steps=[-90, -82, -74, -66, -58, -50, -42], sources=[], moves=0, notes=(),
                hot_spot=None, peak_fix=None, age=0, searching=False, lookalikes=0, trim=0.0)
    base.update(kw)
    return base


def capture_texts(ui, app):
    """Render, recording every string drawn via Canvas.text / text_center, to assert faithful content."""
    import quartermaster.ui.gfx as gfx
    seen, o_t, o_tc = [], gfx.Canvas.text, gfx.Canvas.text_center

    def t(self, xy, text, *a, **k):
        seen.append(str(text))
        return o_t(self, xy, text, *a, **k)

    def tc(self, x, y, text, *a, **k):
        seen.append(str(text))
        return o_tc(self, x, y, text, *a, **k)

    gfx.Canvas.text, gfx.Canvas.text_center = t, tc
    try:
        ui.render(app)
    finally:
        gfx.Canvas.text, gfx.Canvas.text_center = o_t, o_tc
    return seen


def build_foxhunt(tmp_path, reading=None):
    from tests.test_ui import make_app
    from quartermaster.ui.fox_screen import FoxHunt
    app = make_app(tmp_path)
    target = {"transport": "wifi", "address": "aa:bb:cc:dd:ee:ff", "name": "Target AP",
              "vendor": None, "category": None, "label": None, "channel": 6, "frequency": None}
    app.fox = _Fox(reading) if reading is not None else None   # None => hunt ended => "Device lost"
    ui = LandscapeUI()
    app.landscape = ui
    app.push(FoxHunt(target))
    return app, ui


def test_foxhunt_path_and_reading(tmp_path):
    app, ui = build_foxhunt(tmp_path, reading=fox_reading(smoothed=-55))
    ui.render(app)
    assert ui.last_path == "fox_hunt"


def test_foxhunt_is_faithful_composite_not_meter(tmp_path):
    # Spec §2: FoxHunt is a faithful 2x of the Cardputer render (heat word + 7-segment heat scale +
    # gauge), NOT the simplified signal meter. The scale draws all seven LEVEL_NAMES every frame and
    # the gauge draws a "%" readout; the meter draws neither. Pins the faithful layout.
    app, ui = build_foxhunt(tmp_path, reading=fox_reading(level=6, smoothed=-17, within=0.9))
    texts = capture_texts(ui, app)
    assert "HOLY MOLY!" in texts and "VERY COLD" in texts and "WARMER" in texts   # the heat scale
    assert any(s.endswith("%") for s in texts)                                     # the gauge readout
    assert ui.last_path == "fox_hunt"


def test_foxhunt_fills_the_panel_no_blank_band(tmp_path):
    # Aaron 2027-01-01: FoxHunt is re-laid to fill the 640x480 panel, not pinned as a strict 2x that
    # left a ~130px blank band. Its sections must reach down near the footer (440). Guards the fill.
    ui = LandscapeUI()
    assert ui._FOX_TRACE[3] >= 420                     # the trace (bottom section) reaches the footer
    assert ui.bottom - ui._FOX_BOTTOM <= 12            # content stops just under the footer line


def test_foxhunt_lost_device_branch(tmp_path):
    app, ui = build_foxhunt(tmp_path, reading=None)   # app.fox is None -> "Device lost" empty_state
    ui.render(app)
    assert ui.last_path == "fox_hunt"


def test_foxhunt_map_verb_opens_foxmap(tmp_path):
    from quartermaster.ui.fox_screen import FoxMap
    app, ui = build_foxhunt(tmp_path, reading=fox_reading())
    ui.render(app)
    btn = next(rect for key, rect in ui._footer_buttons if key == "M")
    ui.touch(Gesture("tap", (btn[0] + btn[2]) // 2, (btn[1] + btn[3]) // 2), app)
    assert isinstance(app.screen, FoxMap)           # M reached FoxHunt.handle -> opened FoxMap


# --------------------------------------------------------------------------- #
# Task C3: recon Finder signal meter (reuses fox_meter)
# --------------------------------------------------------------------------- #

class _FinderRecon:
    """A recon session just real enough for Finder: device() and clock()."""
    def __init__(self, device):
        self._d = device

    def device(self, transport, address):
        return self._d

    def clock(self):
        return 100.0


def mk_finder_device(rssi=-55, last_seen=100.0, **kw):
    base = dict(rssi=rssi, last_seen=last_seen, rssi_history=[(72.0, -62), (88.0, -58), (99.0, -55)],
                beacon=None, category=None, name="Beacon", transport="ble", address="aa:bb:cc",
                vendor=None, label=None)
    base.update(kw)
    return base


def build_finder(tmp_path, device):
    from tests.test_ui import make_app
    from quartermaster.ui.recon_screens import Finder
    app = make_app(tmp_path)
    app.recon = _FinderRecon(device)
    ui = LandscapeUI()
    app.landscape = ui
    app.push(Finder("ble", "aa:bb:cc"))
    return app, ui


def test_finder_path_and_reading(tmp_path):
    app, ui = build_finder(tmp_path, device=mk_finder_device(rssi=-55))
    ui.render(app)
    assert ui.last_path == "finder"


def test_finder_lost_device_branch(tmp_path):
    app, ui = build_finder(tmp_path, device=None)   # app.recon.device -> None -> "Device lost"
    ui.render(app)
    assert ui.last_path == "finder"


def test_finder_waiting_branch_when_signal_is_stale(tmp_path):
    # last_seen far in the past => reading() returns rssi None => the waiting/stale meter, no crash.
    app, ui = build_finder(tmp_path, device=mk_finder_device(rssi=None, last_seen=0.0))
    ui.render(app)
    assert ui.last_path == "finder"


# --------------------------------------------------------------------------- #
# Task C4: FoxMap (heat-trail map + side panel)
# --------------------------------------------------------------------------- #

def fox_map_reading(**kw):
    base = dict(state="live", level=3, smoothed=-50,
                trail=[(40.0, -75.0, -60), (40.0001, -75.0001, -52), (40.0002, -75.0002, -46)],
                hot_spot=(40.0002, -75.0002, -46), steps=[-85, -75, -65, -55, -45, -35], now=3.0)
    base.update(kw)
    return base


def build_foxmap(tmp_path, reading=None, fix=(40.0, -75.0)):
    from tests.test_ui import make_app
    from quartermaster.ui.fox_screen import FoxMap
    app = make_app(tmp_path)
    app.fox = _Fox(reading) if reading is not None else None
    if fix is None:
        app.gps.snapshot = lambda: {"valid": False}
    else:
        app.gps.snapshot = lambda: {"valid": True, "latitude": fix[0], "longitude": fix[1]}
    ui = LandscapeUI()
    app.landscape = ui
    app.push(FoxMap({"transport": "wifi", "address": "aa:bb", "name": "Target AP"}))
    return app, ui


def test_foxmap_path_and_trail(tmp_path):
    app, ui = build_foxmap(tmp_path, reading=fox_map_reading())
    ui.render(app)
    assert ui.last_path == "fox_map"


def test_foxmap_no_position_branch(tmp_path):
    # Empty trail and no GPS fix => the "Waiting for a GPS fix" branch, no crash.
    app, ui = build_foxmap(tmp_path, reading=fox_map_reading(trail=[], hot_spot=None), fix=None)
    ui.render(app)
    assert ui.last_path == "fox_map"


# --------------------------------------------------------------------------- #
# Task C5: AircraftRoute (map + positions list, side by side)
# --------------------------------------------------------------------------- #

class _RoutePlane:
    name = "UAL123"
    track = 90.0
    gs = 450.0
    lat = 40.0
    lon = -75.0


class _RouteViewer:
    def __init__(self, parts, seen):
        self._parts, self._seen = parts, seen

    def find(self, code):
        return self._seen

    def here(self):
        return None                       # no receiver GPS => simplest path (no kilometers())

    def parts(self, code):
        return self._parts

    def mono(self):
        return 100.0

    def track(self, code):
        return [p for part in self._parts for p in part]


def build_route(points=True, n=2):
    from quartermaster.ui.sky_screens import AircraftRoute
    part = [(90.0 + i, 40.0 + i * 1e-4, -75.0 - i * 1e-4, 35000 + i) for i in range(n)]
    parts = [part] if points else []
    viewer = _RouteViewer(parts, _RoutePlane() if points else None)
    app = FakeApp(AircraftRoute(viewer, "abc123"))
    ui = LandscapeUI()
    app.landscape = ui
    return app, ui


def test_route_path_with_positions(tmp_path):
    app, ui = build_route(points=True)
    ui.render(app)
    assert ui.last_path == "route"


def test_route_no_position_branch(tmp_path):
    app, ui = build_route(points=False)
    ui.render(app)                        # "No position heard yet.", no crash
    assert ui.last_path == "route"


def test_route_draws_positions_list_beside_map(tmp_path, drawn):
    # Faithful to aircraft-route.png: positions list is drawn alongside the map, not a mode switch.
    app, ui = build_route(points=True)
    ui.render(app)
    assert any("newest first" in text for text in drawn)


def test_route_positions_list_drag_scrolls(tmp_path):
    # Review finding #3: "F/X Points" has no touch equivalent; a vertical drag must scroll the list.
    app, ui = build_route(points=True, n=40)
    ui.render(app)
    assert app.screen.top == 0
    ui.touch(Gesture("drag", ui.size * 3 // 4, ui.top + 200, 0, -ui.row * 6), app)   # finger up -> older
    scrolled = app.screen.top
    assert scrolled > 0
    ui.render(app)
    ui.touch(Gesture("drag", ui.size * 3 // 4, ui.top + 200, 0, ui.row * 6), app)     # finger down -> newer
    assert app.screen.top < scrolled


def test_route_drag_clamps_at_top(tmp_path):
    app, ui = build_route(points=True, n=40)
    ui.render(app)
    ui.touch(Gesture("drag", ui.size * 3 // 4, ui.top + 200, 0, ui.row * 20), app)    # drag down at top
    assert app.screen.top == 0                                                         # never negative
