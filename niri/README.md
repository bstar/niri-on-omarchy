# niri patches

The patches niri-on-omarchy's NiriX session uses, as `git format-patch`
output against the niri release named in `base`. `bin/noa-build-niri`
applies and builds them; see
[docs/hyprland-emulation.md](../docs/hyprland-emulation.md#the-patched-niri).

They are developed in a fork of niri, <https://github.com/bstar/niri>: one
branch per patch (`noa-hide-window`, `noa-release-binds`, ...), stacked, with
`noa` on top.

## License

These patches are changes to [niri](https://github.com/niri-wm/niri) and are
licensed like niri, GPL-3.0-or-later, not under the MIT license that covers
the rest of this repository. The two protocol descriptions they add
(`hyprland-focus-grab-v1`, `hyprland-global-shortcuts-v1`) come from
hyprland-protocols and keep their BSD 3-Clause notices.
