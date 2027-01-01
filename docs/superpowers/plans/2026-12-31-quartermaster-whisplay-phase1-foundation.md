# Quartermaster Whisplay — Phase 1: Foundation on Glass — Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Stand up the `--display whisplay` foundation — own the panel (32bpp fb, rotated to landscape), read the Goodix touch from evdev with the coordinates mapped right, and a `--selftest` diagnostic to prove all of it on glass.

**Architecture:** One new module `quartermaster/ui/whisplay.py` holding pure transform/pixel helpers, a `WhisplayDisplay` (framebuffer output) and a `WhisplayTouch` (evdev input) plus a `Gestures` recogniser, and a `run_selftest`. `__main__.py` gains the profile choice, a construction branch, and a `--selftest` flag. All reachable only under `--display whisplay`.

**Tech Stack:** Python ≥3.11, Pillow, stdlib (`fcntl`, `mmap`, `struct`, `select`, `os`). No new third-party deps in this phase.

**Spec:** `docs/superpowers/specs/2026-12-31-quartermaster-whisplay-touch-design.md`
**Roadmap:** `docs/superpowers/plans/2026-12-31-quartermaster-whisplay-overview.md`

## Global Constraints

- Python **≥3.11**; core deps unchanged (Pillow + pyserial). **No new dep this phase.**
- New code reachable **only** when `--display whisplay` is selected; the `cardputer` /
  `st7735-128` / `st7789-240` / `r36max` branches and their tests are **unchanged**.
- Render **native 640×480 landscape**, rotate 90° to the panel's native **480×640** fb;
  **no scaling, no letterbox**.
- Touch read from **evdev with the stdlib**; the Goodix device found **by name**
  (`Goodix Capacitive TouchScreen`), never a hardcoded `event5`.
- Panel geometry: logical `W_l,H_l = 640,480`; panel `W_p,H_p = 480,640`.
- Default rotation `CW`; `CCW` selectable (HIL confirms direction — §7.8 risk 4).

## Review Focus

1. **Goodix device absent/renamed or a second touch device present** → `WhisplayTouch`
   finds the Goodix by name and, if absent, raises a clean `OSError` (caught by the
   existing `main()` "Cannot open … display or controls" path), never crashes on a missing
   `event5`. *(Task 3.)*
2. **Framebuffer not XRGB (BGRX) or bpp≠32** → `detect_order` reads the R/B offsets from
   `VSCREENINFO` and picks the byte order; a non-32bpp fb raises a clear `OSError`.
   *(Task 1 + Task 2.)*
3. **Stray second contact / ghost during a tap** → `Gestures` keys on the first tracking
   slot only, so a second finger mid-tap does not turn a tap into a drag or a second tap.
   *(Task 3.)*
4. **Rotation wrong / off-by-one at panel edges** → `to_landscape` maps the four panel
   corners to the exact logical corners for both `CW` and `CCW`. *(Task 1; confirmed in the
   HIL self-test.)*
5. **Other profiles regress** → importing `ui.whisplay` pulls no optional dep, the four
   existing `--display` choices still parse and dispatch unchanged, and the suite stays
   green. *(Task 4.)*

---

### Task 1: Pure transform + pixel helpers

**Files:**
- Create: `quartermaster/ui/whisplay.py`
- Test: `tests/ui/test_whisplay_helpers.py`

**Interfaces:**
- Produces:
  - `to_landscape(px: int, py: int, rotation: str = "CW") -> tuple[int, int]` — panel
    (0..479, 0..639) → logical (0..639, 0..479).
  - `landscape_to_panel(img: Image.Image, rotation: str = "CW") -> Image.Image` — a 640×480
    RGB image → a 480×640 image oriented for the panel.
  - `detect_order(var: tuple[int, ...]) -> str` — `"XRGB"` or `"BGRX"` from a parsed
    `VSCREENINFO` tuple (uses the red/blue bit offsets); raises `OSError` if not 32bpp
    true-colour.
  - `to_fb_bytes(img: Image.Image, order: str) -> bytes` — a panel-oriented RGB(A) image →
    packed 32bpp bytes in `order`.

- [ ] **Step 1: Write the failing tests**

