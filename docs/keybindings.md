# Keybindings

Hyprland and niri never run at the same time, so their binds can't conflict
technically. The risk is muscle memory: a key that is harmless in Omarchy
doing something drastic in niri.

This map compares one user's previous niri config (ported from i3) with the
Omarchy defaults plus that user's Hyprland overrides. It is the seed for the
bind translator's mapping table.

## Must change

| Key | Old niri | Omarchy | Decision |
|---|---|---|---|
| Super+Shift+E | quit niri | Email | Quit moves to Super+Ctrl+Shift+E. |
| Super+Shift+R | quit niri | (free) | Drop. niri reloads its config live. |
| Super+M | maximize column | minimize to dock | Use for maximize (niri has no dock), or move. |
| Super+1–0 | workspace N on the focused monitor | desktops 1–10 on the main monitor | Named workspaces tied to monitors, to match Omarchy. |
| Super+Alt+1–0 | (none) | desktops 11–20 on the second monitor (user override) | Same as above. |
| Super+Shift+Space | toggle floating | toggle bar | Also bind Super+T to floating, as in Omarchy. |

## Same meaning in both

| Key | Action |
|---|---|
| Super+Q, Super+W | close window |
| Super+F | fullscreen |
| Super+Return | terminal |
| Super+D | app launcher |
| Super+Tab | next workspace |
| Super+Shift+1–0 | move window to workspace |
| Super+Minus / Super+Equal | narrower / wider |
| Super+Shift+Minus / Super+Shift+Equal | shorter / taller |
| Super+Alt+H / Super+Alt+L | left / right monitor |
| Print | screenshot |

## Different, but harmless

| Key | Old niri | Omarchy |
|---|---|---|
| Super+J / Super+K | focus down / up | toggle split / keybindings |
| Super+Space | overview | Omarchy menu |
| Super+\` | previous workspace | Quake console |
| Super+Shift+/ | hotkey overlay | passwords |
| Super+Shift+, | shorter preset height | dismiss notifications |
| Super+Escape | lock (swaylock) | system menu |
| Alt+Print | window screenshot | screen recording |

## Free in both

Super+H, Super+L (the user had unbound Super+L in Hyprland),
Super+Shift+H/J/K/L, Super+R, Super+[ and ], and the Ctrl+Alt+arrow MPD keys.

## What the shipped config does

`share/niri/omarchy.kdl` (shared defaults) follows Omarchy where niri has a
matching action:

- Mod+K opens niri's hotkey overlay, the closest thing to Omarchy's
  keybindings menu (which reads `hyprctl binds`). In Niri on Omarchy that menu works
  too, from the Omarchy menu or `omarchy-menu-keybindings`.
- Mod+O toggles niri's overview. In Omarchy it pops a window out, which has
  no niri equivalent.
- Mod+M and Mod+Alt+F maximize the column; Mod+T toggles floating.
- Print, Ctrl+Print and Alt+Print use niri's own screenshot actions.
- Menus and panels (Mod+Space, Mod+Escape, Mod+Ctrl+V ...) are bound to the
  shell's IPC, and show through the patched shell.
- Quit is Mod+Ctrl+Shift+E.

One user's overrides (`~/.config/niri/config.kdl`) bring back the old niri
navigation: Mod+H/J/K/L focus, Mod+Shift+H/J/K/L move, Mod+Grave previous
workspace. Since that takes Mod+K, the hotkey overlay moves to Mod+F1.

Not carried over:

- Scratchpad and Quake console (Mod+S, Mod+Grave): niri has no special
  workspaces.
- Push-to-talk on key release (Super+F9 for voxtype): niri binds have no
  release action.
- Alt+Tab window cycling: no niri action yet.
- The old MPD keys (Ctrl+Alt+arrows): `mpc` isn't installed.
