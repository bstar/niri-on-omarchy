#!/bin/bash
# Run hyprd/tests/nested.py with no screen: a headless sway holds the window
# that the test niri opens. For CI and containers; on a desktop, follow the
# steps in nested.py instead.
#
#   hyprd/tests/headless.sh            # the niri on PATH
#   NIRI=/path/to/niri hyprd/tests/headless.sh
#
# Needs sway, foot, hyprctl (the hyprland package) and a software renderer
# (mesa). Everything it starts lives in a runtime directory of its own, so it
# can't reach a session that is running.

set -u

root=$(cd "$(dirname "$(readlink -f "$0")")/../.." && pwd)
niri=${NIRI:-niri}
run=$(mktemp -d)
export XDG_RUNTIME_DIR="$run/runtime" XDG_STATE_HOME="$run/state" XDG_CACHE_HOME="$run/cache"
mkdir -m 700 "$XDG_RUNTIME_DIR"
unset WAYLAND_DISPLAY DISPLAY NIRI_SOCKET HYPRLAND_INSTANCE_SIGNATURE SWAYSOCK NOA_SESSION
export LIBGL_ALWAYS_SOFTWARE=1

pids=()
finish() {
  for pid in "${pids[@]}"; do kill "$pid" 2>/dev/null; done
  wait 2>/dev/null
  rm -rf "$run"
}
trap finish EXIT

# Wait until a glob under the runtime directory matches, and print the match.
await() {
  local found
  for _ in $(seq 100); do
    found=$(compgen -G "$XDG_RUNTIME_DIR/$1" | grep -v '\.lock$' | head -n1)
    [[ -n $found ]] && { echo "$found"; return 0; }
    sleep 0.1
  done
  return 1
}

fail() {
  echo "$1" >&2
  shift
  for log in "$@"; do echo "--- $log" >&2; tail -n 30 "$run/$log" >&2; done
  exit 1
}

printf 'output HEADLESS-1 resolution 1920x1080\n' > "$run/sway.conf"
# A copy of sway: the packaged one carries a file capability (cap_sys_nice)
# that a container without it refuses to run.
cp "$(command -v sway)" "$run/sway"
WLR_BACKENDS=headless WLR_RENDERER=pixman WLR_LIBINPUT_NO_DEVICES=1 \
  "$run/sway" --unsupported-gpu -c "$run/sway.conf" > "$run/sway.log" 2>&1 &
pids+=($!)
display=$(await 'wayland-*') || fail "sway did not start" sway.log
export WAYLAND_DISPLAY=${display##*/}

"$niri" -c "$root/hyprd/tests/nested.kdl" > "$run/niri.log" 2>&1 &
pids+=($!)
socket=$(await 'niri.*.sock') || fail "niri did not start" niri.log sway.log
export NIRI_SOCKET=$socket

"$root/bin/noa-hyprd" > "$run/hyprd.log" 2>&1 &
pids+=($!)
await 'hypr/*/.socket2.sock' > /dev/null || fail "noa-hyprd did not start" hyprd.log niri.log

"$root/hyprd/tests/nested.py" "$socket"
status=$?
[[ $status -eq 0 ]] || { for log in hyprd.log niri.log; do echo "--- $log" >&2; tail -n 30 "$run/$log" >&2; done; }
exit $status
