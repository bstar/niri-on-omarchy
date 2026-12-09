"""Hyprland's request socket: what hyprctl sends, answered from niri.

A request is `FLAGS/COMMAND ARGS` (flags are letters, `j` for JSON), or
`[[BATCH]]` followed by several of those separated by `;`. The answer is
text: JSON for a query, "ok" for a command that worked, a message otherwise.
"""

import json
import os
import re
import subprocess
import sys
import time

from . import niri as niri_module
from .niri import NiriError
from .view import window_id

MARK = "hyprctl (niri-on-omarchy)"

# Asked routinely by code that copes with no answer, so not worth a log line.
QUIET = {"getoption", "splash", "cursorpos"}

DIRECTIONS = {"l": "left", "r": "right", "u": "up", "d": "down"}

# What Omarchy starts in a special workspace the first time it is opened empty
# (default/hypr/qconsole.lua does this from workspace.created under Hyprland).
SPECIAL_SEEDS = {"qconsole": "omarchy-agent --pick"}
# The Quake console's share of the screen height, and how much wider than tall
# a single window on it may be: the numbers in qconsole.lua.
CONSOLE_SHARE, CONSOLE_BOX = 0.5, 2
# The space Hyprland leaves around the windows of a special workspace:
# Omarchy's gaps_out.
SPECIAL_GAP = 10
# How dark Hyprland makes what is behind an open special workspace: Omarchy's
# dim_special (qconsole.lua).
SPECIAL_DIM = 0.6
LUA_DISPATCH = os.path.join(os.path.dirname(os.path.dirname(os.path.realpath(__file__))), "lua", "dispatch.lua")


def lua_dispatch(expression):
    """A Lua dispatch expression as (dispatcher name, its argument)."""
    try:
        done = subprocess.run(["lua", LUA_DISPATCH, expression], capture_output=True, text=True, timeout=3)
    except (OSError, subprocess.TimeoutExpired) as e:
        raise NiriError(f"can't run lua: {e}") from e
    if done.returncode != 0:
        raise Unsupported(done.stderr.strip().removeprefix("dispatch:1: "))
    call = json.loads(done.stdout)
    return call["dsp"], call.get("args")


class Unsupported(Exception):
    """A Hyprland request with no niri equivalent (yet)."""


def split_request(raw):
    """A raw request as a list of (flags, command)."""
    raw = raw.strip("\x00\n ")
    parts = raw[len("[[BATCH]]"):].split(";") if raw.startswith("[[BATCH]]") else [raw]
    result = []
    for part in parts:
        part = part.strip()
        if not part:
            continue
        flags, slash, rest = part.partition("/")
        if slash and flags.isalpha() or slash and not flags:
            result.append((flags, rest.strip()))
        else:
            result.append(("", part))
    return result


