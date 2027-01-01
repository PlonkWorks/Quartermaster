# Quartermaster Whisplay — Phase 2a (the touch spine) Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Make every list / menu / Home / Settings screen navigable and deletable by touch on the `--display whisplay` profile, with the whole app rendering crisp at native 640×480.

**Architecture:** `LandscapeUI` (in `ui/landscape.py`) is a sibling of `ui/square.py`'s `SquareUI`: it reimplements the landscape (Cardputer) layout at true 640×480 because the screens' own `render()` methods are hard-wired to the module-global `gfx.W, gfx.H = 320, 170` and cannot draw into a larger canvas. The app grows a `self.landscape` for the whisplay profile exactly as it has `self.square` today, with a parallel branch in `compose()`. Touch is an **additive** event — a new `screen.touch(event, app)` path dispatched from the main loop only when `self.landscape` exists; the existing `handle(key, app)` path is untouched, so the other four profiles are byte-for-byte unaffected. The spine is a single shared row-geometry — `rows()` (draw), `row_rect(i)` (draw geometry), `row_at(x, y)` (hit-test) — so tap-to-act and drag-to-scroll live in one place and every list screen inherits them.

## Shared widget vocabulary (build once, compose everywhere — DRY is the whole point)

No screen is drawn from scratch. The landscape spine is a small set of reusable widgets, built once on `LandscapeUI` with the **same method names and signatures `SquareUI` already uses**, so that screens compose from them — and so that the screens' existing render helpers carry over. Measured reuse across the current tree:

- **`details(c, app, screen)` — the k/v list widget.** Drives **all ~15 `Details` subclasses** (`ReconDetail`, `NodeDetail`, `LogDetail`, `MessageDetail`, `AircraftDetail`, `DrivePerformance`, `Diagnostics`, `LogReport`, `Tips`, `Spectrum`, `HackRFCheck`, `LoraCapCheck`, `StickScreen`, `FoxRadios`, `DriveAlertDetail`). One widget, fifteen screens.
- **`rows(c, entries, ...)` — the plain list widget.** The backbone; used by HomeWifi, Nodes, RadioMenu, RadioAssignments, node/jcmk screens, Recon, and more.
- **`listing(c, entries, selected, note, tint)` — list + a one/two-line detail band about the selected row.** The single most common list shape: Sounds, Settings' IgnoreList/SkipList, Recon's Categories/AlertTypes, AIO/HG node status, and others.
- **`paragraph(c, text, y, ...)` — wrapped text block.** Pervasive: empty states, notices, About, node status lines, Biscuit/JCMK/Listen bodies.
- **`empty_state(c, title, detail)` — the "nothing here yet" widget.** Sounds, Recon lists, Settings lists.
- **`heading` / `footer` / BACK — the chrome widgets** (Task 2).

**Why the screens come nearly free:** the `.square(self, ui, c, app)` methods ~21 screens already implement are written almost entirely in those widget calls (`ui.rows` / `ui.listing` / `ui.paragraph` / `ui.empty_state`), not in raw geometry — they are parameterized by `ui.size` / `ui.top` / `ui.bottom` / `ui.row` / `ui.small`. So once `LandscapeUI` exposes the same widget API tuned to 640×480, those `.square()` bodies render as the faithful landscape layout essentially unchanged (list fills the taller panel → more rows, band pinned under it). This is native re-layout, **not** the rejected scaled-canvas shim: the widget redraws fresh at 640, crisp. We do **not** modify the `.square()` methods (the square profile stays byte-for-byte untouched); `LandscapeUI` simply drives the widget-pure ones too, behind a verified allow-list (Task 4).

**Primitives are reused as-is.** `gfx.Canvas` already gives resolution-independent primitives that take explicit coords/sizes — `keycap`, `pill`, `tag`, `progress`, `battery`, `signal_bars`, `text`/`ui_text`/`wrap`/`fit`. The landscape widgets call these at 2× sizes; we never reimplement a primitive.

**What is genuinely bespoke (→ 2b, not 2a):** the Cardputer-specific hand-drawn visuals that are *not* a list — the Home tile grid (2a does this one, it is the menu), wardrive metric tiles, the fox map, spectrum/waterfall, live meters, and the modals (Picker/Confirm/TextInput). These get their own `landscape`/`touch` in 2b; Task 4's interim fallback keeps them rendering meanwhile.

**Tech Stack:** Python ≥3.11, Pillow; stdlib evdev/select (touch, from Phase 1). No new dependency in 2a.

**Spec:** `docs/superpowers/specs/2026-12-31-quartermaster-whisplay-touch-design.md` (§7.4, §7.4.1–7.4.4). Roadmap: `docs/superpowers/plans/2026-12-31-quartermaster-whisplay-overview.md`. Handoff: `docs/superpowers/HANDOFF-whisplay-2026-12-31.md`.

## Phase 1 interfaces this plan builds on (`quartermaster/ui/whisplay.py`)

