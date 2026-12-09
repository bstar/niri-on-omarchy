# Hyprland emulation

`noa-hyprd` answers Hyprland's IPC from a niri session, so code written for
Hyprland runs unchanged: the real `hyprctl`, Omarchy's scripts, and
Quickshell's Hyprland module (`Hyprland.workspaces`, `focusedMonitor`,
`toplevels`, `dispatch`).

The **Niri on Omarchy** session runs on it: the shell and everything it starts have
the daemon's `HYPRLAND_INSTANCE_SIGNATURE`, and niri loads the binds and
window rules the daemon generates from Omarchy's Hyprland config. The plain
**niri** session doesn't use it. See "In the session" below.

## How it works

Hyprland serves two sockets under
`$XDG_RUNTIME_DIR/hypr/$HYPRLAND_INSTANCE_SIGNATURE/`:

| Socket | Carries | Answered from |
| --- | --- | --- |
| `.socket.sock` | Requests: `j/monitors`, `dispatch ...` | niri's state, and niri actions |
| `.socket2.sock` | Events: `workspacev2>>3,3` | Differences between two snapshots of niri's state |

The daemon follows niri's event stream, keeps niri's state, and describes it
in Hyprland's terms. Its signature is `noa-` plus niri's socket name, so each
niri login has its own. Only a process with that
`HYPRLAND_INSTANCE_SIGNATURE` sees it: `hyprctl` doesn't look for instances
on its own.

```sh
noa-hyprd &
HYPRLAND_INSTANCE_SIGNATURE=$(noa-hyprd --signature) hyprctl -j workspaces
```

`NOA_HYPRD_DEBUG=1` logs every request and the start of its answer.

## In the session

The login screen offers two niri sessions, and `NOA_SESSION` says which one
is running:

| Session | `NOA_SESSION` | niri | Binds and rules | Hyprland calls |
|---|---|---|---|---|
| niri | `niri` or unset | the distribution's | this project's (`share/niri/omarchy.kdl`) and yours | `shims/hyprctl`, the shell's niri backends |
| Niri on Omarchy | `nirix` | patched, if built | the same, plus everything generated from Omarchy's Hyprland config | `noa-hyprd` |

The rest of this section is Niri on Omarchy. In the niri session the daemon isn't
started and `noa-niri` empties the generated config before niri reads it.

| Piece | Does |
|---|---|
| `share/niri/autostart.kdl` | starts `noa-hyprd --session` with niri, and includes the generated config after the project's defaults and before your own, so your binds and rules win |
| `noa-hyprd --session [file]` | serves the sockets and keeps the generated config at `~/.local/state/niri-on-omarchy/hyprland.kdl` (`NOA_HYPRD_KDL`) |
| `bin/noa-launch-shell` | waits for the daemon (starting it if needed), then runs the shell with the signature; without a daemon the shell runs without it, on its niri backends |
| `bin/noa-run` | sets the signature for a command started from a niri bind |
| `bin/noa-niri` | what `niri.service` runs: the patched niri if it is built and starts, the distribution's otherwise |

The generated file starts with the niri version it was made for and an
`environment {}` block with the signature, so every program niri spawns has
it too. Then come the binds, monitors, named workspaces and window rules
described below. niri reloads it when it changes.

niri uses the first block it reads for an output, and the generated file is
read before your config, so a monitor your niri config sets is left out of
the generated file. For the others the refresh rate is written as niri
lists it (`143.988`, where Hyprland's config says `143.99`); niri falls back
to the preferred mode on anything else.

The daemon checks every two seconds whether a file the config was read from
has changed (`hyprland.lua`, everything it loads with `dofile` or `require`),
and then writes the config again and reloads its Lua host. Before writing,
it runs the result through `niri validate` with the running niri; if niri
refuses it, only the signature is written and the reason is in
`journalctl -t noa-hyprd`, so a bad translation can't break niri's config.

A generated bind is left out when `share/niri/omarchy.kdl` binds the same
key to a niri action (overview, column widths, consume and expel): those
are the keys that make the session niri.

In Niri on Omarchy, `noa-niri --session` guards the login: if niri was started less than 20
seconds ago it runs the distribution's niri, so a patched build that crashes
at startup costs one failed start; and if the generated file was made for a
niri with other patches it is emptied before niri reads it.

## Workspaces

Hyprland numbers workspaces globally. niri gives each output its own list.

| niri workspace | Hyprland id | Listed |
| --- | --- | --- |
| Named with a number (`"7"`) | 7 | Always, as a persistent workspace |
| Named otherwise (`"web"`) | Negative, as Hyprland's named ones are | Always |
| Unnamed | 1000 + niri's id | While it has windows or is showing |

This matches Omarchy's own scheme of ten workspaces per monitor (1–10,
11–20, ...) when the niri config names its workspaces that way.