```python
# to_landscape: corners, both directions (W_p,H_p = 480,640; W_l,H_l = 640,480)
def test_to_landscape_cw_corners():
    assert to_landscape(0, 0, "CW") == (0, 479)       # panel TL -> logical BL
    assert to_landscape(0, 639, "CW") == (639, 479)   # panel TR -> logical BR
    assert to_landscape(479, 0, "CW") == (0, 0)       # panel BL -> logical TL
    assert to_landscape(479, 639, "CW") == (639, 0)   # panel BR -> logical TR

def test_to_landscape_ccw_corners():
    assert to_landscape(0, 0, "CCW") == (639, 0)
    assert to_landscape(479, 639, "CCW") == (0, 479)

def test_landscape_to_panel_dims():
    out = landscape_to_panel(Image.new("RGB", (640, 480)), "CW")
    assert out.size == (480, 640)

def test_detect_order_xrgb_vs_bgrx():
    # var layout per linux/fb.h bitfields; indices for bpp and R/G/B offsets per display.py
    assert detect_order(_var(bpp=32, r_off=16, b_off=0)) == "XRGB"
    assert detect_order(_var(bpp=32, r_off=0, b_off=16)) == "BGRX"

def test_detect_order_rejects_non_32bpp():
    with pytest.raises(OSError):
        detect_order(_var(bpp=16, r_off=11, b_off=0))

def test_to_fb_bytes_pixel_order():
    px = Image.new("RGB", (1, 1), (10, 20, 30))
    assert to_fb_bytes(px, "XRGB")[:4] == bytes((30, 20, 10, 0))   # B,G,R,X little-endian XRGB
    assert to_fb_bytes(px, "BGRX")[:4] == bytes((10, 20, 30, 0))
```