class Commands:
    def __init__(self, get_view, niri=niri_module, log=None):
        self.get_view = get_view
        self.niri = niri
        self.log = log or (lambda message: print(message, file=sys.stderr, flush=True))
        self.misses = {}
        self.host = None  # the live Lua host, when the daemon has one
        self.binds = None  # what `binds` answers; the daemon sets it with the config it writes
        self.flags = ""

    def handle(self, raw):
        answers = [self.run(flags, command) for flags, command in split_request(raw)]
        return "\n\n\n".join(answers) if answers else "unknown request"

    def run(self, flags, command):
        words = command.split()
        if not words:
            return "unknown request"
        name, args = words[0], words[1:]
        handler = getattr(self, "cmd_" + name, None)
        try:
            if handler is None:
                raise Unsupported()
            self.flags = flags
            result = handler(args, command[len(name):].strip())
        except Unsupported as e:
            self.miss(command, str(e))
            return "unknown request" if handler is None else (str(e) or "not supported under niri")
        except NiriError as e:
            return f"niri: {e}"
        if isinstance(result, str):
            return result
        return json.dumps(result, indent=4)

    def miss(self, command, why="", once=False):
        """Note a request with no niri equivalent. `once`: log only the first
        of its kind, for Lua that asks the same thing on every event."""
        name = command.split()[0]
        if name in QUIET:
            return
        # Dispatchers differ by their first argument, queries by their name.
        key = " ".join(command.split()[:2]) if name in ("dispatch", "keyword") else name
        lua = re.match(r"dispatch (hl\.[a-z_.]+)", command)
        if lua:
            key = "dispatch " + lua.group(1)
        self.misses[key] = self.misses.get(key, 0) + 1
        if once and self.misses[key] > 1:
            return
        self.log(f"{MARK}: '{command[:120]}' has no niri equivalent" + (f" ({why})" if why else ""))

    # Queries

    def cmd_monitors(self, args, rest):
        return self.get_view(fresh_outputs=True).monitors("all" in args)

    def cmd_workspaces(self, args, rest):
        return self.get_view().workspaces()

    def cmd_activeworkspace(self, args, rest):
        return self.get_view().active_workspace()

    def cmd_clients(self, args, rest):
        return self.get_view().clients()

    def cmd_activewindow(self, args, rest):
        return self.get_view().active_window()

    def cmd_devices(self, args, rest):
        return self.get_view().devices()

    def cmd_version(self, args, rest):
        niri_version = self.niri.request("Version")
        return {
            "branch": "", "commit": "", "version": "0.0.0", "dirty": False,
            "commit_message": "", "commit_date": "", "tag": f"niri {niri_version}",
            "commits": "0", "buildAquamarine": "", "buildHyprlang": "", "buildHyprutils": "",
            "buildHyprcursor": "", "buildHyprgraphics": "", "flags": ["niri-on-omarchy"],
        }

    def cmd_status(self, args, rest):
        # Quickshell asks this first and waits for it. Omarchy's Hyprland is
        # configured in Lua, so its shell sends dispatches as Lua expressions
        # (`hl.dsp.focus({...})`); "lua" keeps Quickshell doing the same.
        return {"configProvider": "lua", "backend": "drm"}

    def cmd_getoption(self, args, rest):
        # Only what something is known to ask for. Omarchy's wallpaper engine
        # (owed) polls animations:enabled.
        if args[:1] == ["animations:enabled"]:
            return {"option": "animations:enabled", "int": 1, "set": True}
        return "no such option"  # Hyprland's answer for an option it doesn't have

    def cmd_binds(self, args, rest):
        """The binds this session has. Without a generated config (the daemon
        run by hand) that is what the Hyprland config would give it."""
        from . import binds, niriconfig  # they import this module
        listed = self.binds
        if listed is None:
            state = self.get_view().state
            try:
                rep = binds.report(binds.load(features=state.features), state)
            except RuntimeError as e:
                raise Unsupported(str(e))
            listed = binds.hypr_binds(rep, niriconfig.native_keys())
        return listed if "j" in self.flags else binds.hypr_binds_text(listed)

    def cmd_configerrors(self, args, rest):
        return []

    def cmd_reload(self, args, rest):
        return "ok"  # niri reloads its config whenever the file changes

    # Commands

    def cmd_switchxkblayout(self, args, rest):
        if len(args) < 2 or not (args[1] in ("next", "prev") or args[1].isdigit()):
            return "invalid arg 2"
        self.niri.action("switch-layout", args[1])
        return "ok"

    def cmd_keyword(self, args, rest):
        if len(args) >= 2 and args[0] == "monitor":
            # Only on and off are translated; a mode, position or scale in the
            # rule turns the output on and is otherwise left to niri's config.
            name, _, value = "".join(args[1:]).partition(",")
            self.niri.output(name, "off" if value.split(",")[0] == "disable" else "on")
            return "ok"
        raise Unsupported()

    def cmd_dispatch(self, args, rest):
        if not args:
            return "dispatch: no dispatcher"
        if args[0] in ("noabind", "noabindrelease"):
            # What a generated niri bind runs for a bind that is a Lua function.
            return self.in_host(call="bind", keys=rest[len(args[0]):].strip(), release=args[0] == "noabindrelease")
        handler = getattr(self, "dsp_" + args[0], None)
        if rest.startswith("hl.dsp."):
            self.lua(*lua_dispatch(rest))
            return "ok"
        if handler is None and re.match(r"[A-Za-z_][\w.]*\s*($|[(:\[])", rest) and "." in rest.split("(")[0]:
            # Any other Lua expression, as Omarchy's scripts send them:
            # `hyprctl dispatch 'o.universal_paste'`.
            return self.in_host(call="eval", code=rest)
        if handler is None:
            raise Unsupported()
        handler(rest[len(args[0]):].strip())
        return "ok"

    def cmd_eval(self, args, rest):
        return self.in_host(call="eval", code=rest)

    def in_host(self, **request):
        if not self.host or not self.host.alive():
            raise Unsupported("needs the Lua host")
        return self.host.call(**request) or "ok"

    def lua(self, name, args):
        """One of Hyprland's Lua dispatchers (hl.dsp.<name>), as the
        dispatcher above that does the same."""
        args = {} if args is None else args

        def selector(value):
            if isinstance(value, dict):
                # hl.get_window("...") in an expression, or a window object
                # that a handler was given and passes back.
                value = value.get("__window") or (f'address:{value["address"]}' if value.get("address") else "")
            return str(value or "")

        if not isinstance(args, dict):
            if name in ("exec_cmd", "exec") and isinstance(args, str):
                return self.dsp_exec(args)
            if name == "global" and isinstance(args, str):
                return self.dsp_global(args)
            if name == "workspace.toggle_special" and isinstance(args, str):
                return self.dsp_togglespecialworkspace(args)
            raise Unsupported(f"hl.dsp.{name}")
        if name == "focus" and "workspace" in args:
            return self.dsp_workspace(str(args["workspace"]))
        if name == "focus" and "window" in args:
            return self.dsp_focuswindow(selector(args["window"]))
        if name == "focus" and "monitor" in args:
            return self.dsp_focusmonitor(str(args["monitor"]))
        if name == "focus" and "direction" in args:
            return self.dsp_movefocus(str(args["direction"]))
        if name == "window.move" and "workspace" in args:
            target = f'{args["workspace"]},{selector(args.get("window"))}'.rstrip(",")
            return self.move_to_workspace(target, args.get("follow", True) is not False)
        if name == "window.move" and "monitor" in args and "window" not in args:
            return self.move_to_monitor(str(args["monitor"]))
        if name == "window.move" and "direction" in args and "window" not in args:
            return self.dsp_movewindow(str(args["direction"]))
        if name == "window.swap" and "direction" in args and "window" not in args:
            return self.dsp_swapwindow(str(args["direction"]))
        if name == "window.resize" and args.get("relative") and ("x" in args or "y" in args):
            return self.dsp_resizeactive(f'{args.get("x", 0)} {args.get("y", 0)}', selector(args.get("window")))
        if name == "dpms" and args.get("action") in ("enable", "disable", "toggle", "on", "off") and "monitor" not in args:
            return self.dsp_dpms({"enable": "on", "disable": "off"}.get(args["action"], args["action"]))
        if name == "window.close":
            return self.dsp_closewindow(selector(args.get("window")))
        if name == "window.float" and args.get("action", "toggle") == "toggle":
            return self.dsp_togglefloating(selector(args.get("window")))
        if name == "window.float" and args.get("action") in ("on", "off", "set", "unset"):
            wid = self.window(selector(args.get("window")))
            action = "move-window-to-floating" if args["action"] in ("on", "set") else "move-window-to-tiling"
            return self.niri.action(action, *(["--id", str(wid)] if wid is not None else []))
        if name == "window.resize" and not args.get("relative") and "x" in args and "y" in args:
            return self.resize_exact(args["x"], args["y"], selector(args.get("window")))
        if name == "window.center":
            return self.dsp_centerwindow(selector(args.get("window")))
        if name == "window.tag" and isinstance(args.get("tag"), str):
            return self.dsp_tagwindow(f'{args["tag"]} {selector(args.get("window"))}')
        if name == "window.alter_zorder" and args.get("mode") == "top":
            return self.dsp_alterzorder(f'top,{selector(args.get("window"))}')
        if name == "window.pin":
            return self.dsp_pin(selector(args.get("window")))
        if name == "group.toggle" and not args:
            return self.dsp_togglegroup("")
        if name in ("group.next", "group.prev") and not args:
            return self.dsp_changegroupactive("f" if name == "group.next" else "b")
        if name == "group.active" and str(args.get("index", "")).isdigit():
            return self.dsp_changegroupactive(str(args["index"]))
        if name == "window.move" and "into_group" in args and "window" not in args:
            return self.dsp_moveintogroup(str(args["into_group"]))
        if name == "window.move" and args.get("out_of_group") and "window" not in args:
            return self.dsp_moveoutofgroup("")
        if name == "window.cycle_next" and "window" not in args:
            return self.dsp_cyclenext("" if args.get("next", True) is not False else "prev")
        if name == "window.bring_to_top" and not args:
            return self.dsp_bringactivetotop("")
        if name == "window.fullscreen":
            wid = self.window(selector(args.get("window")))
            if wid is None:
                return self.dsp_fullscreen("1" if args.get("mode") == "maximized" else "0")
            if args.get("mode") != "maximized":
                return self.niri.action("fullscreen-window", "--id", str(wid))
        raise Unsupported(f"hl.dsp.{name}" + (f" with {', '.join(sorted(args))}" if args else ""))

    # Dispatchers. Each gets everything after its name as one string.

    def window(self, selector):
        """niri's id for a Hyprland window selector; None means the focused one."""
        selector = selector.strip()
        if selector in ("", "activewindow"):
            return None
        kind, _, value = selector.partition(":")
        windows = self.get_view().state.windows.values()
        if kind == "address":
            wid = window_id(value)
            if any(w["id"] == wid for w in windows):
                return wid
        elif kind in ("class", "initialclass", "title", "initialtitle"):
            field = "app_id" if "class" in kind else "title"
            try:
                found = next((w for w in windows if re.fullmatch(value, w.get(field) or "")), None)
            except re.error:
                found = None
            if found:
                return found["id"]
        elif kind == "pid" and value.isdigit():
            found = next((w for w in windows if w.get("pid") == int(value)), None)
            if found:
                return found["id"]
        else:
            raise Unsupported(f"window selector {selector}")
        raise NiriError(f"no such window: {selector}")

    def workspace(self, selector):
        """A Hyprland workspace selector as ("ref", niri reference),
        ("step", n) for n workspaces down (negative: up) or ("previous",)."""
        selector = selector.strip()
        view = self.get_view()
        if selector in ("previous", "previous_per_monitor"):
            return ("previous",)
        relative = re.fullmatch(r"[emr]?([+-]\d+)", selector)
        if relative:
            return ("step", max(-20, min(20, int(relative.group(1)))))
        if selector.startswith("name:"):
            name = selector[5:]
            found = next((ws for ws in view.listed.values() if ws.get("name") == name), None)
            return ("ref", {"Id": found["id"]} if found else {"Name": name})
        if re.fullmatch(r"-?\d+", selector):
            found = view.by_hypr_id.get(int(selector))
            if found:
                return ("ref", {"Id": found["id"]})
            if int(selector) > 0:
                # Not a workspace niri knows by that number: take it as a
                # position on the focused output, as stock niri binds do.
                return ("ref", {"Index": int(selector)})
        raise Unsupported(f"workspace selector {selector}")

    def dsp_focuswindow(self, arg):
        wid = self.window(arg)
        if wid is not None:
            self.niri.action("focus-window", "--id", str(wid))

    def dsp_closewindow(self, arg):
        wid = self.window(arg)
        self.niri.action("close-window", *(["--id", str(wid)] if wid is not None else []))

    def dsp_killactive(self, arg):
        self.niri.action("close-window")

    def dsp_workspace(self, arg):
        target = self.workspace(arg)
        if target[0] == "ref":
            self.niri.request({"Action": {"FocusWorkspace": {"reference": target[1]}}})
        elif target[0] == "previous":
            self.niri.action("focus-workspace-previous")
        else:
            for _ in range(abs(target[1])):
                self.niri.action("focus-workspace-down" if target[1] > 0 else "focus-workspace-up")

    # Special workspaces. Hyprland overlays one on whatever workspace is
    # showing; niri has no overlay, so its windows are floating windows that
    # are hidden (niri's hide-window, from the niri-on-omarchy patches) and
    # brought to the focused workspace when the special workspace is toggled.

    def hide(self, wid, hidden=True):
        try:
            self.niri.request({"Action": {"HideWindow" if hidden else "ShowWindow": {"id": wid}}})
        except NiriError as e:
            if "pars" in str(e) or "variant" in str(e):
                raise Unsupported("special workspaces need niri with the hide-window patch") from e
            raise

    def dim(self, wid, amount=SPECIAL_DIM):
        """Darken what is behind a window while it shows, as Hyprland does
        behind a special workspace. Without the patch nothing is dimmed."""
        if "dim-behind" in self.get_view().state.features:
            self.niri.request({"Action": {"SetWindowDimBehind": {"id": wid, "amount": amount}}})

    def special_members(self, name):
        state = self.get_view().state
        for wid in [wid for wid in state.special if wid not in state.windows]:
            del state.special[wid]
        # A hidden window nobody remembers hiding (the daemon restarted) is
        # reachable again from the scratchpad.
        return [w for w in sorted(state.windows.values(), key=lambda w: w["id"])
                if state.special.get(w["id"]) == name
                or (name == "scratchpad" and w.get("is_hidden") and w["id"] not in state.special)]

    def shape_console(self, wid):
        """One window on the Quake console: a panel flush with the top, centred."""
        view = self.get_view()
        logical = (view.state.outputs.get(view.focused_output) or {}).get("logical")
        if not logical:
            return
        tall = int(logical["height"] * CONSOLE_SHARE)
        wide = min(logical["width"], tall * CONSOLE_BOX)
        if wide < 1:
            return  # the output's size isn't known; leave the window as it is
        self.niri.action("set-window-width", "--id", str(wid), str(wide))
        self.niri.action("set-window-height", "--id", str(wid), str(tall))
        self.niri.action("move-floating-window", "--id", str(wid),
                         "-x", str((logical["width"] - wide) // 2), "-y", "0")

    def shape_special(self, wid, index, count, width):
        """A window of a special workspace, as Hyprland lays the workspace
        over the screen: its windows side by side, filling the space below
        the bar but for the gaps, centred. Sizes are shares of niri's
        working area, which is what a floating window's percentage means."""
        if wid in self.get_view().state.special_floating:
            self.niri.action("center-window", "--id", str(wid))  # floating in Hyprland too: keeps its size
            return
        # Hyprland's gaps: SPECIAL_GAP at the edges and between two windows.
        wide = (width - (count + 1) * SPECIAL_GAP) // count
        if wide < 1:
            return  # the output's size isn't known; leave the window as it is
        self.niri.action("set-window-width", "--id", str(wid), str(wide))
        self.niri.action("set-window-height", "--id", str(wid), "100%")
        self.niri.action("set-window-height", "--id", str(wid), "--", str(-2 * SPECIAL_GAP))
        # Placed outright: centring first and nudging after leaves the window
        # where its old size put it.
        self.niri.action("move-floating-window", "--id", str(wid),
                         "-x", str(SPECIAL_GAP + index * (wide + SPECIAL_GAP)), "-y", str(SPECIAL_GAP))

    def dsp_togglespecialworkspace(self, arg):
        name = arg.strip() or "special"
        view = self.get_view()
        state, focused = view.state, view.focused_ws
        members = self.special_members(name)
        if not members:
            if name in SPECIAL_SEEDS:
                state.special_seeding = (name, time.monotonic() + 30)
                self.dsp_exec(SPECIAL_SEEDS[name])
            return
        if any(not w.get("is_hidden") and focused and w.get("workspace_id") == focused["id"] for w in members):
            for w in members:
                if not w.get("is_hidden"):
                    self.hide(w["id"])
            return
        console = name == "qconsole" and len(members) == 1
        tiled = [w["id"] for w in members if w["id"] not in state.special_floating]
        width = ((state.outputs.get(view.focused_output) or {}).get("logical") or {}).get("width", 0)

        def shape(w):
            if console:
                self.shape_console(w["id"])
            else:
                index = tiled.index(w["id"]) if w["id"] in tiled else 0
                self.shape_special(w["id"], index, len(tiled), width)

        for w in members:
            self.dim(w["id"])
            if focused and w.get("workspace_id") != focused["id"]:
                # Moving a hidden window shows it; its size is a share of
                # the screen it is on, so it is shaped once it is here.
                self.niri.request({"Action": {"MoveWindowToWorkspace": {
                    "window_id": w["id"], "reference": {"Id": focused["id"]}, "focus": False}}})
                shape(w)
            else:
                shape(w)  # before it shows, so it doesn't jump
                if w.get("is_hidden"):
                    self.hide(w["id"], False)
        self.niri.action("focus-window", "--id", str(members[-1]["id"]))

    def window_opened(self, window):
        """Called by the daemon for each new window: the first one after an
        empty special workspace was seeded belongs to it."""
        state = self.get_view().state
        seeding, state.special_seeding = state.special_seeding, None
        if not seeding or time.monotonic() > seeding[1]:
            return
        state.special_seeding = None
        state.special[window["id"]] = seeding[0]
        self.niri.action("move-window-to-floating", "--id", str(window["id"]))
        self.dim(window["id"])
        if seeding[0] == "qconsole":
            self.shape_console(window["id"])

    def move_to_special(self, name, wid, follow):
        view = self.get_view()
        if wid is None:
            if not view.focused_window:
                return
            wid = view.focused_window["id"]
        window = view.state.windows.get(wid) or {}
        if wid not in view.state.special:
            # What it was before: a floating window keeps its size there.
            (view.state.special_floating.add if window.get("is_floating") else view.state.special_floating.discard)(wid)
        if follow:
            self.niri.action("move-window-to-floating", "--id", str(wid))
            self.dim(wid)
        else:
            self.hide(wid)
        view.state.special[wid] = name

    def move_to_workspace(self, arg, follow):
        selector, _, window = arg.partition(",")
        wid = self.window(window)
        words = selector.split()
        if words and words[0].startswith("special"):
            follow = follow and "silent" not in words[1:]
            return self.move_to_special(words[0].partition(":")[2] or "special", wid, follow)
        view = self.get_view()
        moved = wid if wid is not None else (view.focused_window or {}).get("id")
        if view.state.special.pop(moved, None):  # a window sent to a workspace has left the special one
            self.dim(moved, 0)
        target = self.workspace(selector)
        if target[0] == "ref":
            self.niri.request({"Action": {"MoveWindowToWorkspace": {
                "window_id": wid, "reference": target[1], "focus": follow}}})
        elif target[0] == "step" and wid is None:
            for _ in range(abs(target[1])):
                self.niri.action("move-window-to-workspace-down" if target[1] > 0 else "move-window-to-workspace-up",
                                 "--focus", "true" if follow else "false")
        else:
            raise Unsupported(f"movetoworkspace {arg}")

    def dsp_movetoworkspace(self, arg):
        self.move_to_workspace(arg, True)

    def dsp_movetoworkspacesilent(self, arg):
        self.move_to_workspace(arg, False)

    def dsp_togglefloating(self, arg):
        wid = self.window(arg)
        self.niri.action("toggle-window-floating", *(["--id", str(wid)] if wid is not None else []))

    def dsp_pin(self, arg):
        """Hyprland's pin toggles; a pinned window is on every workspace of
        its monitor. niri's patched pin floats a tiled window first, where
        Hyprland refuses one."""
        if "pin-window" not in self.get_view().state.features:
            raise Unsupported("pinned windows need niri with the pin-window patch")
        self.niri.request({"Action": {"ToggleWindowPinned": {"id": self.window(arg)}}})

    def dsp_global(self, arg):
        """A shortcut that a client (the shell) registered with the
        compositor, as appid:name."""
        if "global-shortcuts" not in self.get_view().state.features:
            raise Unsupported("global shortcuts need niri with the global-shortcuts patch")
        if not arg.strip():
            raise Unsupported("global without a shortcut name")
        self.niri.request({"Action": {"GlobalShortcut": {"name": arg.strip()}}})

    def resize_exact(self, width, height, window=""):
        wid = self.window(window)
        target = ["--id", str(wid)] if wid is not None else []
        try:
            width, height = int(width), int(height)
        except (TypeError, ValueError):
            raise Unsupported(f"resize to {width} {height}") from None
        if width <= 0 or height <= 0:
            raise Unsupported(f"resize to {width} {height}")
        self.niri.action("set-window-width", *target, str(width))
        self.niri.action("set-window-height", *target, str(height))

    def dsp_centerwindow(self, arg):
        wid = self.window(arg)
        self.niri.action("center-window", *(["--id", str(wid)] if wid is not None else []))

    def dsp_alterzorder(self, arg):
        """niri keeps the focused floating window on top by itself, so
        raising one is done already; lowering one isn't possible."""
        mode, _, window = arg.partition(",")
        if mode.strip() != "top":
            raise Unsupported(f"alterzorder {mode.strip()}")
        self.window(window)

    # Groups. Hyprland stacks windows in a group and shows one, with tabs;
    # niri's nearest is a column in tabbed display, so a group is a column.

    def dsp_togglegroup(self, arg):
        self.niri.action("toggle-column-tabbed-display")

    def dsp_changegroupactive(self, arg):
        arg = arg.strip()
        if arg.isdigit():
            return self.niri.action("focus-window-in-column", arg)
        self.niri.action("focus-window-up-or-bottom" if arg in ("b", "prev") else "focus-window-down-or-top")

    def dsp_moveintogroup(self, arg):
        direction = DIRECTIONS.get(arg.strip()[:1])
        if direction not in ("left", "right"):
            # Up and down are already inside the window's own column.
            raise Unsupported(f"moveintogroup {arg.strip()}: a niri column is its own group")
        self.niri.action(f"consume-or-expel-window-{direction}")

    def dsp_moveoutofgroup(self, arg):
        if self.window(arg) is not None:
            raise Unsupported("moveoutofgroup for a window that isn't focused")
        self.niri.action("expel-window-from-column")

    def dsp_cyclenext(self, arg):
        """Hyprland walks the windows of the workspace; here, its columns."""
        back = any(word in ("prev", "b") for word in arg.replace(",", " ").split())
        self.niri.action("focus-column-left-or-last" if back else "focus-column-right-or-first")

    def dsp_bringactivetotop(self, arg):
        pass  # niri keeps the focused floating window on top

    def dsp_tagwindow(self, arg):
        """`+tag` adds, `-tag` removes, a bare tag toggles. niri has no tags:
        the daemon keeps them, for as long as it runs."""
        tag, _, window = arg.strip().partition(" ")
        state = self.get_view().state
        wid = self.window(window)
        if wid is None:
            wid = next((w["id"] for w in state.windows.values() if w.get("is_focused")), None)
        name = tag.lstrip("+-")
        if wid is None or not name:
            raise NiriError("no window to tag")
        tags = state.tags.setdefault(wid, set())
        if tag.startswith("-") or (not tag.startswith("+") and name in tags):
            tags.discard(name)
        else:
            tags.add(name)

    def dsp_fullscreen(self, arg):
        # 0 is real fullscreen; 1 is Hyprland's "maximize", which keeps the bar.
        self.niri.action("maximize-column" if arg.split()[:1] == ["1"] else "fullscreen-window")

    def dsp_movefocus(self, arg):
        direction = DIRECTIONS.get(arg.strip()[:1])
        if not direction:
            raise Unsupported(f"movefocus {arg}")
        self.niri.action(f"focus-column-{direction}" if direction in ("left", "right") else f"focus-window-{direction}")

    def dsp_movewindow(self, arg):
        arg = arg.strip()
        if arg.startswith("mon:"):
            return self.move_to_monitor(arg[4:])
        direction = DIRECTIONS.get(arg[:1])
        if not direction:
            raise Unsupported(f"movewindow {arg}")
        self.niri.action(f"move-column-{direction}" if direction in ("left", "right") else f"move-window-{direction}")

    def dsp_swapwindow(self, arg):
        direction = DIRECTIONS.get(arg.strip()[:1])
        if not direction:
            raise Unsupported(f"swapwindow {arg}")
        # Across columns niri swaps; inside a column, moving is the swap.
        self.niri.action(f"swap-window-{direction}" if direction in ("left", "right") else f"move-window-{direction}")

    def dsp_resizeactive(self, arg, window=""):
        """Relative only: `resizeactive 100 -50` grows the width, shrinks the height."""
        wid = self.window(window)
        target = ["--id", str(wid)] if wid is not None else []
        words = arg.split()
        if len(words) != 2 or not all(re.fullmatch(r"-?\d+", w) for w in words):
            raise Unsupported(f"resizeactive {arg}")
        for action, amount in zip(("set-window-width", "set-window-height"), map(int, words)):
            if amount:
                # "--" keeps a negative change from being read as an option.
                self.niri.action(action, *target, "--", f"{amount:+d}")

    def monitor(self, selector):
        """("name", output) or ("direction", left|right|up|down|next|previous)."""
        selector = selector.strip()
        if selector in DIRECTIONS:
            return ("direction", DIRECTIONS[selector])
        if selector in ("+1", "-1"):
            return ("direction", "next" if selector == "+1" else "previous")
        view = self.get_view()
        if selector in view.state.outputs:
            return ("name", selector)
        if selector.isdigit():
            found = next((n for n in view.state.outputs if view.monitor_ids.get(n) == int(selector)), None)
            if found:
                return ("name", found)
        raise NiriError(f"no such monitor: {selector}")

    def dsp_focusmonitor(self, arg):
        kind, value = self.monitor(arg)
        self.niri.action("focus-monitor", value) if kind == "name" else self.niri.action(f"focus-monitor-{value}")

    def move_to_monitor(self, arg):
        kind, value = self.monitor(arg)
        if kind == "name":
            self.niri.action("move-window-to-monitor", value)
        else:
            self.niri.action(f"move-window-to-monitor-{value}")

    def dsp_exec(self, arg):
        # Hyprland allows window rules in front: `[float; size 800 600] kitty`.
        command = re.sub(r"^\[[^\]]*\]\s*", "", arg.strip())
        if not command:
            raise NiriError("exec: no command")
        self.niri.action("spawn-sh", "--", command)

    def dsp_dpms(self, arg):
        state = self.get_view().state
        want = (arg.split()[:1] or [""])[0]
        if want == "toggle":
            want = "on" if state.screens_off else "off"
        if want not in ("on", "off"):
            raise Unsupported(f"dpms {arg}")
        self.niri.action(f"power-{want}-monitors")
        # niri lights the screens again at any input without saying so. Until
        # something asks for them on, they count as off: what Omarchy's wake
        # checks before it asks.
        state.screens_off = want == "off"

    def dsp_exit(self, arg):
        self.niri.action("quit", "--skip-confirmation")