## Requests

| Request | Notes |
| --- | --- |
| `monitors [all]`, `workspaces`, `activeworkspace`, `clients`, `activewindow`, `devices`, `version` | Hyprland's JSON fields. Without `-j` the answer is still JSON, not Hyprland's text form. |
| `status` | Reports a Lua config, so Quickshell sends dispatches as Lua. |
| `switchxkblayout <kb> next\|prev\|<n>` | |
| `keyword monitor <name>,disable` / `<name>,...` | Output off or on. Mode, position and scale are not translated. |
| `reload`, `configerrors` | niri reloads on its own; no errors are reported. |
| `getoption animations:enabled` | Always on. Any other option answers `no such option`, as Hyprland does. |
| `eval <lua>` | Runs in the loaded config (see below). |
| `dispatch noabind <keys>` | Runs the Lua function the config bound to `<keys>`. |
| `[[BATCH]]` | |

Dispatchers, in both forms (`dispatch workspace 3` and
`dispatch hl.dsp.focus({ workspace = "3" })`):

| Hyprland | niri |
| --- | --- |
| `workspace`, `hl.dsp.focus({workspace})` | `focus-workspace`, by id, name, `+1`/`-1`, `previous` |
| `focuswindow`, `hl.dsp.focus({window})` | `focus-window`, by `address:`, `class:`, `title:`, `pid:` |
| `focusmonitor`, `hl.dsp.focus({monitor})` | `focus-monitor`, by name, id or direction |
| `movefocus`, `hl.dsp.focus({direction})` | `focus-column-left/right`, `focus-window-up/down` |
| `movetoworkspace[silent]`, `hl.dsp.window.move({workspace})` | `move-window-to-workspace` |
| `movewindow`, `hl.dsp.window.move({direction\|monitor})` | `move-column-*`, `move-window-*`, `move-window-to-monitor` |
| `closewindow`, `killactive`, `hl.dsp.window.close` | `close-window` |
| `togglefloating`, `hl.dsp.window.float` | `toggle-window-floating` |
| `fullscreen 0\|1`, `hl.dsp.window.fullscreen` | `fullscreen-window`, `maximize-column` |
| `pin`, `hl.dsp.window.pin` | `toggle-window-pinned` (patched niri) |
| `centerwindow`, `hl.dsp.window.center` | `center-window` |
| `tagwindow`, `hl.dsp.window.tag` | kept by the daemon |
| `global`, `hl.dsp.global` | `global-shortcut` (patched niri) |
| `togglegroup`, `hl.dsp.group.toggle` | `toggle-column-tabbed-display` |
| `changegroupactive`, `hl.dsp.group.next`, `.prev`, `.active` | `focus-window-down-or-top`, `focus-window-up-or-bottom`, `focus-window-in-column` |
| `moveintogroup l`/`r`, `hl.dsp.window.move({ into_group })` | `consume-or-expel-window-left`, `-right` |
| `moveoutofgroup`, `hl.dsp.window.move({ out_of_group })` | `expel-window-from-column` |
| `cyclenext`, `hl.dsp.window.cycle_next` | `focus-column-right-or-first`, `focus-column-left-or-last` |
| `bringactivetotop`, `hl.dsp.window.bring_to_top` | nothing to do |
| `exec`, `hl.dsp.exec_cmd` | `spawn-sh` |
| `dpms on\|off`, `exit` | `power-on/off-monitors`, `quit` |

Also: `hl.dsp.window.swap`, `hl.dsp.window.resize` (relative, or to a size), and
`window.float`, `window.fullscreen` and `window.resize` on a window other than
the focused one.

A dispatch that starts with `hl.dsp.` is evaluated by `hyprd/lua/dispatch.lua`
with only `hl` in scope. It records the call; the daemon carries it out. Any
other Lua expression (`o.workspaces.focus(3)`) runs in the loaded config.

Anything else answers `unknown request` or names what isn't supported, and
is logged as `hyprctl (niri-on-omarchy): '...' has no niri equivalent`, which
`noa-doctor` reports. `getoption` is not logged: callers ask it routinely and
fall back.

