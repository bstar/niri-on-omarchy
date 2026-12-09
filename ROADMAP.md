# Roadmap

## What is next

The open work, in the order it is planned. Each item is also a checkbox in
its section below.

1. **CI against Omarchy.** A scheduled job against the latest Omarchy
   package, so an Omarchy update that breaks the generated config or the
   shell patches is noticed before a login does. The nested-niri integration
   test, where a runner can show a window.
2. **Real-hardware checks in NiriX.** Focus grab on the shell's popups and
   the global shortcuts from real keys. These need a person at the keyboard.
3. **Scratchpad finish.** Dim behind the scratchpad and the console; a 10
   pixel gap between two scratchpad windows instead of 20.
4. **NiriX on SDDM.** The greetd login screen has it; the SDDM theme doesn't.
5. **Keeping the fork current.** A script that rebases the patch branches
   onto a new niri release, re-exports `niri/patches` and builds, and a check
   in `noa-doctor` for a niri newer than the patches.
6. **A binary package of the patched niri**, built in CI from the fork, so
   NiriX installs without a Rust toolchain.
7. **Upstream.** Offer the shell fixes to Omarchy (overlay fallback, popup
   dismissal, the SDDM session switcher) and the patches to niri, the small
   ones first (release binds, the `idle-inhibit` rule). Ask the Omarchy
   maintainers about the name.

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
- [x] Idle and night light: screen off and on for Omarchy's idle service, and
      a `hyprsunset` stand-in on `gammastep` (`shims/hyprsunset`).
- [ ] An idle timeout through to lock and screen-off, and the night light
      toggle, watched on real hardware in both sessions.
- [x] Login theme with a session switcher (`bin/noa-sddm-theme`).
- [ ] Log into niri from SDDM; confirm the Hyprland session is unchanged.
- [x] Session choice on the greetd login screen of Omarchy 4.6.0 (`bin/noa-login`).
- [ ] Log into niri from the greetd login screen; check autologin follows the last choice.

## 2. Generators

- [x] Bind translator: Omarchy Lua binds to niri KDL (`noa-hyprd binds --kdl`,
      section 3a).
- [x] Theme sync hook, validated with `niri validate`.

## 3. Shell

- [x] Compositor service with Hyprland and niri backends: superseded by
      `noa-hyprd`, which gives the shell its Hyprland backend on niri.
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
- [x] `hyprctl binds`, so Omarchy's keybindings menu lists the session's binds.
- [ ] A binary package of the patched niri, so installing needs no Rust
      toolchain.
- [ ] Dimming behind the scratchpad and console; Hyprland's gap between
      scratchpad windows.
- [ ] A script to rebase the patches onto a new niri release, and a
      `noa-doctor` check for a niri newer than the patches.
- [ ] Offer the patches to niri.

## 4. Release

- [x] Installer and uninstaller (uninstall leaves Hyprland exactly as before).
- [x] PKGBUILD.
- [x] CI on every push: unit tests, script syntax, the shared niri config,
      and the niri patches against their base release.
- [ ] CI against the latest Omarchy.
- [ ] Ask the maintainers about the name (the repository is already public).
