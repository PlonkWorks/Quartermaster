"""Task 10 — delete_row(i, app) on each of the ten swipe-to-delete screens.

Each performs the exact action its keyboard ``D`` path performs, without ``app.confirm`` —
the confirm dialog stays on the keyboard path for the other profiles. These tests assert
the action happened and that no dialog was pushed.
"""

import types

from quartermaster.ui import screens
from tests.test_ui import make_app


# ---- cfg-list screens, driven through a real App --------------------------

def test_ignore_list_delete_row_removes_without_a_dialog(tmp_path):
    app = make_app(tmp_path, ignore=["Home WiFi", "Cafe"])
    depth = len(app.stack)
    assert screens.IgnoreList().delete_row(0, app) is True
    assert app.cfg["ignore"] == ["Cafe"] and len(app.stack) == depth


def test_ignore_list_delete_row_out_of_range_is_false(tmp_path):
    app = make_app(tmp_path, ignore=["Only"])
    assert screens.IgnoreList().delete_row(5, app) is False
    assert app.cfg["ignore"] == ["Only"]


def test_my_alerts_delete_row_removes_without_a_dialog(tmp_path):
    from quartermaster.ui.recon_screens import MyAlerts
    app = make_app(tmp_path, drive_watch=["veh*", "Car"])
    depth = len(app.stack)
    assert MyAlerts().delete_row(1, app) is True
    assert app.cfg["drive_watch"] == ["veh*"] and len(app.stack) == depth


def test_skip_list_delete_row_removes_without_a_dialog(tmp_path):
    from quartermaster.ui.recon_screens import SkipList
    app = make_app(tmp_path, drive_alert_skip=["Car", "Van"])
    depth = len(app.stack)
    assert SkipList().delete_row(0, app) is True
    assert app.cfg["drive_alert_skip"] == ["Van"] and len(app.stack) == depth


# ---- Keys, driven through a real App --------------------------------------

def test_keys_delete_row_erases_the_field_without_a_dialog(tmp_path):
    from quartermaster.ui.screens.uploads import Keys
    app = make_app(tmp_path, keys={"wigle_name": "agent"})
    depth = len(app.stack)
    assert Keys().delete_row(1, app) is True          # row 0 is phone setup; FIELDS[0] == wigle_name
    assert not app.accounts().get("wigle_name") and len(app.stack) == depth


def test_keys_delete_row_on_the_phone_setup_row_is_false(tmp_path):
    from quartermaster.ui.screens.uploads import Keys
    app = make_app(tmp_path, keys={"wigle_name": "agent"})
    assert Keys().delete_row(0, app) is False
    assert app.accounts().get("wigle_name") == "agent"


# ---- HomeWifi, via the service the screen reads ---------------------------

def test_homewifi_delete_row_forgets_without_a_dialog():
    from quartermaster.online import homewifi
    from quartermaster.ui.screens.homewifi import HomeWifi, rows
    from tests.test_homewifi import FakeWifi, wait_idle
    service = homewifi.Service(FakeWifi())
    service.view = {"status": {"state": "disconnected", "ssid": "", "address": ""}, "networks": [],
                    "saved": [{"path": "/1", "id": homewifi.PREFIX + "Home", "ssid": "Home", "ours": True}],
                    "allowed": True}
    pushed = []
    app = types.SimpleNamespace(home_wifi=lambda: service, wardriving=False, square=None, push=pushed.append)
    i = next(n for n, row in enumerate(rows(service.view)) if row[3] is not None and row[3]["ours"])
    assert HomeWifi().delete_row(i, app) is True
    wait_idle(service)
    assert service.wifi.forgot == ["/1"] and pushed == []


def test_homewifi_delete_row_refuses_a_network_not_ours():
    from quartermaster.online import homewifi
    from quartermaster.ui.screens.homewifi import HomeWifi, rows
    from tests.test_homewifi import FakeWifi
    service = homewifi.Service(FakeWifi())
    service.view = {"status": {"state": "disconnected", "ssid": "", "address": ""}, "networks": [],
                    "saved": [{"path": "/1", "id": "Phone", "ssid": "Phone", "ours": False}], "allowed": True}
    app = types.SimpleNamespace(home_wifi=lambda: service, wardriving=False, square=None, push=lambda s: None)
    i = next(n for n, row in enumerate(rows(service.view)) if row[3] is not None and not row[3]["ours"])
    assert HomeWifi().delete_row(i, app) is False
    assert service.wifi.forgot == []


