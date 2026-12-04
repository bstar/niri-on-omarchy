# Prior art

Earlier niri-on-Omarchy work, checked December 2026.

| Project | Approach | Status |
|---|---|---|
| [al3rez/omarchy-niri](https://github.com/al3rez/omarchy-niri) | Second session on stock Omarchy. Runs the Omarchy Quickshell under niri, with theme hooks that regenerate niri colors. | One commit, Sep 2026. No license, so ideas only, no code reuse. Doesn't address the overlay, workspace or shortcut breakage. Keybinds are hand-written for one laptop. |
| [Deoxizn/noctarchy](https://github.com/Deoxizn/noctarchy) | niri on Omarchy, replacing the shell with Noctalia. | Sep 2026. |
| [nomoruni/nirarchy](https://github.com/nomoruni/nirarchy) | "Omarchy experience on Niri." | Oct 2026. |
| [osmanorhan/nirium](https://github.com/osmanorhan/nirium) | A separate installer based on Omarchy. | Jun 2026. |
| [cristian-fleischer/okimarchy](https://github.com/cristian-fleischer/okimarchy) | Full fork of pre-Quickshell Omarchy with a niri option. | Last real commit Nov 2025. |
| oNIgiRI ([write-up](https://prateeky.netlify.app/onigiri)) | Port of the old Omarchy workflow to niri. | Mar 2026. |

Upstream: Omarchy discussion #2195, "Using Niri instead of Hyprland in
Omarchy", where the answer was to use a fork.

## Lessons

- Full forks stalled when Omarchy rewrote its shell (Quickshell) and Hyprland
  config (Lua). Hence: add-on, not fork.
- Running the stock shell under niri isn't enough on its own. The overlay
  layer and shortcuts need small upstream fixes.
