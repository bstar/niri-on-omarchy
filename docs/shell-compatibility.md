# Shell compatibility

What in the Omarchy shell is expected to work under niri. Based on reading
the shell source (quickshell 0.3.2, Omarchy shell as of December 2026) for
Hyprland calls. **Not yet confirmed by running it under niri.**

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
