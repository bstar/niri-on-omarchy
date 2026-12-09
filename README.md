# Niri on Omarchy

Run the [niri](https://github.com/YaLTeR/niri) scrollable-tiling compositor as a
second session on a stock [Omarchy](https://omarchy.org) install, with the
Omarchy shell, themes and keybindings carried over.

> [!WARNING]
> **Experimental.** This is a personal project, used day to day on one
> machine. It patches the Omarchy shell and replaces the login screen, so an
> Omarchy update can break it at any time. When that happens, the login
> screen and the shell fall back to Omarchy's own, and `noa-doctor` shows what
> broke. Use it at your own risk, keep Hyprland as your fallback session, and
> expect rough edges and breaking changes without notice.

Niri on Omarchy is an independent community add-on. It is not part of Omarchy
and is not endorsed by its maintainers.

## Principles

1. **Hyprland is never touched.** The stock Omarchy Hyprland session must
   behave exactly as it does without this add-on installed. Nothing here
   writes to `~/.config/hypr`, Omarchy-owned files, or `/usr/share/omarchy`.
2. **An add-on, not a fork.** Omarchy updates normally. This project follows
   only Omarchy's public surfaces: theme files, `omarchy` commands, hooks and
   the shell's IPC.
3. **Generated, not copied.** The niri keybindings and colors are generated
   from Omarchy's own bind and theme definitions, so they track Omarchy
   updates instead of drifting.
4. **Small seams upstream.** The changes the Omarchy shell needs to run
   outside Hyprland are kept small, safe on Hyprland, and offered upstream.
   Everything niri-specific stays in this project.
5. **Official packages only.** Dependencies come from the Arch repositories.
   The one exception is optional: NiriX's patched niri, built from source
   (see "The niri fork").

## Scope

| Area | Plan |
|---|---|
| Session | An optional Hyprland/niri/NiriX choice on Omarchy's login screen (greetd since Omarchy 4.6.0, SDDM before). Autologin starts the session you used last. |
| Keybindings | Generated from Omarchy's binds, with a reviewed collision map. See [docs/keybindings.md](docs/keybindings.md). |
| Theme | A `theme-set` hook regenerates niri's colors on every `omarchy theme set`. |
| Shell | The Omarchy Quickshell, plus niri backends for workspaces, windows, monitors and keyboard layout. See [docs/shell-compatibility.md](docs/shell-compatibility.md). |
| Stand-ins | Until the upstream shell fixes land: fuzzel, swayosd, swayidle, wlsunset. |
| X11 apps | `xwayland-satellite`, which niri starts automatically. |
| Portals | `xdg-desktop-portal-gnome`, configured for the niri session only. |

## The niri fork

The NiriX session runs a fork of niri, <https://github.com/bstar/niri>:
niri's release plus seven patches, kept in this repository under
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

On this machine that is about 240 of Omarchy's binds on the fork against 184
on stock niri. niri reports the patches it carries in its version string, so
the daemon uses exactly what the running niri has and leaves the rest out.

The fork is optional and safe to try. It installs to
`~/.local/lib/niri-on-omarchy`, next to the distribution's niri package, not
over it. If it is missing or fails to start, NiriX runs the distribution's
niri with the features above left out, and `noa-doctor` says which niri is
running and whether the build matches the patches. Each patch is one branch
in the fork, small and written to be offered to niri upstream; a patch is
dropped here once niri has it.

The patches are GPL-3.0-or-later, like niri. See
[niri/README.md](niri/README.md) and
[Hyprland emulation](docs/hyprland-emulation.md#the-patched-niri).

## Documents

- [Architecture](docs/architecture.md): the layers and the rules each one follows.
- [Shell compatibility](docs/shell-compatibility.md): what in the Omarchy shell works under niri today.
- [Hyprland emulation](docs/hyprland-emulation.md): `noa-hyprd`, which answers Hyprland's IPC from niri.
- [Keybindings](docs/keybindings.md): the collision map between Omarchy and niri.
- [Prior art](docs/prior-art.md): earlier niri-on-Omarchy work.
- [Roadmap](ROADMAP.md)

## License

MIT. See [LICENSE](LICENSE). The niri patches in `niri/patches` are changes to
niri and are GPL-3.0-or-later, like niri; see [niri/README.md](niri/README.md).

## Install

From a checkout:

```sh
sudo pacman -S --needed niri xwayland-satellite xdg-desktop-portal-gnome
git clone https://github.com/bstar/niri-on-omarchy ~/projects/niri-on-omarchy
~/projects/niri-on-omarchy/bin/noa-install --login
```

Or build the Arch package, which puts the project in
`/usr/share/niri-on-omarchy` and the `noa-*` commands on PATH, then run the
per-user setup:

```sh
cd ~/projects/niri-on-omarchy/packaging/arch && makepkg -si
noa-install --login
```

`noa-install` is safe to re-run. It links `~/.local/share/niri-on-omarchy` to
the project, writes a starter `~/.config/niri/config.kdl` and
`~/.config/xdg-desktop-portal/niri-portals.conf` if you have none, generates
`~/.config/niri/theme.kdl`, and adds the theme-set hook below. `--login` (with
sudo) adds a session choice to Omarchy's login screen, which has none.

The login screen then offers three sessions:

| Session | What runs |
|---|---|
| Hyprland | Omarchy, untouched |
| niri | the distribution's niri with this project's binds and the patched shell |
| NiriX | niri with Omarchy's Hyprland config carried over: its binds, window rules and shell behaviour, through [Hyprland emulation](docs/hyprland-emulation.md) |

NiriX works best on niri built with the project's patches (`niri/patches`):
`noa-install --niri` builds it into `~/.local/lib/niri-on-omarchy`, which
takes a Rust toolchain (from Nix if `nix` is installed) and some minutes.
NiriX falls back to the distribution's niri if the build is missing or
doesn't start, and then lacks the scratchpad, pinned windows, release binds
and the shell's global shortcuts. Run `noa-build-niri` again after an
update changes the patches. The niri session never uses the patched build.

On Omarchy 4.6.0 and later (greetd), that is `noa-login install`: the session
name shows under the password field, and a click or F2 switches between
Hyprland, niri and NiriX. Autologin at boot starts whichever you used last. The login
screen is Omarchy's own, copied and patched each time it starts
(`login/greeter.patch`), so it follows Omarchy updates. If an update changes
the login screen so the patch no longer applies, or niri is uninstalled, you
get Omarchy's unpatched login screen and Hyprland, never a broken login; the
reason is in `journalctl -t niri-on-omarchy`. A greetd.service drop-in puts the
two greetd commands back if `omarchy system login` rewrites
`/etc/greetd/config.toml`.

On older Omarchy (SDDM) it installs a copy of Omarchy's SDDM theme with a
session switcher: press Tab or click the name under the password box.

`noa-uninstall` removes the hook, link, cache, the patched niri and the portal file it wrote,
from a Hyprland session. `--login` also puts Omarchy's login screen back and
`--config` deletes `~/.config/niri`. Hyprland's files are never touched, so
there is nothing to restore there.

### After an Omarchy update

Run `noa-doctor`. It changes nothing and checks that:
- the shell patches and the login screen patch still apply;
- the patched shell is the one running, without QML errors;
- greetd still starts this project's login screen and session;
- the niri config validates;
- the patched niri is built from the current patches and is the one running;
- `noa-hyprd` answers and niri has loaded the config it generates;
- no Omarchy command has hit a Hyprland call `noa-hyprd` can't translate.

Against a baseline, it also reports:
- upstream commands that a shim replaces and that have changed;
- Omarchy commands that newly use `hyprctl` or `uwsm`;
- watched config files that something rewrote.

Once you've looked at what it reports, `noa-doctor --accept` records the
current state as the new baseline. To watch more files, list them in
`~/.local/state/niri-on-omarchy/doctor/watch`.

### Theme colors

`noa-install` adds a hook,
`~/.config/omarchy/hooks/theme-set.d/50-niri-on-omarchy`, that runs
`noa-theme-sync` on every `omarchy theme set`. It rewrites
`~/.config/niri/theme.kdl`, so keep your own color changes in `config.kdl`
after the `include "theme.kdl"` line. niri login also runs the sync, which
catches theme changes made from Hyprland.
