# Roadmap

## 0. Groundwork

- [x] Put the author's `~/.config` under git, so any cross-session change is visible.
- [x] Install `niri`, `xwayland-satellite` and `xdg-desktop-portal-gnome` from the Arch repos.
- [x] Run niri nested inside Hyprland and start the stock Omarchy shell in it.
      Confirm the [shell compatibility](docs/shell-compatibility.md) findings.

## 1. Usable session

- [ ] Hand-written `config.kdl` from the [keybinding map](docs/keybindings.md),
      with named workspaces tied to monitors.
- [ ] Export a per-login `OMARCHY_SESSION_ID` (else the login cover never lifts).
- [ ] `niri-portals.conf`, and systemd user units bound to `niri.service`.
- [ ] Stand-ins: fuzzel, swayosd, swayidle, wlsunset.
- [ ] Log into niri from SDDM; confirm the Hyprland session is unchanged.

## 2. Generators

- [ ] Bind translator: Omarchy Lua binds to niri KDL.
- [ ] Theme sync hook, validated with `niri validate`.

## 3. Shell

- [ ] Compositor service with Hyprland and niri backends.
- [ ] Port a workspace widget to it.
- [ ] Ask the Omarchy maintainers about non-Hyprland seams.
- [ ] Upstream PRs: overlay fallback, popup dismissal fallback.

## 4. Release

- [ ] Installer and uninstaller (uninstall leaves Hyprland exactly as before).
- [ ] PKGBUILD.
- [ ] CI against the latest Omarchy.
- [ ] Ask the maintainers about the name before going public.
