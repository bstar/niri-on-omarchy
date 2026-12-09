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

## 3a. Hyprland emulation (`noa-hyprd`)

See [docs/hyprland-emulation.md](docs/hyprland-emulation.md).

- [x] Hyprland's request and event sockets, answered from niri. The real
      `hyprctl` and Quickshell's Hyprland module work against it.
- [x] Lua dispatches (`hl.dsp.focus({...})`), as Omarchy's shell sends them.
- [x] A second session, NiriX, whose shell and commands run against it (the
      signature is set by `noa-launch-shell`, `noa-run` and the generated
      config). The niri session stays as it was, on `shims/hyprctl` and the
      shell patches.
- [ ] NiriX on the SDDM login screen (greetd only for now).
- [x] Lua host, static: run Omarchy's `hyprland.lua` against a stand-in `hl`
      that only records, and report how many binds niri can do
      (`noa-hyprd binds`).
- [x] Generate niri binds, window rules, outputs and workspaces from that
      record (`noa-hyprd binds --kdl`).
- [x] Integration test against a nested niri (`hyprd/tests/nested.py`).
- [x] Install the generated config where niri includes it, and regenerate it
      when Omarchy's config changes (`noa-hyprd --session`).
- [x] Lua host, live: `hl.on`, timers, binds that call Lua, `hyprctl eval`.
- [x] Scratchpad and Quake console, on niri's `hide-window` patch (fork at
      <https://github.com/bstar/niri>, branch `noa`).
- [x] niri patches for release binds, pinned windows, the `idle-inhibit`
      window rule and Hyprland's focus grab and global shortcuts protocols.
- [x] Window groups and Alt+Tab on niri's tabbed columns and window switcher.
- [x] Build the patched niri (`noa-build-niri`, `niri/patches`), run it with
      a fallback to the distribution's (`noa-niri`), `noa-doctor` check.
- [x] First login on the patched niri on real hardware.
- [ ] Focus grab with the shell's popups and the global shortcuts from real
      keys, checked in NiriX.
- [ ] `hyprctl binds`, which the shell asks for at startup.
- [ ] A binary package of the patched niri, so installing needs no Rust
      toolchain.

## 4. Release

- [x] Installer and uninstaller (uninstall leaves Hyprland exactly as before).
- [x] PKGBUILD.
- [ ] CI against the latest Omarchy.
- [ ] Ask the maintainers about the name before going public.