- `WhisplayDisplay(device=None, rotation="CW")` — `.show(img)`, `.width` = 640, `.height` = 480, `.close()`, `.profile` = "whisplay".
- `WhisplayTouch(path=None, rotation="CW")` — `.poll(timeout) -> [Touch]`, `.flush()`, `.close()`, `.profile` = "whisplay".
- `Touch(kind, x, y)` — `kind` ∈ `"down" | "move" | "up"`, logical landscape coords.
- `Gesture(kind, x, y, dx=0, dy=0)` — `kind` ∈ `"tap" | "long" | "drag"`.
- `Gestures()` — `.feed(touch, now) -> [Gesture]`; class attrs `TAP_MAX_MS=300`, `LONG_MS=500`, `SLOP_PX=10`. **Task 9 extends this** with a live armed-drag; **move the three thresholds to config** there.
- `find_goodix(proc=...)` — device path by name.

## App seams this plan wires into (`quartermaster/ui/app.py`)

- **Construction** (`App.__init__`, the profile block ~L396 where `self.square = SquareUI(...)` is built): add a whisplay branch that builds `self.landscape = LandscapeUI(...)` + the touch device. `self.square` stays `None` on whisplay; `self.landscape` stays `None` on every other profile.
- **`compose()`** (~L2213, beside `if self.square: return self.square.render(self, shown)`): add `if self.landscape: return self.landscape.render(self, shown)`.
- **`step()`** (~L2557, the `for key in self.keyboard.poll(timeout):` loop): after the keyboard loop, when `self.landscape`, poll the touch device → feed `Gestures` → dispatch each gesture to `self.landscape.touch(gesture, self)`. Touch is a **separate stream** from `self.keyboard`.
- **`busy()`** (~L741, the `if self.square:` branch): add a parallel `self.landscape` branch using `self.landscape.notice(text)`.
- **`App.confirm(title, detail, action, callback, danger=False, default=0)`** (L725) pushes a `Confirm` modal. Swipe-to-delete (Task 10) invokes a row's delete action **directly**, replacing this call — the gesture is the confirmation.
- **`App.open(label)`**, **`App.pop()`**, **`screen.handle(Key(name), app)`**, **`screen.hints(app) -> [(key, label)]`** are the existing verbs the touch dispatch drives.

## Global Constraints (apply to every task, verbatim from the spec / overview)

