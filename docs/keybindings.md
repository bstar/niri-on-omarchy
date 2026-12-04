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
| Super+Space | overview | Omarchy menu (can't run under niri until the overlay fix) |
| Super+\` | previous workspace | Quake console |
| Super+Shift+/ | hotkey overlay | passwords |
| Super+Shift+, | shorter preset height | dismiss notifications |
| Super+Escape | lock (swaylock) | system menu |
| Alt+Print | window screenshot | screen recording |

## Free in both

Super+H, Super+L (the user had unbound Super+L in Hyprland),
Super+Shift+H/J/K/L, Super+R, Super+[ and ], and the Ctrl+Alt+arrow MPD keys.
