# Niri on Omarchy

Run the [niri](https://github.com/YaLTeR/niri) scrollable-tiling compositor as a
second session on a stock [Omarchy](https://omarchy.org) install, with the
Omarchy shell, themes and keybindings carried over.

> Status: early planning. Nothing here is installable yet.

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

## Scope

| Area | Plan |
|---|---|
| Session | A niri entry at the SDDM login screen, chosen with an optional login theme that adds a session switcher to Omarchy's. Autologin keeps going to Hyprland. |
| Keybindings | Generated from Omarchy's binds, with a reviewed collision map. See [docs/keybindings.md](docs/keybindings.md). |
| Theme | A `theme-set` hook regenerates niri's colors on every `omarchy theme set`. |
| Shell | The Omarchy Quickshell, plus niri backends for workspaces, windows, monitors and keyboard layout. See [docs/shell-compatibility.md](docs/shell-compatibility.md). |
| Stand-ins | Until the upstream shell fixes land: fuzzel, swayosd, swayidle, wlsunset. |
| X11 apps | `xwayland-satellite`, which niri starts automatically. |
| Portals | `xdg-desktop-portal-gnome`, configured for the niri session only. |

## Documents

- [Architecture](docs/architecture.md): the layers and the rules each one follows.
- [Shell compatibility](docs/shell-compatibility.md): what in the Omarchy shell works under niri today.
- [Keybindings](docs/keybindings.md): the collision map between Omarchy and niri.
- [Prior art](docs/prior-art.md): earlier niri-on-Omarchy work.
- [Roadmap](ROADMAP.md)

## License

MIT. See [LICENSE](LICENSE).

## Try it

Early days; expect rough edges.

```sh
sudo pacman -S niri xwayland-satellite xdg-desktop-portal-gnome
git clone https://github.com/bstar/niri-on-omarchy ~/projects/niri-on-omarchy
ln -s ~/projects/niri-on-omarchy ~/.local/share/niri-on-omarchy
```

Then start `~/.config/niri/config.kdl` with:

```kdl
include "/home/YOU/.local/share/niri-on-omarchy/share/niri/omarchy.kdl"
include "/home/YOU/.local/share/niri-on-omarchy/share/niri/autostart.kdl"
```

and add `~/.config/xdg-desktop-portal/niri-portals.conf`:

```ini
[preferred]
default=gnome;gtk
org.freedesktop.impl.portal.Secret=gnome-keyring
```

Omarchy's login screen has no session picker, so install this project's
copy of it, which adds one:

```bash
sudo ~/.local/share/niri-on-omarchy/bin/noa-sddm-theme install
```

At the login screen, press Tab (or click the name under the password box) to
switch between "omarchy" and "niri". SDDM remembers the choice for next time.
`sudo noa-sddm-theme uninstall` puts Omarchy's theme back. Hyprland's files
are never touched.

### Theme colors

To make niri follow `omarchy theme set`, install the theme hook:

```bash
printf '#!/bin/sh\nexec "$HOME/.local/share/niri-on-omarchy/bin/noa-theme-sync"\n' \
  > ~/.config/omarchy/hooks/theme-set.d/50-niri-on-omarchy
chmod +x ~/.config/omarchy/hooks/theme-set.d/50-niri-on-omarchy
```

It rewrites `~/.config/niri/theme.kdl`, so keep your own color changes in
`config.kdl` after the `include "theme.kdl"` line. niri login also runs the
sync, which catches theme changes made from Hyprland.