# ---- file-delete screens: the method picks the entry and calls self.delete -

def test_my_sounds_delete_row_deletes_the_tone_without_a_dialog(monkeypatch):
    from quartermaster.ui.screens.sounds import MySounds
    screen = MySounds()
    monkeypatch.setattr(screen, "sounds", lambda: ["ping", "buzz"])
    called = []
    monkeypatch.setattr(screen, "delete", lambda app, tone: called.append(tone))
    assert screen.delete_row(1, types.SimpleNamespace()) is True and called == ["buzz"]


def test_recordings_delete_row_deletes_the_entry_without_a_dialog(monkeypatch):
    from quartermaster.ui.listen_screens import Recordings
    screen = Recordings("folder", live=lambda: None)
    entries = [{"path": "/a", "epoch": 1}, {"path": "/b", "epoch": 2}]
    monkeypatch.setattr(screen, "entries", lambda: entries)
    called = []
    monkeypatch.setattr(screen, "delete", lambda app, entry: called.append(entry))
    assert screen.delete_row(1, types.SimpleNamespace()) is True and called == [entries[1]]


def test_recordings_delete_row_refuses_the_live_recording(monkeypatch):
    from quartermaster.ui.listen_screens import Recordings
    screen = Recordings("folder", live=lambda: "/b")
    entries = [{"path": "/a", "epoch": 1}, {"path": "/b", "epoch": 2}]
    monkeypatch.setattr(screen, "entries", lambda: entries)
    called = []
    monkeypatch.setattr(screen, "delete", lambda app, entry: called.append(entry))
    assert screen.delete_row(1, types.SimpleNamespace()) is False and called == []


def test_captures_delete_row_deletes_the_entry_without_a_dialog(monkeypatch):
    from quartermaster.ui.sky_screens import Captures
    screen = Captures(types.SimpleNamespace(folder="f"))
    entries = [{"stem": "a", "epoch": 1}, {"stem": "b", "epoch": 2}]
    monkeypatch.setattr(screen, "entries", lambda: entries)
    called = []
    monkeypatch.setattr(screen, "delete", lambda app, entry: called.append(entry))
    assert screen.delete_row(0, types.SimpleNamespace()) is True and called == [entries[0]]


# ---- detail screens: delete_row removes the entity the detail is about -----

def test_node_detail_delete_row_removes_the_node_without_a_dialog():
    from quartermaster.ui.screens.nodes import NodeDetail
    removed = []
    node = {"configured": True, "name": "Scout", "wireless": False, "hub": False}
    app = types.SimpleNamespace(nodes=types.SimpleNamespace(node=lambda nid: node),
                                remove_node=removed.append)
    assert NodeDetail("n1").delete_row(0, app) is True and removed == ["n1"]


def test_node_detail_delete_row_false_when_the_node_is_gone():
    from quartermaster.ui.screens.nodes import NodeDetail
    removed = []
    app = types.SimpleNamespace(nodes=types.SimpleNamespace(node=lambda nid: {"configured": False}),
                                remove_node=removed.append)
    assert NodeDetail("n1").delete_row(0, app) is False and removed == []


def test_log_detail_delete_row_deletes_the_log_without_a_dialog(monkeypatch):
    from quartermaster.ui.screens import logs as logs_mod
    monkeypatch.setattr(logs_mod, "entry_active", lambda app, entry: False)
    deleted = []
    entry = {"name": "log1"}
    app = types.SimpleNamespace(delete_log=deleted.append)
    assert logs_mod.LogDetail(entry).delete_row(0, app) is True and deleted == [entry]


def test_log_detail_delete_row_refuses_an_active_log(monkeypatch):
    from quartermaster.ui.screens import logs as logs_mod
    monkeypatch.setattr(logs_mod, "entry_active", lambda app, entry: True)
    deleted = []
    app = types.SimpleNamespace(delete_log=deleted.append)
    assert logs_mod.LogDetail({"name": "log1"}).delete_row(0, app) is False and deleted == []
