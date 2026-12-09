# Shell compatibility

What in the Omarchy shell is expected to work under niri. Based on reading
the shell source (quickshell 0.3.2, Omarchy shell as of December 2026) for
Hyprland calls. Partly confirmed by a nested run (see "Nested test results"
below); the rest is still from reading the source.

Quickshell has built-in Hyprland and i3/Sway modules, and a generic
`WindowManager` (ext-workspace) module. It has no niri module.

## Built-in plugins

### Should work (no Hyprland dependency)

- polkit (the password prompt for `pkexec`)
- background, battery, agents
- panels: audio, network, Bluetooth, power, clock, weather, Tailscale,
  Dropbox, speedtest, disk speedtest, Elsewhen

### Load but never show

They open in `Ui/OverlayWindow.qml`, which waits for a Hyprland monitor
before revealing:

- menu, OSD, clipboard, emojis, image picker, reminders, Wi-Fi QR, app grid

### Partly working

| Plugin | Missing under niri |
|---|---|
| bar | Blur sync. |
| notifications | Shows on the focused output (patch 0003). Clicking one focuses its window (patch 0005). Output, corner and edge margin are configurable (patch 0006). No fullscreen detection. |
| media | Playback and control work. Its popup and keyboard shortcuts don't. |
| lock | Uses the standard session-lock protocol, so it should work. Has Hyprland-specific failsafe logic; needs testing. |

### Hyprland-only

- remote session, monitor panel, dock

### Idle and night light

The idle service times out on the standard idle protocol, which niri has, and
then runs Omarchy's own lock, screensaver and screen-off commands. Screen off
and on are a Hyprland dispatch (`hl.dsp.dpms`); `shims/hyprctl` and
`noa-hyprd` turn it into niri's `power-off-monitors` and `power-on-monitors`.

Night light drives `hyprsunset`, which tints through a protocol only
Hyprland has. `shims/hyprsunset` stands in for it in both niri sessions: it
answers the same requests (`hyprctl hyprsunset temperature 4000`, `identity`,
`gamma`) and runs `gammastep` to do the tinting over the gamma control
protocol. Install it with `sudo pacman -S --needed gammastep`; without it the
night light toggle does nothing. Unlike Hyprland's, the tint shows in
screenshots and screen recordings.

## Shell core

- `shell.qml` imports `Quickshell.Hyprland`. Without Hyprland the module is
  expected to warn and leave its objects empty, but this needs a real run.
- Keybindings reach the shell as Hyprland global shortcuts. Under niri they
  must use the shell's IPC handlers instead.
- `Commons/Style.qml` reads gaps and rounding with `hyprctl getoption`, so it
  falls back to defaults.

## Third-party plugin patterns

From one real setup's third-party plugins:

| Pattern | Example | Fix |
|---|---|---|
| `Hyprland.workspaces` and `hyprctl dispatch` | workspace widget | compositor backend |
| `hyprctl clients`, `activewindow`, `dispatch` | window-aware widgets | `niri msg --json windows`, `focus-window --id` |
| `hyprctl switchxkblayout` | keyboard layout widget | `niri msg action switch-layout` |
| Omarchy's Hyprland monitor scripts | monitor panel | `niri msg outputs`, `niri msg output` |
| `ToplevelManager` (wlr-foreign-toplevel) | active window | works as-is |

## Nested test results

niri 26.04 nested in Hyprland (winit backend), Omarchy shell from
`/usr/share/omarchy/shell`, December 2026.

Confirmed:

- The shell starts under niri with no QML errors. `Quickshell.Hyprland`
  warns about the missing `HYPRLAND_INSTANCE_SIGNATURE` and carries on.
- Every `GlobalShortcut` warns that `hyprland_global_shortcuts_v1` is missing
  (32 of them), so shortcuts must come from niri binds calling IPC.
- The bar, background and notification layer surfaces are created
  (`niri msg layers` lists `omarchy-bar`, `omarchy-background`,
  `omarchy-notifications`), and the bar reserves its strip.
