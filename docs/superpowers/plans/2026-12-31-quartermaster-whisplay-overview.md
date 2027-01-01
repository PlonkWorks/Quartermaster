# Quartermaster Whisplay Touch — Plan Overview / Roadmap

> **For agentic workers:** this is the roadmap. Each phase has (or will get) its own
> detailed TDD plan in this directory. Build phases in order; each produces working,
> testable software and is HIL-gated on `the Pi` before the next.

**Goal:** A `--display whisplay` target — Pi 5 + Whisplay HAT+, touch-only, landscape,
native 640×480, with an on-screen keyboard, PiSugar battery safety, and a kiosk installer
— sealed behind the profile so the other three builds are untouched.

**Spec:** `docs/superpowers/specs/2026-12-31-quartermaster-whisplay-touch-design.md`

**Architecture:** Bare-metal kiosk. Quartermaster owns `/dev/fb0` (32bpp, rotated to the
480×640 panel), reads the Goodix touch from evdev, renders a native 640×480 landscape
layout (`LandscapeUI`, sibling to `SquareUI`), draws its own keyboard from lifted
squeekboard YAML layouts, and reads PiSugar battery over I²C through the app's existing
low-battery safety net. No desktop at runtime.

**Tech Stack:** Python ≥3.11, Pillow, pyserial; PyYAML (new, `whisplay` extra only);
stdlib evdev/fb/i2c; systemd (installer).

## Global Constraints (apply to every task, verbatim from the spec)

- Python **≥3.11**; core deps stay **Pillow + pyserial**. Any new dep is an **extra**
  (`whisplay = ["PyYAML>=..."]`), never a core dep — the other targets must not pull it.
- **Zero behaviour or test change** for `cardputer`, `st7735-128`, `st7789-240`, `r36max`.
  All new code is reachable **only** when `--display whisplay` is selected.
- **No desktop (labwc/lightdm/squeekboard) dependency at runtime.**
- Render **native 640×480 landscape**, rotated 90° to the panel's native **480×640**
  portrait framebuffer; **no scaling, no letterbox**.
- Touch read from **evdev with the stdlib** (like `ui/keys.py`); device found **by name**
  (`Goodix Capacitive TouchScreen`), never a hardcoded `event5`.
- squeekboard layout files carried in keep their **GPL-3.0 attribution**.
- **Nothing machine-specific** (paths/hostnames/keys) in an upstream-bound tree;
  `docs/superpowers/` + test artifacts gitignored on the fork before any push.

## Review Focus (the input/failure classes most likely to bite — pinned in the owning phase)

1. **Goodix device absent, renamed, or a second touch device present** → discover by name
   and degrade gracefully, never crash on a missing `event5`. *(Phase 1, touch backend.)*
2. **Framebuffer not XRGB / bpp≠32** (BGRX or other) → detect from `FBIOGET_VSCREENINFO`
   and convert correctly, never blit garbage. *(Phase 1, display backend.)*
3. **Stray second finger / ghost contact during a tap** → the gesture recogniser must not
   mis-fire select vs scroll. *(Phase 1, touch backend.)*
4. **Rotation wrong / off-by-one at panel edges** → a touch maps to the correct logical
   pixel, boundaries included. *(Phase 1, transform; confirmed in the HIL self-test.)*
5. **Other profiles regress** → cardputer/r36max construct unchanged and the full suite
   stays green with the new profile present. *(Phase 1, profile wiring + a guard test.)*

## Phases (build order)

**Phase 0 — Fork setup (prerequisite, at execution start).** Create the Quartermaster fork
under the maintainer's org via the fork variant of `new-project-setup` (the maintainer creates the repo; I
push the skeleton), gitignore `docs/superpowers/` + test artifacts before the first push,
wire `main`/`develop`. *the maintainer's hand needed for repo creation.*

**Phase 1 — Foundation on glass** → `…-phase1-foundation.md` (detailed, ready now).
`whisplay` profile skeleton in `__main__.py`; `WhisplayDisplay` (32bpp fb + rotation);
`WhisplayTouch` (evdev → down/move/up + tap/long-press/drag, rotation-inverse transform);
a `--selftest` bring-up diagnostic (test frame + crosshair-follows-touch).
**Produces:** boots on the panel, shows a correctly-oriented frame, touch coords map
right. **HIL gate:** fb ownership (no compositor), rotation direction, touch mapping.
**Exposes:** `WhisplayDisplay.show/width/height`, the touch-event type + `poll()`.

**Phase 2 — Native landscape UI + touch-native navigation.** Crisp **per-screen native**
re-layout — `LandscapeUI` (sibling to `SquareUI`) draws each screen at 640 with 2× fonts +
native chrome (no upscale, no scaling shim — do it right); `screen.touch(event, app)`
dispatch in the app loop; defaults in `ListMixin`/`Details` (**tap-row = act immediately,
no cursor**; drag-scroll) and the `Screen` base (on-screen BACK, footer verbs → tappable
buttons); the armed-drag gesture + **swipe-left-to-delete** across the 10 `D`→`confirm`
screens. **Split:** *2a (this plan)* = the spine — every list/menu/Home/Settings screen
navigable by touch + delete, whole app rendering crisp at 640×480. *2b (separate plan)* =
the ~17 bespoke hand-drawn screens' own `touch()` (maps, meters, live views, modals).
**Produces:** navigate the whole app by touch. **HIL gate:** every list/menu/home screen
reachable and operable by touch, no d-pad emulation.

**Phase 3 — On-screen keyboard.** `ui/osk.py` + lifted squeekboard US + symbols/number
YAML under `assets/`; a minimal subset parser; hook into the text-entry dialog
(`ui/screens/dialogs.py`). **Produces:** enter text by touch anywhere the app reads text.

**Phase 4 — PiSugar battery.** `system/pisugar.py` (direct-I²C reader, injectable, its own
test double; dodges the sugarpie voltage-garbage trap) wired via
`HardwareWatch(battery_reader=…)`. **Produces:** battery gauge + low-battery
auto-save-and-shutdown. **HIL gate:** real register read, gauge tracks, clean shutdown.

**Phase 5 — Installer.** `packaging/` install / first-config / uninstall; substrate detect
(desktop → disable display manager; Lite → already console); systemd kiosk service.
**Produces:** one-command appliance, fully reversible. **HIL gate:** install → reboot →
boots straight into Quartermaster; uninstall → box restored.

## Interface carry-forward

Each phase's detailed plan opens with the interfaces the prior phase exposed (display
`show(img)`/`width`/`height`; the touch-event shape + `poll(timeout)`; `LandscapeUI.rows`;
`screen.touch(event, app)`; `battery_reader()` contract) so an executor who sees only one
phase still has the exact names and types.
