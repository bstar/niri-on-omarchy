# Niri on Omarchy

Run the [niri](https://github.com/niri-wm/niri) scrollable-tiling compositor
as an extra session on a stock [Omarchy](https://omarchy.org) install, with
the Omarchy shell, themes, menus and keybindings carried over. Hyprland stays
installed and untouched, one choice away at the login screen.

[![CI](https://github.com/bstar/niri-on-omarchy/actions/workflows/ci.yml/badge.svg)](https://github.com/bstar/niri-on-omarchy/actions/workflows/ci.yml)
[![License: MIT](https://img.shields.io/badge/license-MIT-blue.svg)](LICENSE)

> [!WARNING]
> **Experimental.** This is a personal project, used day to day on one
> machine. It patches a copy of the Omarchy shell and adds a session choice
> to the login screen, so an Omarchy update can break it at any time. When
> that happens the login screen and the shell fall back to Omarchy's own, and
> `noa-doctor` shows what broke. Keep Hyprland as your fallback session, and
> expect rough edges and breaking changes without notice.

Niri on Omarchy is an independent community add-on. It is not part of Omarchy
or niri and is not endorsed by their maintainers.

## Contents

- [What you get](#what-you-get)
- [Sessions](#sessions)
- [Requirements](#requirements)
- [Install](#install)
- [After an Omarchy update](#after-an-omarchy-update)
- [Uninstall](#uninstall)
- [How it works](#how-it-works)
- [The niri fork](#the-niri-fork)
- [Commands](#commands)
- [Design principles](#design-principles)
- [Documentation](#documentation)
- [Contributing](#contributing)
- [License](#license)

## What you get

- **niri next to Hyprland.** A session choice on Omarchy's login screen.
  Autologin starts whichever session you used last.
- **The Omarchy shell.** The same bar, menus, notifications, launcher and
  plugins, running under niri.
- **Omarchy's themes.** `omarchy theme set` recolors niri along with
  everything else.
- **Omarchy's keybindings.** Either a set written for niri, or Omarchy's own
  Hyprland config translated as it stands (see [Sessions](#sessions)).
- **A health check.** `noa-doctor` reports what an Omarchy update changed
  underneath the project, and changes nothing itself.
- **A clean way out.** `noa-uninstall` removes everything the project wrote.
  Hyprland's files are never touched, so there is nothing to restore.

## Sessions

With the session choice installed, the login screen offers three sessions. A
click on the session name or F2 switches between them.

| Session | Compositor | Keybindings and window rules | Hyprland calls from the shell and scripts |
|---|---|---|---|
| **Hyprland** | Hyprland | Omarchy's | Hyprland |
| **niri** | the distribution's niri | this project's niri binds, plus your own | a small `hyprctl` stand-in and niri backends in the shell |
| **Niri on Omarchy** | niri with this project's patches | the same, plus Omarchy's Hyprland config translated to niri | `noa-hyprd`, which answers Hyprland's IPC from niri |

Pick **niri** for niri as it is, with Omarchy's look. Pick **Niri on Omarchy** for the
closest match to the Hyprland session: Omarchy's binds, window rules,
scratchpad, and shell plugins written against Hyprland all work unchanged.

Other window managers can sit on the same login screen. Every X session with
a desktop file in `/usr/local/share/xsessions` or `/usr/share/xsessions` is
offered after the three, under its `Name`, and started on an X server of its
own (`xorg-server` has to be installed). These are not Omarchy sessions:
nothing of this project or of Omarchy's shell runs in them. `~/.xprofile` is
read first, for `xrandr` and the like.

## Requirements

- Omarchy, with its Hyprland session working. Omarchy 4.6.0 or later (greetd
  login screen) is what this is used on. On older Omarchy (SDDM) the same
  three sessions are offered, but Niri on Omarchy there is untested.
- niri 26.04 or later, from the Arch repositories.
- Optional: `gammastep`, for Omarchy's night light.
- To build Niri on Omarchy's patched niri yourself, rather than download it: `git`,
  and a Rust toolchain from [Nix](https://nixos.org) or the `rust` package.

## Install

From a checkout:

```sh
sudo pacman -S --needed niri xwayland-satellite xdg-desktop-portal-gnome lua
git clone https://github.com/bstar/niri-on-omarchy ~/projects/niri-on-omarchy
~/projects/niri-on-omarchy/bin/noa-install --login
```

Or as an Arch package, which puts the project in
`/usr/share/niri-on-omarchy` and the `noa-*` commands on `PATH`. Each user
then runs the per-user setup once:

```sh
cd ~/projects/niri-on-omarchy/packaging/arch && makepkg -si
noa-install --login
```

Niri on Omarchy uses a patched niri (optional). Fetch the build this project's CI
publishes, or build it yourself, which takes some minutes and a Rust
toolchain:

```sh
noa-build-niri --download    # prebuilt, x86_64
noa-install --niri           # or build from source
```

Then log out and choose a session.

### What the installer does

`noa-install` is safe to re-run. It:

- links `~/.local/share/niri-on-omarchy` to the project;
- writes a starter `~/.config/niri/config.kdl` and
  `~/.config/xdg-desktop-portal/niri-portals.conf`, if you have none;
- generates `~/.config/niri/theme.kdl` from the current Omarchy theme and
  adds a `theme-set` hook that keeps it current;
- points `niri.service` at `noa-niri` with a user drop-in.

With `--login` (asks for sudo) it adds the session choice to Omarchy's login
screen. The login screen is Omarchy's own, copied and patched each time it
starts, so it follows Omarchy updates. If the patch stops applying, or niri is
uninstalled, you get Omarchy's unpatched login screen and Hyprland, never a
broken login; the reason is in `journalctl -t niri-on-omarchy`.

With `--niri` it builds niri with the project's patches into
`~/.local/lib/niri-on-omarchy`. See [The niri fork](#the-niri-fork).

### Your own configuration

`~/.config/niri/config.kdl` is yours. It includes the project's defaults and
the generated theme; anything you put after the includes wins. Keep color
changes there rather than in `theme.kdl`, which is rewritten on every theme
change.

## After an Omarchy update

Run `noa-doctor`. It changes nothing and checks that:

- the shell patches and the login screen patch still apply;
- the patched shell is the one running, without QML errors;
- greetd still starts this project's login screen and session;
- the niri config validates;
- the patched niri is built from the current patches and is the one running;
- `noa-hyprd` answers and niri has loaded the config it generates (Niri on Omarchy);
- no Omarchy command has hit a Hyprland call that can't be translated.

Against a recorded baseline it also reports Omarchy commands that newly use
`hyprctl` or `uwsm`, upstream commands that a stand-in replaces and that have
changed, and watched config files that something rewrote. `noa-doctor
--accept` records the current state as the new baseline. To watch more
files, list them in `~/.local/state/niri-on-omarchy/doctor/watch`.

Run `noa-build-niri` (or `noa-build-niri --download`) again when an update
to this project changes the niri patches; `noa-doctor` tells you when the build is out of date.

## Uninstall

From a Hyprland session:

```sh
noa-uninstall            # the hook, link, caches, patched niri, portal file
noa-uninstall --login    # also put Omarchy's login screen back
noa-uninstall --config   # also delete ~/.config/niri
```

## How it works

| Area | Approach |
|---|---|
| Session | A patched copy of Omarchy's login screen offers the choice (greetd since Omarchy 4.6.0, SDDM before). |
| Shell | A patched copy of the installed Omarchy shell, rebuilt when Omarchy updates, with niri backends for workspaces, windows, monitors and keyboard layout. If a patch stops applying, the stock shell runs instead. See [Shell compatibility](docs/shell-compatibility.md). |
| Keybindings | A niri bind set that mirrors Omarchy's, with a reviewed collision map. See [Keybindings](docs/keybindings.md). |
| Theme | A `theme-set` hook regenerates niri's colors on every `omarchy theme set`, and at niri login. |
| Hyprland emulation (Niri on Omarchy) | `noa-hyprd` serves Hyprland's request and event sockets from niri's state, so the real `hyprctl`, Omarchy's scripts and Quickshell's Hyprland module work. It also runs Omarchy's `hyprland.lua` against a stand-in and writes the binds and window rules it finds as niri config, again whenever that config changes. See [Hyprland emulation](docs/hyprland-emulation.md). |
| Idle and night light | Omarchy's idle service works as it is; its screen-off request is turned into niri's. Night light runs through a `hyprsunset` stand-in that tints with `gammastep` (optional package). |
| X11 apps | `xwayland-satellite`, which niri starts automatically. |
| Portals | `xdg-desktop-portal-gnome`, configured for the niri sessions only. |

## The niri fork

The Niri on Omarchy session runs a fork of niri, <https://github.com/bstar/niri>:
niri's release plus eight patches, kept in this repository under
`niri/patches` and built from source by `noa-build-niri`. The plain niri
session runs the distribution's niri and never uses the fork.

Stock niri can already do most of what Omarchy's Hyprland config asks for.
The fork adds the parts that have no counterpart in niri, so Omarchy's own
config, shell and plugins run unchanged instead of being rewritten for niri:

| With the fork | Patch |
|---|---|
| The scratchpad and the Quake-style console | `hide-window` |
| Push-to-talk and other binds that run when a key is released | `release-binds` |
| Pinned windows: picture-in-picture, the webcam, Omarchy's pop-out | `pin-window` |
| Games and video players keep the screen awake, as their Hyprland rules say | `idle-inhibit` |
| Shell popups and the dock menu close on a click outside, with no shell patch | `focus-grab` |
| Menus, panels, volume and brightness keys reach the shell directly, without starting a process per key press | `global-shortcuts` |
| The windows behind the scratchpad and the console are dimmed | `dim-behind` |

On the author's setup that is about 240 of Omarchy's binds on the fork
against 184 on stock niri. niri reports the patches it carries in its version
string, so the daemon uses exactly what the running niri has and leaves the
rest out.

The fork is optional and safe to try:

- It installs to `~/.local/lib/niri-on-omarchy`, next to the distribution's
  niri package, not over it.
- If it is missing or fails to start, Niri on Omarchy runs the distribution's niri with
  the features above left out.
- `noa-doctor` says which niri is running and whether the build matches the
  patches.
- Each patch is one branch in the fork, small and written to be offered to
  niri upstream. A patch is dropped here once niri has it.

## Commands

| Command | Purpose |
|---|---|
| `noa-install` | Per-user setup. `--login` adds the session choice, `--niri` builds the patched niri. |
| `noa-uninstall` | Remove what `noa-install` wrote. |
| `noa-doctor` | Read-only health check. `--accept` records a new baseline. |
| `noa-login` | Install or remove the session choice on the greetd login screen (run with sudo). |
| `noa-build-niri` | Build niri with the project's patches. `--download` fetches the published build instead; `--check` reports whether the installed one is current. |
| `noa-rebase-niri <tag>` | Move the niri patches to a new niri release, from a checkout of the fork. |
| `noa-niri` | The niri the session runs: patched in Niri on Omarchy, the distribution's otherwise. Takes any niri subcommand. |
| `noa-hyprd` | The Hyprland emulation daemon. `noa-hyprd binds` reports how Omarchy's binds translate. |
| `noa-theme-sync` | Regenerate `~/.config/niri/theme.kdl` from the current Omarchy theme. |

## Design principles

1. **Hyprland is never touched.** The stock Omarchy Hyprland session must
   behave exactly as it does without this add-on installed. Nothing here
   writes to `~/.config/hypr`, Omarchy-owned files, or `/usr/share/omarchy`.
2. **An add-on, not a fork of Omarchy.** Omarchy updates normally. This
   project follows only Omarchy's public surfaces: theme files, `omarchy`
   commands, hooks and the shell's IPC.
3. **Generated, not copied.** The niri keybindings and colors are generated
   from Omarchy's own bind and theme definitions, so they track Omarchy
   updates instead of drifting.
4. **Small seams upstream.** The changes the Omarchy shell and niri need are
   kept small and written to be offered upstream. Everything specific to this
   project stays in this project.
5. **Official packages only.** Dependencies come from the Arch repositories.
   The one exception is optional: Niri on Omarchy's patched niri, built from source.
6. **Fail back, not over.** When a patch stops applying or a component fails
   to start, the session falls back to the stock piece and says why in the
   journal.

## Documentation

- [Architecture](docs/architecture.md): the layers and the rules each one follows.
- [Shell compatibility](docs/shell-compatibility.md): what in the Omarchy shell works under niri.
- [Hyprland emulation](docs/hyprland-emulation.md): `noa-hyprd`, the generated niri config and the patched niri.
- [Keybindings](docs/keybindings.md): the collision map between Omarchy and niri.
- [Prior art](docs/prior-art.md): earlier niri-on-Omarchy work.
- [Roadmap](ROADMAP.md): what is done and what is next.

## Contributing

Issues and pull requests are welcome. The project is developed against one
machine, so reports from other hardware and Omarchy versions are especially
useful; include the output of `noa-doctor`.

Before sending a change, run the tests. They use a made-up niri state, so
they run anywhere and never touch your session:

```sh
PYTHONPATH=hyprd python3 -m unittest discover -s hyprd/tests
```

`hyprd/tests/nested.py` runs the daemon against a niri nested in a window;
see the top of the file. Never test compositor actions against the niri you
are logged into. `hyprd/tests/omarchy.sh` checks the generated config and the
shell patches against the Omarchy you have installed. CI runs all three, the
last one daily against the latest Omarchy.

Changes to niri itself go to the [fork](https://github.com/bstar/niri), one
branch per patch, and are exported to `niri/patches` with `git format-patch`.

## License

[MIT](LICENSE).

The patches in `niri/patches` are changes to niri and are licensed like niri,
GPL-3.0-or-later; see [niri/README.md](niri/README.md).
