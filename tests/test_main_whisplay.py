"""--display whisplay wiring and the --selftest bring-up diagnostic."""

import subprocess
import sys

from quartermaster.__main__ import build_parser, main
from quartermaster.ui.whisplay import Touch, run_selftest


def parse(argv):
    return build_parser().parse_args(argv)


class _RecordingDisplay:
    width, height = 640, 480

    def __init__(self):
        self.frames = []
        self.closed = False

    def show(self, img):
        self.frames.append(img)

    def close(self):
        self.closed = True


class _ScriptedTouch:
    def __init__(self, batches):
        self._batches = list(batches)

    def poll(self, timeout):
        return self._batches.pop(0) if self._batches else []

    def close(self):
        pass


def _clock_seq(times):
    it = iter(times)
    return lambda: next(it)


def test_whisplay_is_a_display_choice():
    assert parse(["--display", "whisplay"]).display == "whisplay"


def test_existing_display_choices_unchanged():
    for name in ("cardputer", "st7735-128", "st7789-240", "r36max"):
        assert parse(["--display", name]).display == name


def test_selftest_requires_whisplay():
    assert main(["--display", "cardputer", "--selftest"]) == 2   # rejected off whisplay


def test_importing_whisplay_pulls_no_optional_dep():
    # A clean interpreter importing only whisplay must not drag in yaml or numpy (both are
    # optional extras loaded elsewhere); otherwise every build would pay for them.
    code = (
        "import sys, quartermaster.ui.whisplay; "
        "sys.exit(1 if ('yaml' in sys.modules or 'numpy' in sys.modules) else 0)"
    )
    assert subprocess.run([sys.executable, "-c", code]).returncode == 0


class _OpenableDisplay:
    """Constructs fine (framebuffer opened); records whether it was closed."""
    instances = []

    def __init__(self):
        self.closed = False
        _OpenableDisplay.instances.append(self)

    def close(self):
        self.closed = True


def _raise_oserror(*args, **kwargs):
    raise OSError("no Goodix touchscreen found")


def test_selftest_touch_failure_returns_2_and_closes_the_display(monkeypatch):
    # Goodix absent (or compositor holds the DRM master): WhisplayDisplay opens, WhisplayTouch
    # raises. main() must report cleanly (return 2) and not leak the opened framebuffer.
    _OpenableDisplay.instances = []
    ran = []
    monkeypatch.setattr("quartermaster.ui.whisplay.WhisplayDisplay", _OpenableDisplay)
    monkeypatch.setattr("quartermaster.ui.whisplay.WhisplayTouch", _raise_oserror)
    monkeypatch.setattr("quartermaster.ui.whisplay.run_selftest", lambda *a, **k: ran.append(True))
    assert main(["--display", "whisplay", "--selftest"]) == 2   # clean exit, not a traceback
    assert _OpenableDisplay.instances[-1].closed is True          # opened framebuffer released
    assert ran == []                                             # never got to the diagnostic


def test_selftest_display_failure_returns_2(monkeypatch):
    monkeypatch.setattr("quartermaster.ui.whisplay.WhisplayDisplay", _raise_oserror)
    assert main(["--display", "whisplay", "--selftest"]) == 2


def test_run_selftest_draws_frame_and_exits_on_long():
    disp = _RecordingDisplay()
    touch = _ScriptedTouch([[Touch("down", 100, 100)], [Touch("move", 100, 100)]])
    clock = _clock_seq([0.0, 0.9])        # held 0.9s (> LONG_MS) -> long gesture -> exit
    run_selftest(disp, touch, clock=clock)
    assert disp.frames and disp.closed is False   # drew the test frame + overlays, left display open
