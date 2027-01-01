# Quartermaster — Pi 5 + Whisplay HAT+ touch target (`--display whisplay`)

Design doc · 2026-12-31 · status: **awaiting approval** (updated after builder review)

## 1. Intent & why

Add a fourth build target to Quartermaster: a **Raspberry Pi 5 + PiSugar 3 Plus +
Whisplay HAT+** handheld whose **only** input is its capacitive touchscreen, run in
**landscape**, installed and removed by a single script. It must be built to a bar
clean enough to **offer upstream** (ValleyTechSolutions/Quartermaster), which means it
cannot disturb the existing CardputerZero / Waveshare / R36MAX builds.

Quartermaster today assumes a physical input method everywhere — the Cardputer's
keyboard, or a HAT's joystick + three buttons. The Whisplay panel has no buttons worth
driving a whole UI from; it has a good touchscreen. This target makes the whole app
tap-driven.

The hardware is live on the bench as `the target Pi` (the same Pi 5 the earlier Pi build was migrated to;
a **different SD card**, fresh Raspberry Pi OS). Recon on it is the ground truth this doc
is built on (see §9).

## 2. Goals

- A new `--display whisplay` profile: a fourth choice alongside `cardputer`,
  `st7735-128`, `st7789-240`, `r36max`, selected the same idiomatic way in `__main__.py`.
- **Touch-native on every screen** — direct manipulation (tap the row/tile/control you
  want), not a touch overlay that fakes a d-pad.
- **Landscape** orientation, rendered at the panel's **native 640×480** (the panel is
  physically 480×640 portrait; we rotate).
- An **on-screen keyboard** for all text entry, its layouts lifted from squeekboard
  (GPL-3.0, same licence) and rendered in Quartermaster's own style.
- **PiSugar 3 Plus battery awareness** wired into the app's existing low-battery
  safety net (gauge + auto-save-and-shutdown), so the handheld is safe off the wall.
- An **installer** that installs, does first-time configuration, and uninstalls —
  cleanly reversible, turning the box into a Quartermaster appliance (kiosk) and back.
- Everything sealed behind the new profile: **zero behaviour or test change** for the
  other three targets.

## 3. Non-goals

- **Not** a desktop/Wayland app. We do not run under labwc, and we do not reuse
  squeekboard as a running program (see Approaches).
- **Not** a reuse of squeekboard's engine (Rust/C/Wayland) — only its layout *data*.
- **Not** multi-language keyboard in v1. The lifted layout format supports 40+ locales;
  v1 ships US + a symbols/number view, with the rest as a near-free later add.
- **Not** touching the radio / scan / logbook / upload core. This is a UI + platform
  port only.
- **Not** a change to any existing display profile, its layout, or its tests.

## 4. Anti-goals (failure even if it technically runs)

- Any regression — behavioural or test — in the Cardputer / Waveshare / R36MAX builds.
- Needing a desktop (labwc/lightdm/squeekboard) present at runtime.
- "Touch" that is really tap-to-arrow d-pad emulation rather than hitting the thing you
  meant.
- A battery handheld with no low-battery protection (silent data loss on brown-out).
- Leaking personal/machine details into an upstream-bound tree (paths, hostnames, keys).

## 5. Constraints

- **Licence:** Quartermaster and squeekboard are both GPL-3.0 — lifting squeekboard's
  layout files is clean; keep their attribution in the lifted files.
- **Language/stack:** Quartermaster is pure Python (Pillow + pyserial). The UI renders
  PIL images and consumes logical `Key` events. New code stays in that world.
- **Optional deps only:** the profile may need PyYAML (parse the lifted layouts). Ship it
  as an extra (`whisplay = [...]`) exactly like `r36max = ["PySDL2"]`, so the other
  targets never pull it. Touch is read from evdev with the stdlib, like `ui/keys.py`.
- **The panel is kernel/KMS-owned.** Right now lightdm→labwc holds the DRM master and the
  panel. For Quartermaster to own `/dev/fb0` it must boot with **no compositor** holding
  the master (the earlier Pi build did exactly this on this board). The installer makes that switch,
  reversibly.
