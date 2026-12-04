# Roadmap

## 0. Groundwork

- [x] Put the author's `~/.config` under git, so any cross-session change is visible.
- [x] Install `niri`, `xwayland-satellite` and `xdg-desktop-portal-gnome` from the Arch repos.
- [x] Run niri nested inside Hyprland and start the stock Omarchy shell in it.
      Confirm the [shell compatibility](docs/shell-compatibility.md) findings.

## 1. Usable session

- [x] Shared defaults (`share/niri/omarchy.kdl`, `autostart.kdl`) and a
      personal `config.kdl` from the [keybinding map](docs/keybindings.md),
      with named workspaces tied to monitors.
- [x] Export a per-login `OMARCHY_SESSION_ID` (`bin/noa-launch-shell`).
- [x] `niri-portals.conf`.
- [ ] systemd user units bound to `niri.service`, if any are needed.
- [x] hyprctl stand-in for Omarchy's read-only queries (monitors, windows, keyboards).
- [ ] Stand-ins: swayidle, wlsunset.
- [x] Login theme with a session switcher (`bin/noa-sddm-theme`).
- [ ] Log into niri from SDDM; confirm the Hyprland session is unchanged.
- [x] Session choice on the greetd login screen of Omarchy 4.6.0 (`bin/noa-login`).
- [ ] Log into niri from the greetd login screen; check autologin follows the last choice.

## 2. Generators

- [ ] Bind translator: Omarchy Lua binds to niri KDL.
- [x] Theme sync hook, validated with `niri validate`.

## 3. Shell

- [ ] Compositor service with Hyprland and niri backends.
- [x] Port a workspace widget to it (`shell/niri/NiriWorkspaces.qml`, loaded by
      the widget only under niri).
- [ ] Ask the Omarchy maintainers about non-Hyprland seams.
- [x] Patched shell for the niri session (`bin/noa-build-shell`), with the
      overlay fix, so the Omarchy menus work.
- [ ] Upstream PRs: overlay fallback, popup dismissal fallback, a session
      switcher in Omarchy's SDDM theme (its `sessionIndex` asks the session
      model for DisplayRole, which SDDM doesn't provide, so it never finds
      the uwsm session and falls back to the last one used).

## 4. Release

- [x] Installer and uninstaller (uninstall leaves Hyprland exactly as before).
- [x] PKGBUILD.
- [ ] CI against the latest Omarchy.
- [ ] Ask the maintainers about the name before going public.
