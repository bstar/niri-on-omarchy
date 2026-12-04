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
| bar | Blur sync. Tray menus don't close on an outside click (`HyprlandFocusGrab`). |
| notifications | Monitor choice falls back to a default. No fullscreen detection. |
| media | Playback and control work. Its popup and keyboard shortcuts don't. |
| lock | Uses the standard session-lock protocol, so it should work. Has Hyprland-specific failsafe logic; needs testing. |

### Hyprland-only

- idle (listens to Hyprland events): use swayidle
- night light (drives hyprsunset): use wlsunset
- remote session, monitor panel, dock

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
- **The bar never draws**, with the stock config (throwaway `HOME` holding
  only Omarchy's default `shell.json`) as well as with a user config full of
  third-party plugins. So this is in the core shell, not in plugins. The
  background layer does paint (black with no wallpaper set); the stock run
  also created the `omarchy-dock` layer.
- Cause not found yet. Leads: the bar is a full-screen transparent `Top`
  layer with an input mask on the strip (`implicitHeight: screen.height`),
  and its visibility hangs on `cutoutPending` and `Hyprland.monitorFor`.
  Next step: run the checkout's shell under niri with logging added around
  `barWindow.visible` and the strip's geometry.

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
- With the real shell running, the nested shell can't register polkit or
  notifications (already owned). Expected; not a niri problem.