(`_var(...)` is a small test helper that builds the 40-int `VSCREENINFO` tuple with the
named fields set, mirroring `display.py`'s `_VAR_INFO` field positions.)

- [ ] **Step 2: Run the tests, verify they fail** — `pytest tests/ui/test_whisplay_helpers.py -v` → FAIL (names undefined).
- [ ] **Step 3: Implement the four helpers in `quartermaster/ui/whisplay.py`.** `to_landscape` CW: `lx = py; ly = 479 - px`. CCW: `lx = 639 - py; ly = px`. `landscape_to_panel` uses `img.transpose(ROTATE_270)` for CW / `ROTATE_90` for CCW. `detect_order` reads bpp + red/blue offsets from the var tuple (same indices `display.py` uses) and compares offsets. `to_fb_bytes` emits little-endian 32bpp per `order`.
- [ ] **Step 4: Run the tests, verify they pass.**
- [ ] **Step 5: Commit** — `feat(whisplay): panel/logical transform + 32bpp pixel helpers`.

---

### Task 2: `WhisplayDisplay` framebuffer backend

**Files:**
- Modify: `quartermaster/ui/whisplay.py`
- Test: `tests/ui/test_whisplay_display.py`

**Interfaces:**
- Consumes: Task 1 helpers.
- Produces: `class WhisplayDisplay` with `profile = "whisplay"`, `width = 640`,
  `height = 480`, `rotation` (from arg/env, default `"CW"`), `show(img)`, `close()`. A
  seam to inject the fd/mmap/var/fix for testing (`WhisplayDisplay(_probe=...)`), as
  `display.FramebufferDisplay` separates its ioctl reads.

- [ ] **Step 1: Write the failing tests**

```python
def test_show_blits_rotated_32bpp_into_buffer():
    buf = bytearray(480 * 640 * 4)
    d = WhisplayDisplay(_probe=_fake_probe(w=480, h=640, bpp=32, stride=480*4, order="XRGB", buf=buf))
    d.show(Image.new("RGB", (640, 480), (10, 20, 30)))
    assert bytes(buf[:4]) == bytes((30, 20, 10, 0))      # pixel written in XRGB
    assert any(buf)                                      # buffer actually filled

def test_show_resizes_wrong_size_frame_to_logical():
    # a frame not 640x480 is coerced to logical size before rotate (mirrors FramebufferDisplay.show)
    d = WhisplayDisplay(_probe=_fake_probe(w=480, h=640, bpp=32, stride=480*4, order="XRGB"))
    d.show(Image.new("RGB", (320, 170)))                 # must not raise

def test_init_rejects_non_32bpp_framebuffer():
    with pytest.raises(OSError):
        WhisplayDisplay(_probe=_fake_probe(w=480, h=640, bpp=16, stride=480*2, order="XRGB"))

def test_show_honours_stride_padding():
    buf = bytearray(640 * (480*4 + 64))                  # padded stride
    d = WhisplayDisplay(_probe=_fake_probe(w=480, h=640, bpp=32, stride=480*4+64, order="BGRX", buf=buf))
    d.show(Image.new("RGB", (640, 480), (1, 2, 3)))      # row writes respect stride, no overflow
```

(`_fake_probe` returns the parsed geometry + a bytearray standing in for the mmap, so the
blit path is exercised without `/dev/fb0`.)

- [ ] **Step 2: Run the tests, verify they fail.**
- [ ] **Step 3: Implement `WhisplayDisplay`.** Real path: open `/dev/fb0`, read
  `VSCREENINFO`/`FSCREENINFO` (reuse `display.py`'s structs/ioctl request constants),
  `detect_order`, validate 32bpp + bounds (as `FramebufferDisplay.__init__` does), `mmap`.
  `show(img)`: coerce to 640×480 if needed, `landscape_to_panel`, `to_fb_bytes`, write
  row-by-row honouring stride. `close()`: blank + unmap + close. The `_probe` seam lets the
  tests inject geometry + buffer.
- [ ] **Step 4: Run the tests, verify they pass.**
- [ ] **Step 5: Commit** — `feat(whisplay): 32bpp framebuffer display backend`.

---

### Task 3: `Gestures` recogniser + `WhisplayTouch` evdev backend

**Files:**
- Modify: `quartermaster/ui/whisplay.py`
- Test: `tests/ui/test_whisplay_touch.py`

**Interfaces:**
- Consumes: Task 1 `to_landscape`.
- Produces:
  - `class Touch` — `__slots__ = ("kind", "x", "y")`; `kind` ∈ `{"down","move","up"}`,
    `x/y` logical.
  - `class Gesture` — `__slots__ = ("kind", "x", "y", "dx", "dy")`;
    `kind` ∈ `{"tap","long","drag"}`.
  - `class Gestures` — `feed(touch: Touch, now: float) -> list[Gesture]` (pure; thresholds
    `TAP_MAX_MS`, `LONG_MS`, `SLOP_PX` as class constants).
  - `class WhisplayTouch` — `profile = "whisplay"`; `__init__(path=None, rotation="CW")`
    finds the Goodix by name if `path` is None; `poll(timeout) -> list[Touch]`,
    `flush()`, `close()`.

- [ ] **Step 1: Write the failing tests**

```python
def test_gestures_quick_press_release_is_tap():
    g = Gestures()
    assert g.feed(Touch("down", 100, 100), now=0.00) == []
    out = g.feed(Touch("up", 101, 101), now=0.05)
    assert [x.kind for x in out] == ["tap"] and (out[0].x, out[0].y) == (100, 100)

def test_gestures_held_contact_is_long():
    g = Gestures()
    g.feed(Touch("down", 50, 50), now=0.0)
    assert [x.kind for x in g.feed(Touch("move", 50, 51), now=0.7)] == ["long"]

def test_gestures_movement_beyond_slop_is_drag_not_tap():
    g = Gestures()
    g.feed(Touch("down", 0, 100), now=0.0)
    g.feed(Touch("move", 0, 140), now=0.05)
    out = g.feed(Touch("up", 0, 160), now=0.10)
    assert "drag" in [x.kind for x in out] and "tap" not in [x.kind for x in out]

def test_gestures_second_contact_during_tap_ignored():
    g = Gestures()
    g.feed(Touch("down", 100, 100), now=0.0)             # first slot
    g.feed(Touch("down", 300, 300), now=0.01)            # ghost/2nd slot — ignored
    assert [x.kind for x in g.feed(Touch("up", 100, 100), now=0.04)] == ["tap"]

def test_touch_parses_evdev_abs_stream_to_logical():
    # synthetic ABS_MT_POSITION_X/Y + BTN_TOUCH + SYN down event bytes -> one 'down' Touch
    t = WhisplayTouch(path=_fifo_with(_abs_down(px=0, py=639)), rotation="CW")
    evs = t.poll(0.01)
    assert evs and evs[0].kind == "down" and (evs[0].x, evs[0].y) == (639, 479)

def test_touch_absent_device_raises_oserror():
    with pytest.raises(OSError):
        WhisplayTouch(path="/dev/input/does-not-exist")

def test_find_goodix_by_name_not_hardcoded_event(monkeypatch):
    # /proc/bus/input/devices with Goodix on eventN -> chosen; no device -> OSError
    ...
```

- [ ] **Step 2: Run the tests, verify they fail.**
- [ ] **Step 3: Implement `Gestures`, `Touch`, `Gesture`, `WhisplayTouch`.** `Gestures`
  tracks only the first active slot; thresholds as constants. `WhisplayTouch` discovers the
  Goodix via `/proc/bus/input/devices` by name (reuse the block-parse shape from
  `keys.find_keyboards`), opens non-blocking, parses `EV_ABS` (`ABS_MT_POSITION_X/Y`) +
  `EV_KEY`/`BTN_TOUCH` + `SYN` frames into `Touch(kind,…)` with `to_landscape` applied,
  `poll`/`flush`/`close` mirroring `keys.EvdevInput`.
- [ ] **Step 4: Run the tests, verify they pass.**
- [ ] **Step 5: Commit** — `feat(whisplay): Goodix evdev touch backend + gesture recogniser`.

---

### Task 4: Profile wiring + `--selftest` diagnostic (HIL gate)

**Files:**
- Modify: `quartermaster/__main__.py`
- Modify: `quartermaster/ui/whisplay.py` (add `run_selftest`)
- Test: `tests/test_main_whisplay.py`

**Interfaces:**
- Consumes: `WhisplayDisplay`, `WhisplayTouch`, `Gestures` from Tasks 2–3.
- Produces: `run_selftest(display, touch) -> None`; `--display whisplay` + `--selftest` in
  the CLI.

- [ ] **Step 1: Write the failing tests**

```python
def test_whisplay_is_a_display_choice():
    args = parse(["--display", "whisplay"])
    assert args.display == "whisplay"

def test_existing_display_choices_unchanged():
    for name in ("cardputer", "st7735-128", "st7789-240", "r36max"):
        assert parse(["--display", name]).display == name

def test_selftest_requires_whisplay(capsys):
    assert main(["--display", "cardputer", "--selftest"]) == 2   # rejected off whisplay

def test_importing_whisplay_pulls_no_optional_dep():
    import importlib, sys
    before = set(sys.modules)
    importlib.import_module("quartermaster.ui.whisplay")
    assert "yaml" not in (set(sys.modules) - before)

def test_run_selftest_draws_frame_and_exits_on_long(monkeypatch):
    # fake display records show() frames; fake touch yields a 'down' then a 'long'
    disp, touch = _recording_display(), _scripted_touch(["down@100,100", "long@100,100"])
    run_selftest(disp, touch)
    assert disp.frames and disp.closed is False        # drew at least the test frame + a crosshair
```

- [ ] **Step 2: Run the tests, verify they fail.**
- [ ] **Step 3: Implement.** Add `whisplay` to the `--display` `choices`; add
  `--selftest` (help: "whisplay bring-up diagnostic"); reject `--selftest` unless
  `--display whisplay`. In `main()`, a `whisplay` construction branch builds
  `WhisplayDisplay()` + `WhisplayTouch()`; when `--selftest`, call `run_selftest(...)` and
  return 0 **before** the `App` path (full app-on-whisplay lands in Phase 2).
  `run_selftest`: blit a labelled 640×480 test frame (corner markers + "WHISPLAY SELF TEST"
  + orientation arrow), then loop drawing a crosshair at each `down`/`move` logical point
  and the recognised gesture label; exit on `long`.
- [ ] **Step 4: Run the tests, verify they pass; run the full suite — all green.**
- [ ] **Step 5: Commit** — `feat(whisplay): profile wiring + --selftest bring-up diagnostic`.

- [ ] **Step 6 — HIL gate on `the Pi` (the maintainer):**
  1. Drop the box to `multi-user.target` (or stop the display manager) so nothing holds the
     DRM master; confirm `/dev/fb0` is ours.
  2. `quartermaster --display whisplay --selftest`:
     - the test frame fills the panel, right-way-up, corners at the corners (confirms fb
       ownership + **rotation direction** — flip `rotation` to `CCW` if mirrored/upside-down);
     - a fingertip puts the crosshair **under the finger** across all four corners and the
       middle (confirms the touch transform; note any edge offset);
     - tap / hold / drag show the right gesture label.
  3. Report what the glass did; we lock `rotation` + any offset into config before Phase 2.

---

## Self-review notes

- **Spec coverage (Phase 1 slice):** profile selection §7.1 → Task 4; display backend
  §7.2 → Tasks 1–2; touch backend §7.3 → Tasks 1,3; §7.8 risks 1,2,4 → the HIL gate.
  LandscapeUI/OSK/PiSugar/installer are **later phases** (overview), not this plan.
- **Review Focus:** #1→Task 3 (absent/by-name), #2→Tasks 1–2 (order/non-32bpp), #3→Task 3
  (ghost contact), #4→Task 1 (corners) + HIL, #5→Task 4 (choices unchanged, no optional
  import). All pinned.
- **Types:** `Touch`/`Gesture`/`Gestures`, `WhisplayDisplay(show/width/height/rotation)`,
  `WhisplayTouch(poll/flush/close)`, `to_landscape`/`landscape_to_panel`/`detect_order`/
  `to_fb_bytes`/`run_selftest` consistent across tasks and carried into the overview's
  interface hand-forward.
- **Rotation default `CW`** is a deliberate guess the HIL step confirms; both directions
  are implemented and unit-tested so flipping it is a config change, not code.