- **Blank screen, solved.** The bar draws fine; it was hidden under the
  login cover from `services/BackgroundIntro.qml`, a full-screen black
  `Overlay` layer (namespace `omarchy-background`) that fades out once a new
  login has been recorded. A login counts as recorded when
  `~/.local/state/omarchy/background-intro.session-id` matches
  `OMARCHY_SESSION_ID`, falling back to `HYPRLAND_INSTANCE_SIGNATURE`.
  `omarchy-theme-bg-boot-intro` writes that file, but exits early when
  neither variable is set. Under niri neither is set, so the cover stays up
  for good unless the wallpaper service reports ready.
- **Fix (this project, no upstream change):** the niri session exports a
  fresh `OMARCHY_SESSION_ID` per login in niri's `environment {}` block.
  Confirmed nested: with it set, the cover drops to the `Bottom` layer and
  the stock bar renders (workspaces, clock, tray, indicators).
- Possible upstream nicety: a timeout on the startup cover, so a missing
  session ID can't blank the desktop.

- `bin/noa-launch-shell` starts the shell with that session ID (derived from
  niri's socket, so one per login) and supervises it with `niri msg` instead
  of `hyprctl`. Confirmed nested with a real user config: no cover, and all
  twenty named workspaces created.
- A third-party bar can have its own monitor checks. A bar can show its full
  layout only on one named output, so a nested window
  (output `winit`) can't show it. Third-party plugins have to be checked in
  a real login.

Testing gotchas:

- The shell reads `$HOME/.config/omarchy`, not `$XDG_CONFIG_HOME`
  (`shell.qml`, `Bar.qml`, `Background.qml`, `Color.qml`). A stock-config test
  needs a throwaway `HOME`. Honouring `XDG_CONFIG_HOME` is a candidate upstream
  seam.
- Unset `HYPRLAND_INSTANCE_SIGNATURE` and `HYPRLAND_CMD` before starting a
  nested shell, or it will talk to the real Hyprland.
- Set `QT_QPA_PLATFORM=wayland` and the nested `WAYLAND_DISPLAY`. If the
  socket is gone, Qt falls back to xcb and aborts.
- Keep the nested niri window on a visible Hyprland workspace. On a hidden
  one it stops rendering, Hyprland reports it as not responding, and
  `niri msg action screenshot-screen` hangs.
- The shell records each login in
  `~/.local/state/omarchy/background-intro.session-id`. A nested test with
  the real `HOME` overwrites it; back it up and restore it afterwards.
- Leave `autostart.kdl` out of nested test configs. Its
  `dbus-update-activation-environment` would push the nested display into
  the running session.
- With the real shell running, the nested shell can't register polkit or
  notifications (already owned). Expected; not a niri problem.

## First real login (December 2026)

Logged into niri from SDDM through the session switcher, on two monitors:

- niri started with the shipped config. Named workspaces 1–10 are on the first
  monitor and 11–20 on the second.
- `noa-launch-shell` started the shell and recorded the login
  (`niri-wayland-1.<pid>`), so the login cover lifted.
- xwayland-satellite, udiskie and the polkit agent all started.
- On a real output the custom bar shows its full layout, with the clock and
  status widgets. The workspace section is empty, since it only knows
  Hyprland (`quickshell.hyprland.ipc: ServerNotFoundError`).

## Patched shell

The niri session runs a patched copy of the installed shell, built by
`bin/noa-build-shell` into `~/.cache/niri-on-omarchy/shell/<key>` on each
launch. The key covers the installed shell and the patches, so an Omarchy
update rebuilds it. If a patch stops applying, the session falls back to the
stock shell and logs it to the journal under `niri-on-omarchy`.
`OMARCHY_PATH` is unchanged, and the shell names its IPC socket from it, so
`omarchy-menu` and `omarchy-shell` reach the copy as usual. Plugins still
load from `/usr/share/omarchy/shell/plugins`; only shared files such as
`Ui/` and `Commons/` come from the copy.

| Patch | Fixes |
|---|---|
| `files/Commons/Compositor.qml`, `0001-compositor-singleton` | A `Compositor` singleton: which compositor is running, and the focused output (from niri's event stream under niri). |
| `0002-overlay-without-hyprland` | `OverlayWindow` no longer waits for a Hyprland monitor, so the menus, OSD, clipboard, emoji picker and other overlays show under niri. |
| `0003-plugins-and-focus-without-hyprland` | Built-in plugins load from the patched copy, so patches reach them. Notifications and the laptop brightness keys use the focused output from `Compositor`. |
| `0004-popups-dismiss-without-hyprland` | Bar popups (tray, tray menus, widget cards) close on a click outside the shell through a standard xdg-popup grab instead of `HyprlandFocusGrab`. |
| `0005-notification-focus-without-hyprland` | Clicking a notification focuses the sender's window: notifications match windows from niri's window list (`Compositor.niriWindows`, kept from niri's event stream) and focus them with `niri msg action focus-window`. |
| `0006-notification-placement` | Notifications can be pinned to one output, set in the bottom-right corner and kept further from the edges, from niri's `environment {}` block: `NOA_NOTIFICATIONS_OUTPUT` (an output name; unset follows focus, and a disconnected output falls back to focus), `NOA_NOTIFICATIONS_CORNER` (`top-right` or `bottom-right`) and `NOA_NOTIFICATIONS_MARGIN` (extra pixels from the right and bottom edges, to clear window borders). |

Each patch is written to go upstream as is; drop it once it lands.

## Hyprland calls

There are two niri sessions at the login screen. In **niri**, the shell runs
on the niri backends and patches above, and `shims/hyprctl` answers the
calls listed below. In **Niri on Omarchy**:

The shell runs with the `HYPRLAND_INSTANCE_SIGNATURE` of `noa-hyprd`
([Hyprland emulation](hyprland-emulation.md)), so `hyprctl`, Quickshell's
Hyprland module and Omarchy's scripts get answers from niri. `noa-launch-shell`
sets it for the shell and everything it starts, and niri's `environment {}`
block in the generated config sets it for commands run from binds. With it
set, `Compositor.hyprland` is true and the shell takes its Hyprland code
paths; `NOA_FOCUS_GRAB` tells it whether niri has the focus-grab protocol.

If the daemon doesn't start, the shell runs without the signature, on the
niri backends and patches above, and `hyprctl` fails as it does with no
Hyprland running.

`shims/omarchy-system` and `shims/omarchy-restart-shell` stay: they replace
commands that go through `uwsm` or relaunch the shell from `$OMARCHY_PATH`,
which no Hyprland emulation fixes.

## hyprctl stand-in (niri session)

`shims/hyprctl` answers a fixed list of calls from `niri msg --json`. With
`HYPRLAND_INSTANCE_SIGNATURE` set, as in Niri on Omarchy, it runs the real `hyprctl`.

| Call | Answered from | Used by |
| --- | --- | --- |
| `monitors [all] -j` | `niri msg outputs`, `workspaces` | focused-monitor and brightness scripts, monitor panel |
| `workspaces -j`, `activeworkspace -j` | `niri msg workspaces` | scripts |
| `clients -j`, `activewindow -j` | `niri msg windows` (address is `0x` + window id) | launch-or-focus scripts |
| `devices -j` | `niri msg keyboard-layouts` | keyboard layout widget |
| `switchxkblayout <kb> next\|prev\|<n>` | `niri msg action switch-layout` | keyboard layout widget |
| `keyword monitor <name>,disable` / `<name>,...` | `niri msg output <name> off\|on` | monitor panel |
| `dispatch focuswindow address:0x<id>` | `niri msg action focus-window --id` | scripts |

Everything else exits 1. Not covered: monitor scaling (`hyprctl eval`),
`hyprctl binds`, and the shell's rounding and gap sync (`getoption`; the
shell's defaults of 0 and 5 suit niri).

## omarchy-restart-shell stand-in

`omarchy update` restarts the shell before running migrations, so a
migration can put a newly shipped widget on the bar. Omarchy's
`omarchy-restart-shell` looks for the shell at `$OMARCHY_PATH/shell` and
relaunches it through `hyprctl`, so under niri it restarts nothing. The niri
shell, built from the Omarchy installed before the update, keeps answering,
and the migration fails with "<widget> is not a known widget".
`shims/omarchy-restart-shell` stops `noa-launch-shell` and its shell, spawns
`noa-launch-shell` again through niri (which rebuilds the patched shell against
the new Omarchy) and waits until it answers. Outside niri it runs Omarchy's.
The terminal keybind goes through `noa-run`, so an update started from a
terminal finds it too.

A bar hidden under a fullscreen window needs no help: niri draws fullscreen
windows above the top layer and gives them its input.