## Events

`workspace`, `focusedmon`, `activewindow`, `openwindow`, `closewindow`,
`movewindow`, `windowtitle`, `createworkspace`, `destroyworkspace`,
`moveworkspace`, `monitoradded`, `monitorremoved` (each with its `v2` form
where Hyprland has one), and `renameworkspace`, `changefloatingmode`,
`urgent`, `fullscreen`, `activelayout`, `configreloaded`.

A new listener is first sent `activewindowv2` for the focused window.
Hyprland doesn't do this, but Quickshell learns the active window only from
an event.

## The config, read without Hyprland

`noa-hyprd binds` loads `~/.config/hypr/hyprland.lua`, Omarchy's defaults and
your own files included, against a stand-in `hl` (`hyprd/lua/host.lua`) that
records every call instead of acting on it. Each bind left after the config's
own `hl.unbind` calls is then tried on the daemon's dispatchers with a niri
that only takes notes, Lua functions included, and comes out as one of:

| Status | Meaning |
|---|---|
| `niri` | becomes a niri action |
| `builtin` | niri does it without a bind (Mod + drag) |
| `host` | a Lua function, run by the daemon when the key is pressed |
| `daemon` | done by the daemon at the time (special workspaces) |
| `missing` | nothing in niri does this |

`--json` gives every bind with its niri key name and action.

A Lua function that asks only for things niri can't do counts as `missing`,
so its key stays with applications.

`noa-hyprd binds --kdl` prints what niri can do as niri config:
a `binds {}` block, the monitors, the persistent workspaces as named
workspaces, and the window rules. With a niri session running, numbered
workspaces are bound by name (`focus-workspace "11"`), which is what keeps
Omarchy's per-monitor blocks of ten working. A `host` bind becomes
`spawn "noa-hyprctl" "dispatch" "noabind" "<keys>"`. `--session` writes the same
text to the file niri includes.

Window rules have no daemon in between, since niri applies them itself when a
window opens, so each effect is translated, moot (niri already behaves that
way) or lost. Hyprland's tags are resolved while generating: a rule that
matches a tag becomes a rule that matches whatever earned the tag. What is
lost is listed by `noa-hyprd binds`; on stock niri pinned windows, idle
inhibiting and computed positions are the main ones.

Loading the config has no effect on the machine. Files it opens for writing
go nowhere (Omarchy's config rewrites state files under
`~/.local/state/omarchy` that Hyprland reads), and `os.execute`, `os.remove`
and `os.rename` do nothing. `io.popen` does run, because the config probes
the hardware and lists its own files with it; the commands are in the JSON
under `popen`. On a niri without the `global-shortcuts` patch the shell's
global shortcuts are treated as absent, so those binds fall back to the
command that does the same.

## The config, kept loaded

The daemon also loads the config into a Lua process of its own (same
`host.lua`, with `--live`) and keeps it for the session. Here `hl` acts:

| Lua | Under niri |
|---|---|
| `hl.dispatch`, `hl.exec_cmd` | carried out by the daemon's dispatchers |
| `hl.get_windows`, `get_active_window`, `get_monitors`, `get_workspaces`, ... | answered from niri's state |
| `hl.timer(fn, { timeout, type })` | timed by the daemon; `set_enabled` and `set_timeout` work |
| `hl.on(event, fn)` | called for window events only (below) |
| `hl.bind(keys, fn)` | niri holds the key and calls back through `noabind` |
| `hl.get_config`, everything else | nothing; recorded as in the static pass |

`hl.on` handlers run for `window.open`, `window.destroy`, `window.active`,
`window.title`, `window.move_to_workspace` and `window.fullscreen`. Monitor,
workspace and config events are never sent: Omarchy's handlers for them place
workspaces on monitors, which niri does itself. `hyprland.start` is never sent
either, since it would start Omarchy's autostart a second time.

The same sandbox applies as in the static pass: the config can act on the
session only through `hl`. `print` goes to the daemon's log.

A key press on a Lua bind costs one `hyprctl` round trip, about 20 ms. A query
made right after a dispatch in the same function can still see the state from
before it, because niri reports changes on its event stream.

`bin/noa-hyprctl` is `hyprctl` with the instance worked out from
`NIRI_SOCKET`, so a generated bind works whatever environment niri was
started with.