- Python **≥3.11**; core deps stay **Pillow + pyserial**. **No new dependency in 2a** (touch is stdlib evdev from Phase 1).
- **Zero behaviour or test change** for `cardputer`, `st7735-128`, `st7789-240`, `r36max`. All new code is reachable **only** when `--display whisplay` is selected; `self.landscape is None` on every other profile and the full existing suite stays green.
- Render **native 640×480 landscape**; **no scaling, no letterbox** for ported screens. (A screen not yet given a native 2a/2b layout may render through an explicit interim fallback — see Task 4 — never silently.)
- **Faithful Cardputer look**, not the square-HAT look and not a redesign: same layout, fonts at 2×, density, repo icons, anchored top/bottom (status bar top, footer bottom). **No persistent d-pad cursor on touch** — a tap acts directly.
- Touch read from **evdev with the stdlib** (Phase 1's `WhisplayTouch`); never a hardcoded `eventN`.
- Gesture thresholds (`LONG_MS`, swipe-commit px, `SLOP_PX`) are **config**, tuned on glass at the HIL gate — never hard-guessed constants in a screen.
- **Public repo:** nothing machine-specific (hostnames, home paths, private project names) in any doc or code this plan adds.

## Review Focus (input/failure classes the spec implies; each pinned to the task that owns its test)

1. **A tap between rows, on the scrollbar, or in Home's reserved blank band** → `row_at` returns `None` and no row action fires. *(Task 1.)*
2. **A press that goes vertical then horizontal (or the reverse)** → scroll vs armed-delete stays unambiguous: a scroll never arms a delete, and an armed delete never also scrolls the list. *(Task 9 / Task 10.)*
3. **An empty list (zero rows) tapped or dragged** → no crash, no phantom selected index, nothing deleted. *(Task 3 / Task 4 / Task 10.)*
4. **More footer verbs than fit 640 px wide** → footer buttons do not overlap or overflow the panel, and a tap maps to the correct verb or to none. *(Task 2.)*
5. **Other profiles present** → cardputer / r36max / waveshare construct with `self.landscape is None`, never poll touch, and the whole existing suite stays green with the whisplay code present. *(Task 6 guard test.)*

---

### Task 1: Shared row geometry + `LandscapeUI` skeleton

**Files:**
- Create: `quartermaster/ui/landscape.py`
- Test: `tests/test_landscape_geometry.py`

**Interfaces:**
- Produces: `LandscapeUI(size=640, height=480)` with landscape-tuned metrics (`top`, `bottom`, `row`, 2× `body`/`small`/`bold` fonts via `gfx.font`), `sync(screen)` (reset per-screen state when the screen changes, mirroring `SquareUI.sync`), and the pure geometry:
  - `visible_count() -> int` — rows that fit between `top` and `bottom` at `row` height.
  - `row_rect(i) -> (x0, y0, x1, y1)` — the pixel box of the i-th *visible* row (0-based from the current scroll `top`).
  - `row_at(x, y) -> int | None` — the entry index under a point, accounting for scroll `top`; `None` when `y` is outside the list band, on the scrollbar gutter, or past the last entry.

- [ ] **Step 1: Write the failing tests**

```python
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
```

- [ ] **Step 2: Run to verify they fail** — `pytest tests/test_landscape_geometry.py -v` → FAIL (no `landscape` module).
- [ ] **Step 3: Implement** `LandscapeUI.__init__`, `sync`, `visible_count`, `row_rect`, `row_at` in `quartermaster/ui/landscape.py`. Metrics are landscape-native (status bar `top`, footer `bottom`, a `row` ≈ 2× the Cardputer row); `edge` is the list's left/right inset. `row_at` inverts `row_rect` plus the scroll offset `top_row`. Pure arithmetic — no drawing.
- [ ] **Step 4: Run to verify they pass.**
- [ ] **Step 5: Commit** — `Add LandscapeUI skeleton and shared row geometry for the whisplay profile`.

---

### Task 2: Chrome — status-bar heading, tappable footer, BACK target + their hit-tests

**Files:**
- Modify: `quartermaster/ui/landscape.py`
- Test: `tests/test_landscape_chrome.py`

**Interfaces:**
- Consumes: `screen.hints(app) -> [(key, label)]`, `screen.title`.
- Produces:
  - `heading(c, app, screen)` — the native-640 status bar (title left, battery/indicators right), drawn top.
  - `footer(c, app, screen) -> [(key, rect)]` — draws each hint verb as a tappable keycap button pinned to the bottom, **and records** the `(key, rect)` of each so the hit-test and the draw share one source; buttons never overflow 640 (drop/shrink past the edge, matching Review Focus 4).
  - `back_rect() -> (x0, y0, x1, y1)` — the persistent top-left BACK target.
  - `footer_at(x, y) -> str | None` — the hint key under a point, or `None`.
  - `back_at(x, y) -> bool`.

- [ ] **Step 1: Write the failing tests**

```python
def test_footer_buttons_map_back_to_their_verb():
    ui, app = LandscapeUI(), fake_app()
    screen = fake_screen(hints=[("A", "Add"), ("U", "Upload")])
    c = Canvas((ui.size, ui.height))
    buttons = ui.footer(c, app, screen)
    key, rect = buttons[0]
    cx, cy = (rect[0] + rect[2]) // 2, (rect[1] + rect[3]) // 2
    assert ui.footer_at(cx, cy) == key

def test_footer_buttons_stay_within_the_panel():
    ui, app = LandscapeUI(), fake_app()
    screen = fake_screen(hints=[("A", "Add"), ("U", "Upload"), ("S", "Start"), ("D", "Remove"), ("X", "Actions")])
    buttons = ui.footer(Canvas((ui.size, ui.height)), app, screen)
    assert all(rect[2] <= ui.size for _, rect in buttons)

def test_back_target_hit_test():
    ui = LandscapeUI()
    x0, y0, x1, y1 = ui.back_rect()
    assert ui.back_at((x0 + x1) // 2, (y0 + y1) // 2) is True
    assert ui.back_at(ui.size // 2, ui.height // 2) is False
```

- [ ] **Step 2: Run to verify they fail.**
- [ ] **Step 3: Implement** `heading`, `footer` (returns the `(key, rect)` list it also draws from — one source), `back_rect`, `footer_at`, `back_at`. Footer keycap styling mirrors `gfx.Canvas.keycap` at 2×; lay buttons left→right and stop/shrink before `size - edge`.
- [ ] **Step 4: Run to verify they pass.**
- [ ] **Step 5: Commit** — `Draw the whisplay chrome (status bar, tappable footer, BACK) with shared hit-tests`.

---

### Task 3: The list widgets — `rows` / `listing` / `paragraph` / `empty_state` + scroll state

Build the reusable list vocabulary with **`SquareUI`-compatible signatures** (same names, same argument order) so the screens' existing `.square()` bodies drive on `LandscapeUI` unchanged (Task 4). This is the DRY core: ~30 list screens and ~15 detail screens compose from this handful.

**Files:**
- Modify: `quartermaster/ui/landscape.py`
- Test: `tests/test_landscape_rows.py`

**Interfaces:**
- Consumes: `row_rect`, `visible_count` (Task 1).
- Produces (signatures mirror `ui/square.py`):
  - `rows(c, entries, selected=None, start=None, bottom=None)` — draws the visible slice of `entries` (each a `str` or `(label, value, tint)`) through `row_rect`, faithful 2× Cardputer row style, a scrollbar when the list overflows. **No persistent cursor highlight** (touch acts directly); `selected` is accepted for signature-compatibility and drives only a momentary pressed-row flash, not a resting cursor.
  - `listing(c, entries, selected, note="", tint=FAINT)` — `rows()` above a one/two-line detail band (`paragraph`), the most common list shape.
  - `paragraph(c, text, y, color=TEXT, end=None, face=None, offset=0) -> int` — wrapped text block, returns the next y.
  - `empty_state(c, title, detail)` — the "nothing here yet" widget.
  - Scroll: offset `self.top_row`, clamped to `[0, max(0, len(entries) - visible_count())]`; `scroll_by(dy, count)` advances by whole rows from a drag delta and clamps.

- [ ] **Step 1: Write the failing tests**

```python
def test_rows_draws_only_the_visible_slice():
    ui = LandscapeUI()
    drawn = capture_rows(ui, entries=[f"row {i}" for i in range(50)])
    assert len(drawn) == ui.visible_count()

def test_scroll_by_advances_whole_rows_and_clamps():
    ui = LandscapeUI()
    count = 50
    ui.scroll_by(-ui.row * 3, count)          # drag up 3 rows
    assert ui.top_row == 3
    ui.scroll_by(ui.row * 999, count)         # overscroll down
    assert ui.top_row == count - ui.visible_count()
    ui.scroll_by(-ui.row * 999, count)        # overscroll up
    assert ui.top_row == 0

def test_row_at_after_scroll_resolves_absolute_index():
    ui = LandscapeUI()
    ui.scroll_by(-ui.row * 5, 50)
    y = ui.top + 2
    assert ui.row_at(ui.size // 2, y) == 5

def test_listing_reserves_a_band_for_the_note():
    ui = LandscapeUI()
    drawn = capture_rows(ui, entries=[f"r{i}" for i in range(50)], via="listing", note="about the selected one")
    assert len(drawn) < ui.visible_count()     # the note band stole height from the list

def test_empty_state_draws_title_and_detail_no_crash():
    ui = LandscapeUI()
    ui.empty_state(Canvas((ui.size, ui.height)), "Nothing yet", "It shows up here once there is some.")
```

- [ ] **Step 2: Run to verify they fail.**
- [ ] **Step 3: Implement** `rows` (via `row_rect`; scrollbar via the same geometry), `listing` (`rows` with `bottom` pulled up by the note band, then `paragraph`), `paragraph`, `empty_state`, `scroll_by`, and `top_row` clamping — signatures matching `ui/square.py` so `.square()` bodies reuse them. An empty `entries` draws nothing and leaves `top_row == 0`.
- [ ] **Step 4: Run to verify they pass.**
- [ ] **Step 5: Commit** — `Add the shared landscape list widgets (rows, listing, paragraph, empty state)`.

---

### Task 4: `render()` dispatch — one `details()` widget, reuse widget-pure `.square()` bodies, interim only for bespoke

This is where DRY pays off: rather than writing a layout per screen, the dispatch routes each screen family to a **shared** path. All ~15 `Details` subclasses go through one `details()` widget; the list long-tail is driven by the screens' **existing** `.square(self, ui, c, app)` bodies (unmodified — `LandscapeUI` passes itself as `ui`), gated by a verified allow-list; only genuinely bespoke Cardputer visuals fall to the interim scaler (→ 2b).

**Files:**
- Modify: `quartermaster/ui/landscape.py`
- Test: `tests/test_landscape_render.py`

**Interfaces:**
- Consumes: `heading`/`footer` (Task 2); `rows`/`listing`/`paragraph`/`empty_state` (Task 3); `screens.Details.rows(app)`; the screens' existing `.square(self, ui, c, app)` hook (unchanged).
- Produces:
  - `canvas() -> Canvas` sized `(640, 480)`; `notice(text) -> Image` (the `busy()` parallel).
  - `details(c, app, screen, *, scrollbar=False)` — the one k/v-list widget for every `Details` subclass (mirrors `SquareUI.details`, built on Task 3's widgets).
  - `render(app, banners) -> Image` — mirrors `SquareUI.render`: `sync`, `heading`, an `isinstance` dispatch, `footer`, return `c.image`. Dispatch order in 2a:
    1. `screens.Details` subclass → `self.details(c, app, screen)`.
    2. Home → `self.home` (Task 7); `Settings` → `self.settings` (Task 8).
    3. A screen in the **verified widget-pure allow-list** (those whose `.square()` calls only `ui.rows`/`ui.listing`/`ui.paragraph`/`ui.empty_state`/`ui.heading` and the shared attrs) → call its own `screen.square(self, c, app)`, discarding the keyboard-foot string it returns (the footer comes from `screen.hints(app)`, Task 2). Start the allow-list with HomeWifi, Sounds(MySounds), IgnoreList, SkipList, RadioAssignments, NodeMenu, RadioMenu; grow it as each is verified by a test.
    4. Anything else → `interim(c, app, screen)`: an explicit 2×-nearest scale of the screen's own 320×170 `render()` with a one-line "native layout pending (Phase 2b)" marker — never blank, never silent.
  - Record `self.last_path` (`"details" | "home" | "settings" | "square" | "interim"`) for tests.

- [ ] **Step 1: Write the failing tests**

```python
def test_render_returns_native_panel_size():
    ui, app = LandscapeUI(), fake_app(screen=FakeDetails())
    assert ui.render(app, banners=()).size == (640, 480)

def test_every_details_subclass_rides_one_widget():
    ui, app = LandscapeUI(), fake_app(screen=FakeDetails(rows=[("Name", "Zeus"), ("Band", "2.4")]))
    drawn = capture_rows_during_render(ui, app)
    assert ("Name", "Zeus") in drawn and ui.last_path == "details"

def test_widget_pure_screen_reuses_its_own_square_body():
    ui, app = LandscapeUI(), fake_app(screen=real_homewifi_with_networks())
    img = ui.render(app, banners=())
    assert img.size == (640, 480) and ui.last_path == "square"   # HomeWifi.square drew it, unmodified

def test_bespoke_screen_uses_the_interim_fallback_not_blank():
    ui, app = LandscapeUI(), fake_app(screen=FakeBespoke())
    assert ui.render(app, banners=()).size == (640, 480) and ui.last_path == "interim"
```

- [ ] **Step 2: Run to verify they fail.**
- [ ] **Step 3: Implement** `canvas`, `notice`, `details`, `render` (the dispatch + allow-list), and `interim`. Do **not** edit any `.square()` method — verify reuse by test only. Keep the dispatch an `isinstance`/membership chain like `SquareUI.render`.
- [ ] **Step 4: Run to verify they pass**, then the whole suite green (no square-profile test moved).
- [ ] **Step 5: Commit** — `Render the whisplay app by reusing the shared details widget and widget-pure screen bodies`.

---

### Task 5: `touch(gesture, app)` dispatch

**Files:**
- Modify: `quartermaster/ui/landscape.py`
- Modify: `quartermaster/ui/screens/base.py` (add a default `Screen.touch(self, event, app) -> bool` returning `False`)
- Test: `tests/test_landscape_touch.py`

**Interfaces:**
- Consumes: `row_at` (Task 1), `footer_at`/`back_at` (Task 2), `scroll_by` (Task 3); `screen.handle(Key, app)`, `screen.touch(event, app)`.
- Produces: `touch(gesture, app)` — the additive dispatch. Order: give the screen's own `screen.touch(gesture, app)` first refusal (bespoke screens, default `False`); then, for a generic list screen: `tap` on a row → set the screen's `index` to `row_at` and call `screen.handle(Key("ENTER"), app)`; `tap` on a footer button → `screen.handle(Key(footer_at), app)`; `tap` on BACK → `screen.handle(Key("ESC"), app)`; vertical `drag` → `scroll_by`. A tap that resolves to no target does nothing.

- [ ] **Step 1: Write the failing tests**

```python
def test_tap_on_row_opens_it_with_index_set():
    ui, app = LandscapeUI(), fake_app(screen=FakeList(count=10))
    ui.render(app, ())                              # establish geometry
    x0, y0, x1, y1 = ui.row_rect(2)
    ui.touch(Gesture("tap", (x0 + x1) // 2, (y0 + y1) // 2), app)
    assert app.screen.index == ui.top_row + 2
    assert app.screen.handled == [("ENTER",)]

def test_tap_on_back_pops():
    ui, app = LandscapeUI(), fake_app(screen=FakeList(count=3))
    bx = ui.back_rect()
    ui.touch(Gesture("tap", (bx[0] + bx[2]) // 2, (bx[1] + bx[3]) // 2), app)
    assert app.screen.handled == [("ESC",)]

def test_vertical_drag_scrolls_not_selects():
    ui, app = LandscapeUI(), fake_app(screen=FakeList(count=50))
    ui.render(app, ())
    ui.touch(Gesture("drag", ui.size // 2, ui.top + 5, 0, -ui.row * 2), app)
    assert ui.top_row == 2
    assert app.screen.handled == []

def test_screen_touch_gets_first_refusal():
    ui, app = LandscapeUI(), fake_app(screen=FakeBespokeTouch())   # .touch returns True
    ui.touch(Gesture("tap", 10, 10), app)
    assert app.screen.touch_calls == 1 and app.screen.handled == []
```

- [ ] **Step 2: Run to verify they fail.**
- [ ] **Step 3: Implement** `Screen.touch` default (`return False`) in `base.py`, then `LandscapeUI.touch`. Reuse the existing `Key` type from `quartermaster.ui.keys`.
- [ ] **Step 4: Run to verify they pass.**
- [ ] **Step 5: Commit** — `Dispatch touch gestures to screens (tap-act, BACK, footer, drag-scroll)`.

---

### Task 6: App wiring — construct the profile, branch `compose`/`step`/`busy`, guard the others

**Files:**
- Modify: `quartermaster/ui/app.py` (`__init__` profile block; `compose`; `step`; `busy`)
- Modify: `quartermaster/__main__.py` (if any `--display whisplay` construction detail is owed — confirm Phase 1 already added the choice)
- Test: `tests/test_whisplay_app_wiring.py`

**Interfaces:**
- Consumes: `LandscapeUI` (Tasks 1–5), `WhisplayTouch`/`Gestures` (Phase 1).
- Produces: `self.landscape` built for the whisplay profile (and the touch device); `compose()`/`step()`/`busy()` whisplay branches; the zero-regression guarantee.

- [ ] **Step 1: Write the failing tests**

```python
def test_whisplay_profile_builds_landscape_and_leaves_square_none():
    app = build_app(profile="whisplay")
    assert app.landscape is not None and app.square is None

def test_other_profiles_have_no_landscape():
    for p in ("cardputer", "st7735-128", "st7789-240", "r36max"):
        assert build_app(profile=p).landscape is None

def test_step_routes_a_touch_gesture_to_the_screen():
    app = build_app(profile="whisplay", touch=FakeTouch([Touch("down", *R), Touch("up", *R)]))
    app.screen = FakeList(count=5)
    app.step(0.0)
    assert app.screen.handled == [("ENTER",)]       # tap drove the row

def test_compose_uses_landscape_render_on_whisplay():
    app = build_app(profile="whisplay")
    assert app.compose().size == (640, 480)
```

- [ ] **Step 2: Run to verify they fail.**
- [ ] **Step 3: Implement** the four seams (see "App seams" above). In `step()`, after the keyboard loop and only when `self.landscape`, poll the touch device, feed `Gestures`, and call `self.landscape.touch(g, self)` per gesture; guard a missing/closed touch device the way Phase 1's selftest does. Then run the **full existing suite** and confirm no other-profile test changed.
- [ ] **Step 4: Run to verify they pass** (`pytest tests/test_whisplay_app_wiring.py -v`) **and the whole suite is green** (`pytest -q`, reading pytest's own summary — not a pipe's exit code).
- [ ] **Step 5: Commit** — `Wire the whisplay LandscapeUI and touch stream into the app loop`.

---

### Task 7: Home — native 640 tile grid + touch

**Files:**
- Modify: `quartermaster/ui/landscape.py` (a `home(c, app, screen)` method + its tile hit-test)
- Test: `tests/test_landscape_home.py`

**Interfaces:**
- Consumes: `screens.Home` (`TILES`, `COLUMNS`, `subtitle(label, app)`), `app.open`, `app.start_wardrive`/`ask_stop_wardrive`.
- Produces: `home(c, app, screen)` drawing the 8 tiles at native proportion directly under the status bar (footer at the bottom, the ~150 px band between left blank — reserved, out of scope), and `home_tile_at(x, y) -> int | None`. `Home.touch` (added to `home.py`) maps a tap to a tile → `app.open`, and the Start/Stop footer verb to Space.

- [ ] **Step 1: Write the failing tests**

```python
def test_home_draws_eight_tiles_anchored_under_the_status_bar():
    ui, app = LandscapeUI(), fake_app(screen=Home())
    rects = ui.home_tiles()            # the 8 computed tile rects
    assert len(rects) == 8
    assert rects[0][1] >= ui.top and rects[0][1] < ui.bottom - 150   # grid sits high, band reserved below

def test_tap_a_tile_opens_it():
    ui, app = LandscapeUI(), fake_app(screen=Home())
    r = ui.home_tiles()[3]
    Home().touch(Gesture("tap", (r[0] + r[2]) // 2, (r[1] + r[3]) // 2), app)
    assert app.opened == Home.TILES[3][1]
```

- [ ] **Step 2: Run to verify they fail.**
- [ ] **Step 3: Implement** `home`/`home_tiles`/`home_tile_at` in `landscape.py` (faithful 2× of `home.py`'s grid: same 4-wide layout, repo icons, selected-less on touch) and `Home.touch` in `home.py`.
- [ ] **Step 4: Run to verify they pass.**
- [ ] **Step 5: Commit** — `Lay out and tap-drive the whisplay Home tile grid`.

---

### Task 8: Settings — native 640 list + touch

**Files:**
- Modify: `quartermaster/ui/landscape.py` (a `settings(c, app, screen)` method)
- Modify: `quartermaster/ui/screens/settings.py` (a `touch` that reuses its own item/open/change logic)
- Test: `tests/test_landscape_settings.py`

**Interfaces:**
- Consumes: `screens.Settings` (`items`, `value(app, key)`, section headers, the detail band), `rows` (Task 3).
- Produces: `settings(c, app, screen)` — the settings list at 640 through the shared rows plus the one-line detail band for the tapped item; `Settings.touch` maps a row tap to the item's open/change action (what `OK`/`ENTER` does on that row today).

- [ ] **Step 1: Write the failing tests**

```python
def test_settings_rows_render_with_values():
    ui, app = LandscapeUI(), fake_app(screen=settings_with(items=[("theme", "Theme", None, "")]))
    drawn = capture_rows_during_render(ui, app)
    assert any(label == "Theme" for label, *_ in drawn)

def test_tap_a_setting_triggers_its_action():
    ui, app = LandscapeUI(), fake_app(screen=settings_with(items=[("theme", "Theme", None, "")]))
    ui.render(app, ())
    r = ui.row_rect(0)
    app.screen.touch(Gesture("tap", (r[0] + r[2]) // 2, (r[1] + r[3]) // 2), app)
    assert app.screen.index == 0 and app.screen.handled == [("ENTER",)]
```

- [ ] **Step 2: Run to verify they fail.**
- [ ] **Step 3: Implement** `settings` in `landscape.py` (respecting section-header rows as non-selectable) and `Settings.touch` (skip-header-aware index set → `handle(Key("ENTER"))`).
- [ ] **Step 4: Run to verify they pass.**
- [ ] **Step 5: Commit** — `Lay out and tap-drive the whisplay Settings list`.

---

### Task 9: Gesture armed-drag extension (`whisplay.py`) + thresholds to config

**Files:**
- Modify: `quartermaster/ui/whisplay.py` (`Gestures`)
- Test: `tests/test_whisplay_gestures.py` (extend Phase 1's gesture tests)

**Interfaces:**
- Consumes: `Touch`, the deterministic `now` clock of `Gestures.feed`.
- Produces: after a `long` fires on a row, `feed` streams `Gesture("armed", x, y, dx, dy)` for each subsequent move (dx = horizontal offset from the arm anchor), then on release emits `Gesture("armed_commit", ...)` if `|dx|` past the commit threshold or `Gesture("armed_cancel", ...)` otherwise. A vertical move before arming still becomes a `drag` (scroll) and **never** arms. Thresholds become config-readable: `ARM_COMMIT_PX` (default), alongside the existing `LONG_MS`/`SLOP_PX`, overridable via the profile config the way Phase 1's rotation is.

- [ ] **Step 1: Write the failing tests**

```python
def test_long_press_then_horizontal_streams_armed_offsets():
    g = Gestures()
    g.feed(Touch("down", 100, 50), 0.0)
    out = g.feed(Touch("move", 100, 50), 0.6)        # held past LONG_MS, no move → long
    assert any(e.kind == "long" for e in out)
    out = g.feed(Touch("move", 70, 50), 0.7)         # now drag left
    assert out and out[-1].kind == "armed" and out[-1].dx < 0

def test_release_past_threshold_commits_else_cancels():
    g = Gestures()
    g.feed(Touch("down", 100, 50), 0.0); g.feed(Touch("move", 100, 50), 0.6)
    g.feed(Touch("move", 100 - Gestures.ARM_COMMIT_PX - 5, 50), 0.7)
    assert g.feed(Touch("up", 100 - Gestures.ARM_COMMIT_PX - 5, 50), 0.8)[-1].kind == "armed_commit"
    g2 = Gestures()
    g2.feed(Touch("down", 100, 50), 0.0); g2.feed(Touch("move", 100, 50), 0.6)
    g2.feed(Touch("move", 95, 50), 0.7)
    assert g2.feed(Touch("up", 95, 50), 0.8)[-1].kind == "armed_cancel"

def test_vertical_drag_never_arms():
    g = Gestures()
    g.feed(Touch("down", 100, 50), 0.0)
    out = g.feed(Touch("move", 100, 90), 0.1)        # moved before LONG_MS, vertically
    assert out and out[0].kind == "drag" and all(e.kind != "armed" for e in out)
```

- [ ] **Step 2: Run to verify they fail.**
- [ ] **Step 3: Implement** the armed state machine in `Gestures.feed` (arm on `long` while the contact is still down; once armed, emit `armed`/`armed_commit`/`armed_cancel`; a pre-arm `drag` locks out arming for that contact). Add `ARM_COMMIT_PX`. Keep Phase 1's tap/long/drag semantics intact (re-run its tests).
- [ ] **Step 4: Run to verify they pass** (old + new gesture tests).
- [ ] **Step 5: Commit** — `Extend the gesture recogniser with a live armed-drag for swipe-to-delete`.

---

### Task 10: Swipe-to-delete across the 10 delete screens

**Files:**
- Modify: `quartermaster/ui/landscape.py` (render the armed row + trash reveal; route commit → delete)
- Modify: the 10 delete screens — add a uniform `delete_row(i, app) -> bool` that performs the same action their `D` path performs, **without** `app.confirm`: `screens/homewifi.py`, `screens/settings.py`'s `IgnoreList` / `SkipList`, `screens/logs.py`'s `LogDetail`, `screens/nodes.py`'s `NodeDetail`, `screens/sounds.py`'s `MySounds`, `recon_screens.py`'s `MyAlerts`, the `Keys`, `Recordings`, `Captures` screens (exact classes per the handoff's delete list)
- Test: `tests/test_landscape_swipe_delete.py`, plus one `delete_row` test beside each screen's existing tests

**Interfaces:**
- Consumes: `Gesture("armed" | "armed_commit" | "armed_cancel", …)` (Task 9), `row_rect`/`row_at` (Task 1), `screen.delete_row(i, app)`.
- Produces: `LandscapeUI.touch` handles the armed stream — the armed row tracks the finger with a red trash reveal via `row_rect`; `armed_commit` past the threshold calls `screen.delete_row(i, app)` (on a screen that has one), `armed_cancel` snaps back. Screens without `delete_row` ignore the armed stream.

- [ ] **Step 1: Write the failing tests**

```python
def test_swipe_commit_deletes_the_armed_row():
    ui, app = LandscapeUI(), fake_app(screen=FakeDeleteList(count=5))
    ui.render(app, ())
    r = ui.row_rect(2); cx, cy = (r[0] + r[2]) // 2, (r[1] + r[3]) // 2
    ui.touch(Gesture("long", cx, cy), app)
    ui.touch(Gesture("armed", cx - 40, cy, -40, 0), app)
    ui.touch(Gesture("armed_commit", cx - 90, cy, -90, 0), app)
    assert app.screen.deleted == [ui.top_row + 2]

def test_swipe_cancel_deletes_nothing():
    ui, app = LandscapeUI(), fake_app(screen=FakeDeleteList(count=5))
    ui.render(app, ())
    r = ui.row_rect(1); cx, cy = (r[0] + r[2]) // 2, (r[1] + r[3]) // 2
    ui.touch(Gesture("long", cx, cy), app); ui.touch(Gesture("armed_cancel", cx - 5, cy, -5, 0), app)
    assert app.screen.deleted == []

def test_non_delete_screen_ignores_the_armed_stream():
    ui, app = LandscapeUI(), fake_app(screen=FakeList(count=5))   # no delete_row
    ui.render(app, ())
    ui.touch(Gesture("armed_commit", 10, ui.top + 5, -90, 0), app)   # no crash, nothing happens
    assert getattr(app.screen, "deleted", []) == []

# and, beside each real screen's tests, e.g.:
def test_homewifi_delete_row_forgets_without_a_dialog():
    screen, app = HomeWifi(), fake_app_with_saved_network()
    assert screen.delete_row(index_of_saved(screen, app), app) is True
    assert app.home_wifi().forgot is not None and app.pushed_confirm is None
```

- [ ] **Step 2: Run to verify they fail.**
- [ ] **Step 3: Implement** the armed-stream handling in `LandscapeUI.touch` (render hook for the trash reveal), then `delete_row(i, app)` on each of the 10 screens — each calling the exact action its `D`/`app.confirm` callback calls today (e.g. `HomeWifi` → `service.forget(saved)`; only rows that are deletable return `True`). Leave the keyboard `D`→`app.confirm` path intact for the other profiles.
- [ ] **Step 4: Run to verify they pass**, then the **whole suite green**.
- [ ] **Step 5: Commit** — `Add swipe-left-to-delete across the ten delete screens on whisplay`.

---

## Self-Review

**1. Spec coverage** (§7.4 locked decisions → task):
- Faithful per-screen native re-layout, `LandscapeUI` sibling of `SquareUI` (§7.4, §7.4.4) → Tasks 1, 3, 4, 7, 8. ✓
- Shared row-geometry `row_rect`/`row_at`, one source for draw + hit-test (§7.4.3) → Task 1. ✓
- Tap-row = act immediately, no d-pad cursor (§7.4.2) → Tasks 3, 5. ✓
- Vertical drag = scroll (§7.4.2) → Tasks 3, 5. ✓
- Persistent BACK target + footer verbs as tappable buttons (§7.4.2) → Task 2. ✓
- Home: 8 tiles anchored under the status bar, footer bottom, reserved blank band (§7.4.1) → Task 7. ✓
- Lists fill panel height → more rows (§7.4.1) → Tasks 1, 3. ✓
- Live armed-drag, thresholds to config (§7.4.3) → Task 9. ✓
- Long-press-arm → drag-left → release-past-threshold deletes, replacing `app.confirm` (§7.4.2) → Task 10. ✓
- Touch additive (`screen.touch`), other profiles byte-for-byte unaffected (§7.4) → Tasks 5, 6. ✓
- Settings covered (spine HIL gate names it) → Task 8. ✓
- **Out of 2a, into 2b (by the locked split):** the ~17 bespoke hand-drawn screens' own `touch()`/native layout (maps, meters, live views, modals, Splash, About, Hardware…). Task 4's `interim` fallback keeps them rendering (scaled) until 2b — not blank, not silent.

**2. Step scan:** each step writes/runs one thing; code steps give signatures, not bodies; no "handle edge cases" filler. ✓

**3. Type consistency:** `row_rect`/`row_at`/`visible_count`/`top_row`/`scroll_by` names are identical across Tasks 1/3/5/10; `footer`/`footer_at`/`back_rect`/`back_at` across Tasks 2/5; `touch(gesture, app)` / `Screen.touch(event, app)` / `screen.delete_row(i, app)` consistent across Tasks 5/6/10; `Gesture` kinds `tap|long|drag|armed|armed_commit|armed_cancel` consistent across Tasks 5/9/10. ✓

**4. Review Focus:** all five pinned — (1) Task 1 `test_row_at_returns_none_off_the_list`; (2) Task 9 `test_vertical_drag_never_arms` + Task 10 `test_swipe_cancel_deletes_nothing`; (3) empty-list behavior in Tasks 3/4 + Task 10 `test_non_delete_screen_ignores_the_armed_stream`; (4) Task 2 `test_footer_buttons_stay_within_the_panel`; (5) Task 6 `test_other_profiles_have_no_landscape` + whole-suite-green gate. ✓

**5. Proportion:** ~10 tasks, signatures + test names/assertions, no function bodies transcribed. The plan is shorter than the code it will produce. ✓

**6. DRY:** no screen is drawn from scratch. One `details()` widget covers all ~15 `Details` subclasses; `rows`/`listing`/`paragraph`/`empty_state` cover the list long-tail; the screens' widget-pure `.square()` bodies are reused unmodified (Task 4); `gfx.Canvas` primitives are reused as-is at 2×. A per-screen layout is written only for the genuinely bespoke Cardputer visuals, which 2a defers to 2b behind the interim fallback. ✓

## Notes for execution

- **Branch:** `feat/whisplay-phase2a-spine` off `develop`, normal in-repo workflow (no worktree). Commits use upstream's sentence style (no `feat:` prefix) per the Phase 1 repo-convention ruling.
- **HIL gate (owed on the target Pi before 2b):** navigate the whole app by touch — tap tiles/rows/settings, BACK, footer verbs, drag-scroll long lists, and swipe-left-to-delete on a delete screen. Tune `LONG_MS` / `ARM_COMMIT_PX` / `SLOP_PX` on glass (they are config). The selftest text-size nit from Phase 1 can be revisited here.
- **The one authoring judgment call (flagged for review):** 2a builds the shared widget vocabulary and lights up the list + detail long-tail by **reusing each screen's existing widget-pure `.square()` body** (and one `details()` widget for all 15 `Details` screens), defering the genuinely bespoke Cardputer visuals to 2b behind the interim fallback (Task 4) — rather than porting all ~47 screens by hand in one phase. This keeps 2a small, DRY, shippable, and HIL-gateable on its own. Two things to confirm: (a) is deferring the bespoke screens to 2b the right line, or do you want a specific one (e.g. Wardrive) folded into 2a; and (b) I kept the reused hook named `.square()` and drive it from `LandscapeUI` too (no rename churn across 21 screens) — if you'd rather rename it to a neutral `.panel()` now, that's a small separate prep task I can add.