- **32-bit colour.** The DSI framebuffer is 32bpp (XRGB/BGRX), not the 16bpp RGB565 the
  existing `FramebufferDisplay` hardcodes — so that class is *not* reused; a 32bpp backend
  is written (the earlier Pi build's `framebuffer.py` is the proven template for this exact panel).
- **Fixed-layout UI, and the landscape path has no shared row-geometry** (builder-review
  finding, load-bearing). Screens draw against fixed logical canvases: a landscape family
  (the Cardputer's `W×H` = 320×170, constants in `ui/screens/base.py` + `ui/app.py`) and a
  square family (`SquareUI`, 128/240, in `ui/square.py`). The square family has a shared
  row renderer (`SquareUI.rows`), which is where a tap→row hook can live once. **The
  landscape family does not** — each landscape screen renders at bespoke coordinates and
  handles its own keys. So "native touch everywhere" on landscape means *building* the
  shared geometry, not inheriting it. This is the main reason the native-640 approach was
  chosen (see §6 / §7.4): it's where that shared geometry gets built anyway.

## 6. Approaches considered

**A — Desktop-hosted Wayland app, reuse squeekboard.** Run Quartermaster fullscreen
inside the labwc desktop already on the box (via the existing R36MAX SDL path, which has
a Wayland backend); let the desktop's squeekboard pop up for text.
*Rejected:* makes the build depend on a whole Pi OS desktop at runtime, boots slower, and
is "an app on a desktop," not an appliance. The keyboard auto-popup rides SDL↔Wayland
text-input protocol glue that is fragile to get right. Diverges from how Quartermaster
actually works on a Pi (direct framebuffer, no compositor) and is a hard sell upstream.

**B — Bare-metal kiosk: own the panel + touch, own keyboard (CHOSEN).** Quartermaster
blits straight to `/dev/fb0` (as its Cardputer/Waveshare builds already do, and as the earlier Pi build
does on this very board), reads the Goodix touch raw from evdev, and draws its own
on-screen keyboard. The box boots straight into Quartermaster.
*Chosen because* it mirrors the project's own architecture instead of bolting a desktop
onto it: cleanest `--display whisplay` seam, zero runtime desktop deps, upstream-friendly,
and the keyboard is ours to style with no protocol glue.

**Keyboard sub-decision — lift squeekboard layouts (data), not its engine.** squeekboard
is ~286K lines of Rust + ~129K of C rendering through a Wayland surface — unliftable into
Python and coupled to exactly the stack we're avoiding. But its keyboards are **YAML data**
(`data/keyboards/*.yaml`, 40+ locales + symbol/number/email/emoji views). We lift the
layout *data* and write a small Python renderer that draws it in PIL and emits our `Key`
events. We take the good wheel, not the drivetrain.

**Render-geometry sub-decision — native 640×480 from the start (CHOSEN, the maintainer 2026-12-31).**
The considered alternative was a quick "reuse the 320×170 landscape screens, 2×-scaled with
letterbox." Rejected because the cheap-render path is **not** cheap on touch: the landscape
family has no shared row-geometry (see §5), so native-touch-everywhere costs per-screen work
*either way*. Scaling only buys a faster first picture at the cost of crispness and a
letterbox — while the real work (shared landscape geometry + per-screen touch) is the same.
Native 640×480 is where that geometry gets built once and cleanly, and it is the only cut
that meets the upstream-quality bar. So we build the native layout from the start.

## 7. The design (decisions made in the conversation)

### 7.1 Profile selection
`__main__.py` gains `whisplay` in the `--display` choices and a branch (beside the
`cardputer` / `r36max` / HAT branches) that constructs the Whisplay display + touch
backends. No existing branch changes.

### 7.2 Display backend — `ui/whisplay.py` (output)
A `FramebufferDisplay`-shaped class: `profile = "whisplay"`, `.width/.height` = **640×480**
(native landscape), `show(img)`, `close()`. It opens `/dev/fb0`, reads geometry + colour
format via `FBIOGET_VSCREENINFO` (32bpp XRGB with a BGRX fallback — the earlier Pi build's
`framebuffer.py` is the reference), and on each `show()` rotates the native 640×480
landscape frame 90° to the panel's native 480×640 portrait and `mmap`-blits it — **no
scaling, no letterbox** (the frame is already panel-native after rotation). Rotation
direction (CW vs CCW) and any offset are an HIL/`config` detail, mirroring the existing
`ui/orientation.py` + `hat_rotation` machinery.

### 7.3 Touch backend — `ui/whisplay.py` (input)
A reader for the Goodix evdev device (`Goodix Capacitive TouchScreen`, discovered by name
from `/proc/bus/input/devices`, not a hardcoded `event5`). It parses `ABS_MT_POSITION_X/Y`
+ `BTN_TOUCH`/tracking-id into **down / move / up**, and recognises **tap, long-press, and
drag** (vertical drag = scroll). It applies a single inverse transform (undo the 90°
rotation) so everything downstream sees **native 640×480 landscape coordinates**. It
exposes the same `poll(timeout)` the main loop already calls, and `flush()` / `close()`.

### 7.4 Native landscape layout + touch — `LandscapeUI` (sibling to `SquareUI`)
We add a `LandscapeUI` (in `ui/landscape.py`, modelled on `ui/square.py`) that lays the
app out at native 640×480 and provides a **shared row renderer** — the landscape
equivalent of `SquareUI.rows`. `App` gains a `self.landscape` for the whisplay profile the
way it has `self.square` today, and `compose()` gets a parallel branch. This is where the
"native touch on every screen" promise is kept, cleanly:

- **`ListMixin` / `Details` screens (the long tail — `Recon`, `RadioMenu`, `LoraScreen`,
  `AircraftList`, `NodeMenu`, `Recordings`, `Captures`, `ScoutMenu`, `TopConnector`, …):**
  render their rows through `LandscapeUI.rows`, so a shared **tap-Y → row** hit-test (and
  drag-to-scroll) lives in one place and they all get it for free.
- **`Screen` base (all screens):** a persistent on-screen **BACK** target in the chrome →
  the existing ESC/back path; a center tap maps to the screen's primary action by reusing
  its own `handle(Key("ENTER"))`.
- **Bespoke / live / detail screens (the minority — `FoxMap`, `ListenScreen`,
  `AircraftRoute`, `StickScreen`, spectrum/live views, the Home tile grid, the
  Picker/Confirm/TextInput modals):** each gets a native-640 layout branch and a
  hand-written `touch()` with its own hit-test. These are enumerated in the plan (§8).

Touch is an **additive event** dispatched to a new `screen.touch(event, app)`; the
existing `handle(key, app)` path is untouched and other profiles never emit touch events,
so their screens are byte-for-byte unaffected — #4 made structural, not promised.

#### 7.4.1 Faithful port, not a redesign (LOCKED — brainstorm 2026-12-31, the maintainer-approved)
The landscape layout **is the existing Cardputer UI rendered at 2×** (the app's own
`docs/screens/*.png` are 640×340 = 2× the 320×170 canvas). Do **not** reflow, re-proportion,
restyle, or change fonts — "I literally just want the Cardputer ADV interface but touch."
The 640×480 panel is taller than the 2:1 UI; absorb the extra height by **anchoring, not
stretching**:
- **Status bar → panel top, footer → panel bottom.**
- **Home** (`Home.TILES`, fixed 8, 2×4): tiles at native proportion directly under the status
  bar; the ~150 px band between grid and footer stays **blank** — reserved for a possible
  status panel *after* the port (explicitly out of scope). Icons stay 8 (no promoted 3rd row).
- **Lists:** the row area spans top→footer, so a taller panel just shows **more rows** (same
  row height, less scrolling). No blank band.

#### 7.4.2 Touch interaction (LOCKED)
- **Tap a row/tile = its primary action immediately** (what `OK`/`ENTER` did): open, toggle,
  pick. No select-then-confirm; **no persistent d-pad cursor** on touch (the `c.select`
  highlight is dropped — tap acts directly).
- **Vertical drag = scroll** (the shared hit-test tells tap from drag).
- **Back** = a persistent tappable BACK target, top-left.
- **Screen-level verbs** the footer advertises (`A Add`, `U Upload`, `Space Start`, `All on`…)
  become **tappable footer buttons**; the `OK`/`tap` hint is informational. Keycap styling
  kept, just made touchable.
- **Row delete** (`D Remove` screens — `IgnoreList`, `SkipList`, `MyAlerts`, …): **long-press
  to arm the row → drag left**; a red trash reveals tracking the finger; **release past a
  threshold = delete, drag back = cancel.** This deliberate gesture **replaces** the
  `D`→`app.confirm(...)` dialog (no popup — the hold-then-throw *is* the confirmation).
- **Text entry** stays Phase 3 (the OSK); text-entry rows are reached but not yet typable.

#### 7.4.3 Gesture recogniser extension
Phase 1's `Gestures` emits discrete tap/long/drag. Add a **live armed-drag**: once a
long-press arms a row, stream the horizontal offset so the row tracks the finger and the
trash reveals in real time; commit on release past ~½ row width, snap back under it.
Thresholds (`LONG_MS`, swipe-commit px, `SLOP_PX`) are **config**, so the feel is tuned on
glass at the HIL gate rather than guessed. Shared row-geometry (`row_rect(i)` for draw,
`row_at(x,y)` for hit-test) is the single source both the renderer and the hit-test read.

#### 7.4.4 Render mechanism — crisp per-screen native layout (LOCKED — 2026-12-31)
The render path is a **per-screen native re-layout** — crisp over fast, do it right. A
`LandscapeUI` (sibling to `SquareUI`) draws each screen at true 640×480 with 2×-scale fonts and
geometry: crisp text, more rows filling the panel, footer pinned to the bottom, exactly like the
approved mockups. Two cheaper paths were considered and rejected: a **soft 2×-upscale** of the
320×170 raster (blurry, and a fixed raster can't add rows or move the footer), and a
**scaled-canvas shim** that reuses each screen's own render (it re-introduces the fewer-rows/soft
compromise and risks subtle drift — the whole point is a faithful, controllable native layer).
`LandscapeUI` owns the native 640 chrome (status bar top, tappable footer bottom) + a shared
`rows()` renderer (faithful 2× Cardputer row style, visible count computed from the available
height → more rows) + a per-screen layout method per screen family (the proven `SquareUI`
pattern). Shared row-geometry (`row_rect(i)` for draw, `row_at(x, y)` for hit-test) is the single
source both the renderer and the hit-test read.

### 7.5 On-screen keyboard — `ui/osk.py` + lifted layouts under `assets/`
A `Screen`-style widget that parses a squeekboard YAML layout (v1: US + a symbols/number
view), draws the keys as native-resolution PIL rectangles in Quartermaster's `gfx` style
as part of the 640×480 landscape layout (no letterbox — keys are full-size and
finger-sized), hit-tests taps, and emits `Key(name, char)` into the same stream the app
already reads. We support the **subset of the format we need** (key geometry + view/layer
switching) and ignore squeekboard's Wayland-specific directives (keysyms/IME actions).

**Hook point:** wherever Quartermaster reads text today (the text-entry dialog in
`ui/screens/dialogs.py` / the `ui/textlayout.py` + `ui/control_text.py` helpers). On the
whisplay profile a text field reserves the lower part of the screen for the keyboard and
routes its taps in as `Key`s — so individual text screens need no change (they already
consume `Key.char`). squeekboard's per-locale files map onto Quartermaster's existing
language-pack system (`system/language.py`, `docs/guide/languages.md`), which is why
multi-language later is nearly free.

### 7.6 PiSugar 3 Plus battery — `system` reader wired through `HardwareWatch`
The app already has the safety net — `App.watch_battery` / `warn_low_battery` /
`close_soon`, the status-bar gauge, driven by a `battery_reader` (the HG HAT wires its own
via `HardwareWatch(battery_reader=hat.battery)`). The whisplay profile wires a **PiSugar
reader** into that same seam, so low-battery → save-and-shutdown works unchanged.

- **Read over I²C directly** (no `pisugar-server`/`sugarpie` daemon dependency — fits the
  self-contained appliance). Registers are known cold from an earlier PiSugar project
  (prior PiSugar register notes).
- **Known gotcha carried from an earlier PiSugar project:** sugarpie's *voltage* read came back garbage
  (~34255 mV); we read the PiSugar-3 registers directly and validate, rather than trusting
  a library voltage field.
- New `system/pisugar.py` with an injectable reader + its own test double (the HG hat's
  `battery` is the pattern).
- *Out of v1 (notable, not scope):* the PiSugar hardware watchdog (an earlier PiSugar project pets it to
  auto-reboot on a hang) — a clean later add, not needed for the battery safety net.

### 7.7 Kiosk boot + installer (#3) — under `packaging/`
The installer **detects and adapts** to the OS substrate rather than hardcoding one path
(my call — upstream users run both Pi OS desktop and Lite):
- **install:** install Quartermaster + deps; make the box own the panel — on a
  desktop image, disable the display manager / `systemctl set-default multi-user.target`
  (reversible, the the earlier Pi build pattern); on Lite, the console is already owned. Console-blank;
  install a systemd service that runs `quartermaster --display whisplay` owning the
  console/panel at boot; run first-time configuration (or hand straight to Quartermaster's
  own Settings).
- **uninstall:** restore the prior default target + desktop (if it disabled one), remove
  the service and files — the box comes back exactly as it was.
- Developed and tested on `the Pi` (the live desktop box).

The repo already has a `packaging/` dir and a Pi/DIY release story (`docs/pi5-aio-hat.md`,
`docs/diy.md`, `docs/guide/framebuffer-startup.md`) to match house-style against.

### 7.8 First spike / HIL risks (prove on `the Pi` before building out)
1. **Own `/dev/fb0` with no compositor on a KMS Pi** — proven by the earlier Pi build on this board;
   re-verify on this SD (blit a test frame after dropping to multi-user).
2. **Goodix evdev ABS_MT read + the landscape (rotation) coordinate transform** — read raw
   events, confirm the tap→logical mapping with a crosshair test.
3. **PiSugar-3 battery registers** — confirm the live register read (and dodge the sugarpie
   voltage-garbage trap) on this unit.
4. **Rotation direction/offset** for how the maintainer holds it (PiSugar/USB side).

## 8. What's left to the builder

- Exact module/function layout within `ui/whisplay.py`, `ui/landscape.py`, `ui/osk.py`,
  `system/pisugar.py`, and the `base.py` touch defaults; the plan (next step) pins these.
- The full native-640 relayout of each bespoke landscape screen and its `touch()`
  hit-test — enumerated in the plan from a pass over `ui/*_screens.py` + `ui/screens/*`.
- Which squeekboard view files to lift for v1 beyond US (symbols/number), and the small
  provenance/attribution header for the lifted files.
- The precise installer mechanism (systemd unit vs getty override) and substrate detection
  — chosen against the repo's packaging house-style at plan time.
- Gesture thresholds (tap vs long-press vs drag) and PiSugar register validation bounds —
  tuned on glass.

## 9. Ground-truth recon (the Pi, 2026-12-31, read-only)

- Debian 13 (trixie), kernel 6.18.39+rpt-rpi-2712, Pi 5.
- `graphical.target`; **lightdm → labwc** (Wayland) running, owns the DSI panel; pcmanfm +
  wf-panel on top. `/dev/fb0` is the `drm-rp1-dsi` device (DRM card2).
- **Touch:** `Goodix Capacitive TouchScreen`, a standard evdev device
  (`event5`, handlers `kbd mouse0 event5`, i2c-10 `10-005d`) — kernel driver loaded, fed to
  libinput today. No raw-I²C needed for touch.
- **squeekboard installed** (`/usr/bin/squeekboard`) — reachable only by a Wayland client,
  hence Approach A would be required to reuse it (we don't).
- `config.txt`: `dtoverlay=vc4-kms-v3d`, `dtoverlay=whisplay-plus`.
- squeekboard repo: ~286K Rust / ~129K C; keyboards are `data/keyboards/*.yaml` (40+
  locales + `email`/`emoji` views).
- **Prior art on this bench:** an earlier PiSugar project already did PiSugar-3 battery awareness over I²C
  (reader + gauge + graceful shutdown + the voltage-garbage discovery) — the reference.

## 10. Repo / where this lives

The working copy is **upstream** `ValleyTechSolutions/Quartermaster` (public if pushed).
Per the hard-won public-fork lesson, SDD design/plan docs + tests must **not** go into
upstream-bound history unscrubbed (they carry machine paths/hostnames). So (my calls,
confirmed):

- This design doc is written into the working tree so the maintainer can open it, but is **left
  uncommitted** for now — not pushed into an upstream-bound tree.
- We **build on a fork** (set up at plan time, `docs/superpowers/` + test artifacts
  gitignored on it before any push, as another fork in this workflow now does). An upstream PR is a separate,
  later decision — and is never a merge performed by me.

---
*Approaches recap:* A (desktop + squeekboard) rejected for the desktop dependency and
fragile IME glue; **B (bare-metal kiosk, own fb+touch+keyboard, lift squeekboard layout
data)** chosen; **render geometry: native 640×480 from the start** (the maintainer 2026-12-31),
because the landscape family has no shared row-geometry, so native-touch is per-screen
work either way and native-res is where it's built cleanly. PiSugar battery in v1 via
direct I²C through the existing safety-net seam.
