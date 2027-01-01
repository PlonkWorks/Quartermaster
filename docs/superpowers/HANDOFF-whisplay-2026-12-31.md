# Quartermaster Whisplay — Handoff (2026-12-31)

Where the `--display whisplay` (Pi 5 + Whisplay HAT+, touch-only, landscape) work stands, so it
can be picked up remotely without re-deriving anything. Full design: the spec + plans beside this
file.

> **Public repo:** scrub machine details (hostnames, home paths, private project names) from any
> new design/plan doc before committing — this tree is public and indexed.

## Where we are
- **Phase 1 (foundation): SHIPPED** — PR #1 merged to `develop`. In tree: the `whisplay` display
  profile, `WhisplayDisplay` (32bpp framebuffer + rotation), `WhisplayTouch` (Goodix evdev →
  tap/long/drag, rotation-inverse transform), and a `--selftest` bring-up diagnostic.
- **Phase 2 (touch-native landscape UI): design locked, detailed plan not yet written.** This
  handoff + the updated spec (§7.4) capture every decision so the Phase 2a TDD plan can be written
  and built without reopening anything.

## Phase 2 — locked decisions (the brainstorm outcome)
- **Faithful port, not a redesign.** The landscape UI *is* the existing Cardputer ADV interface,
  made touchable — same layout, fonts, density, repo icons. No reflow, no invented content. Change
  only where touch genuinely requires it.
- **Crisp per-screen native re-layout** — *not* a soft 2×-upscale, *not* a scaled-canvas shim.
  Do it right (spec §7.4.4). `LandscapeUI` (sibling to `SquareUI`) draws each screen at true
  640×480 with 2× fonts + native chrome.
- **Touch-nav model:** tap a row/tile = its primary action immediately (no d-pad cursor); vertical
  drag = scroll; BACK = a persistent target, top-left; footer verbs (`A Add`, `U Upload`,
  `All on`…) become tappable buttons. **Row delete = long-press to arm → drag left → a red trash
  reveals → release past a threshold deletes, drag back cancels.** This replaces the
  `D`→`app.confirm(...)` dialog — the deliberate gesture *is* the confirmation.
- **Home layout:** status bar top, the 8 tiles at native proportion directly under it, footer
  pinned to the bottom, a reserved blank band between (a future status panel, out of scope). Icons
  stay 8 — no promoted 3rd row.
- **Lists fill the panel height** → more rows than the Cardputer shows; no blank band on lists.
- **Gesture thresholds** (`LONG_MS`, swipe-commit px, `SLOP_PX`) are **config**, tuned on glass at
  the HIL gate rather than guessed.

## Architecture (spec §7.4)
- `ui/landscape.py`: **`LandscapeUI`** — owns the native 640 chrome (status bar top, tappable
  footer bottom) + a shared **`rows()`** renderer (faithful 2× Cardputer row style, visible count
  computed from available height → more rows) + a per-screen layout method per screen family (the
  proven `SquareUI` pattern). Shared row-geometry: **`row_rect(i)`** (draw) + **`row_at(x, y)`**
  (hit-test), one source both read.
- Touch is an **additive event** → `screen.touch(event, app)`. The existing `handle(key, app)`
  path is untouched; other profiles never emit touch, so they are byte-for-byte unaffected.
- The gesture recogniser gains a **live armed-drag** (streams the horizontal offset once a
  long-press arms a row) to drive swipe-to-delete.

## Phase-1 interfaces to build on (`ui/whisplay.py`)
- `WhisplayDisplay.show(img)`, `.width` = 640, `.height` = 480, `.close()`, `.profile` = "whisplay".
- `Touch(kind, x, y)` — kind ∈ down | move | up (logical landscape coords).
- `Gesture(kind, x, y, dx, dy)` — kind ∈ tap | long | drag.
- `Gestures.feed(touch, now) -> [Gesture]` — class attrs `TAP_MAX_MS=300`, `LONG_MS=500`,
  `SLOP_PX=10` (move these to config in Phase 2).
- `WhisplayTouch.poll(timeout) -> [Touch]`, `.flush()`, `.close()`.

## App seams (where Phase 2 wires in, `ui/app.py`)
- `compose()` (~L2199): add `if self.landscape: return self.landscape.render(self, shown)` —
  mirrors the existing `self.square` branch.
- `step()` (~L2541): after the keyboard-poll loop, poll the touch device → feed `Gestures` →
  dispatch each gesture to `self.landscape.touch(gesture, self)`. Touch is a **separate** stream
  from `self.keyboard` (a Key source; touch-only whisplay has no physical keys).
- Construction (~L398): build `self.landscape` + the touch device for the whisplay profile, beside
  `self.square`. `self.landscape is None` on every other profile — the zero-regression seam.

## Screen inventory (full pass over `ui/*_screens.py` + `ui/screens/*`)
- **~30 LIST screens** (ride the shared `rows()` + tap-row→act, for near-free): Settings,
  IgnoreList, Tips, HomeWifi, Logs, LogDetail, Nodes, NodeDetail, Pairing, FlashTargets,
  DrivePerformance, Diagnostics, RadioAssignments, MySounds, Keys, ReconDetail, Categories,
  AlertTypes, MyAlerts, SkipList, DriveAlerts, DriveAlertDetail, RadioMenu, HackRFCheck, Recordings,
  Spectrum, LoraScreen, NodeDetail (lora), MessageDetail, AircraftList, AircraftDetail, Captures,
  StickScreen.
- **~17 BESPOKE screens** (each needs its own `touch()` — Phase 2b): Splash, Home, Updates, About,
  Hardware, Flashing, LogReport, SystemClock, TopBoardStatus, Uploads, PhoneSetup, Wardrive,
  Summary, Recon, Finder, ListenScreen, AircraftRoute. Plus ~11 referenced-but-unscanned:
  StatsPages, NodeMenu, HGStatus, AioStatus, BiscuitNode, JcmkNode, TopConnector, CapSwitch,
  ScoutUSB / ScoutLinkStatus / ScoutHelp, LoraCapCheck.
- **4 MODALS:** Picker, Confirm, TextInput, LoraMenu.
- **10 DELETE screens** (swipe-to-delete; all share the `D`→`app.confirm(...)` shape): IgnoreList,
  HomeWifi, LogDetail, NodeDetail, MySounds, Keys, MyAlerts, SkipList, Recordings, Captures.

## Proposed Phase 2 split
- **2a — the spine:** `LandscapeUI` + shared `rows()` + touch dispatch + `ListMixin`/`Details`
  defaults (tap-act, drag-scroll, no cursor) + `Screen` chrome (BACK + footer buttons) + Home +
  the gesture armed-drag extension + swipe-delete across the 10 delete screens. Lights up every
  list / menu / home / settings screen + delete by touch, with the whole app rendering crisp at
  640×480. HIL-gateable: *navigate the app by touch.*
- **2b:** the ~17 bespoke hand-drawn screens' own `touch()` (maps, meters, live views, modals).

## Next action
Write the **Phase 2a** TDD plan (superpowers:writing-plans) from the locked decisions above, then
build it — crisp, per-screen, do it right. Then 2b, then Phase 3 (on-screen keyboard), Phase 4
(PiSugar battery), Phase 5 (installer) per the overview roadmap.

## Design-exploration note
The Phase 2 layout + gestures were settled against faithful HTML mockups (Home, the WATCH LIST
toggle list, and the IGNORED NETWORKS swipe-to-delete list), rendered with the repo's own
`icons.py` at 2× to match the Cardputer screenshots exactly. The mockups were throwaway; the
decisions they settled are captured above.