| Environment | |
|---|---|
| `NOA_HYPRD_LUA=0` | don't load the config; Lua binds and `eval` answer that they need the host |
| `NOA_HYPRD_CONFIG` | load this file instead of `~/.config/hypr/hyprland.lua` |
| `NOA_HYPRD_KDL` | where `--session` keeps the generated config |
| `NOA_HYPRD_DEBUG=1` | log every request, with the process that sent it |

## `hyprctl binds`

`binds` lists the binds the session really has, which is what Omarchy's
keybindings menu (`omarchy-menu-keybindings`) shows:

- the binds the generated config gives niri, with Omarchy's descriptions;
- Alt+Tab and its kin, which niri's own switcher does;
- the keys `share/niri/omarchy.kdl` keeps for a niri action, described by
  that action (`Mod+O` is "Overview", not Hyprland's "Pop window out").

A bind niri can't do is not listed. Every bind is reported as Hyprland
reports one made from Lua (`dispatcher: __lua`, the keys as written); the
menu reads commands from the config itself. Binds in your own niri config are
not in the list.

## Special workspaces (scratchpad, Quake console)

Hyprland lays a special workspace over whatever is showing. niri has no
overlay, so these need niri built with the project's `hide-window` patch (the
`noa` branch of the niri fork): a hidden window stays open on its workspace as
a floating window but isn't drawn and can't be focused. On top of that the
daemon keeps Hyprland's behaviour:

| Hyprland | Under niri |
|---|---|
| move a window to `special:<name>` | the window is hidden, and remembered as that workspace's |
| `togglespecialworkspace <name>`, `hl.dsp.workspace.toggle_special` | its windows come to the focused workspace as floating windows; again hides them |
| first toggle of an empty `qconsole` | starts `omarchy-agent --pick`; the first window to open is the console's |
| a lone window on `qconsole` | sized to half the screen's height, flush with the top, centred |

Hidden windows report `workspace: special:<name>` and `hidden: true`, and
don't count toward their niri workspace. Which window belongs to which special
workspace lives in the daemon; after a restart, hidden windows are all on the
scratchpad. On stock niri these dispatches answer that the patch is missing,
and `noa-hyprd binds` leaves their keys unbound.

The scratchpad opens as a floating overlay in the middle of the focused
screen, 60% of its width and 85% of its height (`SPECIAL_SHARE` in
`commands.py`); several windows share that box side by side. A window that
was floating before it was sent there keeps its size and is centred. What is
behind the scratchpad or the console is dimmed by Omarchy's `dim_special`
(0.6), on a niri with the `dim-behind` patch; the bar stays as it is, as
under Hyprland. The dimming appears at once, without Hyprland's fade.

## The patched niri

A few things Omarchy relies on have no counterpart in stock niri. They are
patches on niri's release, kept in `niri/patches` (the release is named in
`niri/base`), and that niri ends its version with the patches it carries:
`26.04 (...) +noa(hide-window,release-binds,pin-window,idle-inhibit,focus-grab,global-shortcuts,dim-behind)`. The daemon and `noa-hyprd binds`
read this from niri's `Version` request, and leave out what the running niri
can't do.

`noa-build-niri` (or `noa-install --niri`) fetches that release, applies the
patches and builds it into `~/.local/lib/niri-on-omarchy/niri`, with cargo
from Nix if `nix` is installed and from PATH otherwise. The distribution's
niri package stays installed and untouched; it supplies the session files
and is the fallback. `noa-build-niri --check` says whether the build matches
the patches, and `noa-doctor` reports that, a build older than the
distribution's niri, and which niri the session is running. Everything works
without the patched build, less what the table lists.

`NOA_NIRI_SOURCE` builds an existing checkout as it is, for working on the
patches. They live in a fork of niri, <https://github.com/bstar/niri>: one branch per patch, stacked in the table's order, with `noa` on
top adding the version string. `git format-patch <base>..noa` writes
`niri/patches`.

