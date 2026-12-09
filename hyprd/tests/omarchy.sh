#!/bin/bash
# Check this project against an installed Omarchy: that niri accepts the
# config generated from Omarchy's Hyprland config, and that every shell patch
# still applies. CI runs it against the latest Omarchy packages; on a machine
# it checks the Omarchy that is installed.
#
#   hyprd/tests/omarchy.sh             # the user's ~/.config/hypr
#   hyprd/tests/omarchy.sh --stock     # Omarchy's own, as a new install has it
#
# Changes nothing outside a temporary directory.

set -euo pipefail

root=$(cd "$(dirname "$(readlink -f "$0")")/../.." && pwd)
omarchy=${OMARCHY_PATH:-/usr/share/omarchy}
work=$(mktemp -d)
trap 'rm -rf "$work"' EXIT
failed=0

if [[ ${1:-} == --stock ]]; then
  export HOME="$work/home"
  mkdir -p "$HOME/.config"
  cp -R --no-preserve=mode,ownership "$omarchy/config/." "$HOME/.config/"
fi
export XDG_CACHE_HOME="$work/cache" XDG_STATE_HOME="$work/state"
unset NIRI_SOCKET HYPRLAND_INSTANCE_SIGNATURE

echo "Omarchy $(pacman -Q omarchy 2>/dev/null | cut -d' ' -f2 || echo '(no package)') at $omarchy"

echo "== binds niri can do"
"$root/bin/noa-hyprd" binds | tail -n 5

echo "== niri accepts the generated config"
"$root/bin/noa-hyprd" binds --kdl > "$work/hyprland.kdl"
printf 'include "%s"\ninclude "%s"\n' "$root/share/niri/omarchy.kdl" "$work/hyprland.kdl" > "$work/config.kdl"
if niri validate -c "$work/config.kdl" > "$work/validate.log" 2>&1; then
  echo "valid ($(grep -c . "$work/hyprland.kdl") lines)"
else
  cat "$work/validate.log"
  failed=1
fi

echo "== shell patches apply"
shell=$("$root/bin/noa-build-shell" 2> "$work/shell.log") || true
if [[ -n $shell && $shell != "$omarchy/shell" ]]; then
  echo "all of $(ls "$root"/shell/omarchy/patches/*.patch | wc -l) applied"
else
  cat "$work/shell.log"
  failed=1
fi

exit $failed
