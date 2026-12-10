# Architecture

Niri on Omarchy is four layers. Each has one rule about what it may touch.

## 1. Session and config (this project)

- Installs a niri session alongside Hyprland.
- Optional login screen choice on greetd (Omarchy 4.6.0+), installed by
  `bin/noa-login` into `/usr/local/share/niri-on-omarchy/login` (the greeter
  user can't read a home directory). `login/noa-greeter` copies Omarchy's
  `default/splash/ui` into the greeter's runtime dir, applies
  `login/greeter.patch` and runs Omarchy's greeter script against the copy;
  on any failure it execs Omarchy's greeter unchanged.
  `login/noa-login-session` starts Hyprland (Omarchy's `login-session`) or
  `niri-session` and records the choice in
  `/var/lib/niri-on-omarchy/last-session/<user>`, which autologin reuses.
  It also offers every X session with a desktop file in
  `/usr/local/share/xsessions` or `/usr/share/xsessions` (another window
  manager): `noa-greeter` passes their names to the patched login screen,
  and `noa-login-session x-NAME` runs the file's `Exec` through
  `login/noa-xsession`, which starts Xorg on the session's terminal with an
  authority file, reads `~/.xprofile` and stops the server afterwards. One
  that fails within ten seconds is not kept as the last session.
  `login/greetd-config` swaps the two command paths in
  `/etc/greetd/config.toml` and runs as an `ExecStartPre` drop-in, because
  `omarchy-system-login` rewrites that file whole.
- Older login theme for SDDM Omarchy (`sddm/niri-on-omarchy`, installed by
  `bin/noa-sddm-theme`): Omarchy's SDDM theme plus a session switcher. It
  lives in its own theme directory, is selected by
  `/etc/sddm.conf.d/zz-niri-on-omarchy.conf`, and borrows its images from
  Omarchy's theme, so Omarchy's package files stay untouched.
  Omarchy's sessions are found by role (`file`, `name`), because SDDM's
  session model doesn't answer Qt's DisplayRole.
- Owns only niri-specific paths:
  - `~/.config/niri/`
  - `~/.config/xdg-desktop-portal/niri-portals.conf` (never a plain `portals.conf`, which would also apply to Hyprland)
  - systemd user units tied to `niri.service`, never to `graphical-session.target`
- Environment variables go in niri's `environment {}` block, never in
  `~/.config/environment.d`, which applies to every session.

## 2. Generators (this project)

- **Bind translator.** Reads Omarchy's Lua binds (`o.bind("SUPER + D", "Apps
  menu", ...)`) and emits niri `binds {}` entries through a mapping table.
  Binds with no niri meaning are skipped and reported.
- **Theme sync.** `bin/noa-theme-sync` writes `~/.config/niri/theme.kdl` from
  the current theme's `colors.toml`: the active border from
  `hyprland_active_border` (a gradient becomes a niri gradient) or `accent`,
  the inactive border and overview backdrop from `background`. A theme that
  ships its own `niri.kdl` is used as is. The result must pass
  `niri validate` before it replaces the old file, and niri reloads it on
  change. It runs from the `theme-set` hook
  (`~/.config/omarchy/hooks/theme-set.d/50-niri-on-omarchy`) and at niri
  login, for changes made from Hyprland.

## 3. Compositor backends for the shell (this project)

A small service that answers the questions shell widgets ask a compositor:

- workspaces, and which one is focused
- windows, and which one is active
- monitors and their scale
- keyboard layouts

The Hyprland backend is the shell's current behavior, unchanged. The niri
backend reads `niri msg --json event-stream` and calls `niri msg action`.

## 4. Upstream seams (Omarchy shell, offered as PRs)

These are the minimum changes that let the stock shell run outside Hyprland.
Each one is a no-op on Hyprland:

- `Ui/OverlayWindow.qml`: when Hyprland reports no monitor, fall back to the
  Qt screen, instead of never revealing. This currently hides the menu, OSD,
  clipboard, emoji and image pickers, app grid, reminders and Wi-Fi QR.
- `Ui/PopupCard.qml`: a click-outside dismissal fallback when
  `HyprlandFocusGrab` is unavailable.
- Shortcuts: niri binds call the shell's existing IPC (`qs ipc call ...`), so
  no shell change may be needed. To confirm.

Before building anything larger, ask the Omarchy maintainers whether
non-Hyprland support is welcome.

## Development and testing

- Never develop against `/usr/share/omarchy`. Work in a clone of
  `omacom/omarchy`.
- Don't use `omarchy dev link` to test niri work. It repoints the whole
  system, Hyprland included, and reboots. Instead, the niri session sets
  `OMARCHY_PATH` to the checkout and starts that checkout's shell, while
  Hyprland keeps the packaged Omarchy.
- For quick iterations, run niri nested as a window inside Hyprland.
- Before an upstream PR, run Omarchy's `./test/all` and check the change on
  Hyprland.

## Niri backend for bar widgets

Quickshell has no niri module, so `shell/niri/NiriWorkspaces.qml` follows
`niri msg --json event-stream` and offers `workspaceFor`, `occupied`,
`active` and `focus`. A widget loads it with a `Loader` that is active only
when `NIRI_SOCKET` is set, so under Hyprland the file is never read and the
widget doesn't depend on this project being installed. Slots match named
workspaces ("1", "2", ...) first, then unnamed ones by position on the output.