| Patch | Adds | Used for |
|---|---|---|
| `hide-window` | `hide-window` and `show-window` actions, `is_hidden` on windows | special workspaces |
| `release-binds` | `release=true` on a keyboard bind: it runs when the key goes up | push-to-talk (`release = true` binds) |
| `pin-window` | `pin-window`, `unpin-window`, `toggle-window-pinned`, the `open-pinned` window rule, `is_pinned` on windows | `pin`, `pin = true` rules (picture-in-picture, webcam), Omarchy's pop-out (Super+O) |
| `idle-inhibit` | the `idle-inhibit` window rule: `"always"`, `"focus"`, `"fullscreen"`, `"off"` | `idle_inhibit` rules (games, Steam, Moonlight, the `noidle` tag) |
| `focus-grab` | the `hyprland-focus-grab-v1` protocol | `HyprlandFocusGrab` in the shell: popups and the dock menu close on a click outside, without the shell patch that swaps in an xdg-popup grab |
| `global-shortcuts` | the `hyprland-global-shortcuts-v1` protocol and the `global-shortcut` action that triggers a registered shortcut | `global` and `hl.dsp.global`: 49 of Omarchy's binds (menus, panels, volume, brightness) reach the shell's `GlobalShortcut`s without spawning a process |
| `dim-behind` | the `set-window-dim-behind` action: a floating window darkens what is behind it on its workspace | Hyprland's `dim_special`: the scratchpad and the console stand out from the windows under them |

A release bind is chosen when its key goes down and runs when it comes up,
whichever modifiers are held by then. Hyprland's `transparent` has no
counterpart: neither half of the key reaches the window.

A pinned window floats and is carried to its monitor's active workspace, so it
slides in with the workspace it arrives on, where Hyprland keeps it still.
Pinning a tiled window floats it first; Hyprland refuses.

`idle-inhibit "fullscreen"` and `"focus"` only count while the window's
workspace is the one showing on its monitor; `"always"` counts wherever the
window is, as in Hyprland.

During a focus grab one of the whitelisted surfaces has the keyboard, and a
click or touch anywhere else ends the grab and is not passed on, as in
Hyprland. The pointer still hovers and scrolls other windows meanwhile, where
Hyprland holds it on the grabbing surface.

A global shortcut gets its press and its release together, when the bind
runs; nothing happens if the shell hasn't registered the name. A
`global-shortcut` bind may be `allow-when-locked`, like `spawn`.

Window tags (`tagwindow`, `hl.dsp.window.tag`) have no niri counterpart at
all. The daemon keeps them in memory and reports them in `clients`; tags that
window rules set are instead folded into the generated rules. Raising a window
(`alter_zorder` `top`) answers `ok` and does nothing: niri keeps the focused
floating window on top.

## Known differences

- **Fullscreen is inferred.** niri doesn't report it, so a tiled window
  exactly as large as its output counts as fullscreen.
- **Window positions** (`at`) are always `[0, 0]`.
- **Hyprland's Wayland protocols** live in the compositor. Focus grab and
  global shortcuts are in the patched niri; toplevel mapping is not. On a
  niri without global shortcuts the host keeps the shell's shortcut list from
  Omarchy's config, which then binds the commands that do the same.
- **Groups are columns.** A Hyprland group becomes a niri column in tabbed
  display: toggling a group toggles the tabs, moving into a group to the left
  or right consumes the window into that column, and next and previous walk
  the column. Moving into a group above or below has no meaning, since those
  windows are in the column already.
- **Alt+Tab is niri's.** Binds on Alt+Tab and Alt+Shift+Tab that cycle or
  raise windows are left out, so niri's recent windows switcher keeps those
  keys. From `hyprctl`, `cyclenext` walks the columns of the workspace.
- **Not translated yet:** `send_key_state` (Omarchy's universal copy and
  paste), `layout`, `set_prop`, lowering a window (`alter_zorder` `bottom`),
  release binds that call Lua, `layers`.

## Tests

`hyprd/tests/nested.py` drives the daemon with the real `hyprctl` against a
niri running as a window inside your session (`niri -c hyprd/tests/nested.kdl`);
see the top of the file. It refuses the socket of a login session.
Programs that look for Hyprland instances on their own will find the test
instance while it runs: Omarchy's wallpaper engine (`owed`) polls it.
`hyprd/tests/headless.sh` runs the same test with no screen, on a headless
sway in a runtime directory of its own; CI runs that one, on the patched niri.

`hyprd/tests/omarchy.sh` checks the project against the installed Omarchy:
that niri accepts the config generated from Omarchy's, and that each shell
patch applies. With `--stock` it uses Omarchy's own config, as a new install
has it. CI runs it daily against the latest Omarchy packages.

```sh
PYTHONPATH=hyprd python3 -m unittest discover -s hyprd/tests
```

The tests use a made-up niri state and a stand-in for niri, so they run
anywhere and never touch a session. Never test actions against the niri you
are logged into: an action with no window id applies to the focused window.
