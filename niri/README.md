# niri patches

The patches the Niri on Omarchy session uses, as `git format-patch`
output against the niri release named in `base`. `bin/noa-build-niri`
applies and builds them; see
[docs/hyprland-emulation.md](../docs/hyprland-emulation.md#the-patched-niri).

They are developed in a fork of niri, <https://github.com/bstar/niri>: one
branch per patch (`noa-hide-window`, `noa-release-binds`, ...), stacked, with
`noa` on top.

## Published builds

`.github/workflows/niri.yml` builds niri with these patches on Arch whenever
they change and publishes the binary as a GitHub release named after the
patch set. `noa-build-niri --download` installs it after checking its
checksum and that it runs.

## Moving to a new niri release

`noa-doctor` warns when the distribution's niri is newer than the release in
`base`. With a checkout of the fork in `~/projects/niri` (or `NOA_NIRI_FORK`):

```sh
noa-rebase-niri v26.10      # rebase every branch, rewrite patches/ and base
noa-build-niri              # build it; then log into Niri on Omarchy and try it
```

If a patch no longer applies, the rebase stops in the fork. Fix it there,
`git rebase --continue`, then `noa-rebase-niri --export v26.10`. Afterwards
commit `niri/` here and push the fork's branches with `--force-with-lease`.

## License

These patches are changes to [niri](https://github.com/niri-wm/niri) and are
licensed like niri, GPL-3.0-or-later, not under the MIT license that covers
the rest of this repository. The two protocol descriptions they add
(`hyprland-focus-grab-v1`, `hyprland-global-shortcuts-v1`) come from
hyprland-protocols and keep their BSD 3-Clause notices.
